"""발굴 경계 정리(PR2b) 검증: 나누기 전 discovery.py(tests/legacy_discovery.py)와 지금 코드가 같은 DB에서 같은 순서로
후보·단계·장부·정리 추천·추천 이유·탭 표시를 똑같이 만드는지. 같은 DB를 두 벌 만들어 하나씩 돌린다."""
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from popme import discovery
from popme.db import DB
from tests import legacy_discovery
from tests.test_discovery_stages import NOW, Maker, _added, ago, brief, post

NAMES = ("update", "update_threads", "evaluate", "needs_check", "review", "remember_verdicts", "backfill_verdicts",
         "to_review", "account_ledger", "idle", "ledger", "settings", "candidates", "for_view")
WHERE = {"update": "pool", "update_threads": "pool", "evaluate": "checks", "needs_check": "checks", "review": "checks",
         "to_review": "checks", "remember_verdicts": "ledger", "backfill_verdicts": "ledger", "account_ledger": "ledger",
         "idle": "ledger", "ledger": "ledger", "settings": "common", "candidates": "view", "for_view": "view"}
NEW = SimpleNamespace(**{n: getattr(getattr(discovery, WHERE[n]), n) for n in NAMES})
OLD = SimpleNamespace(**{n: getattr(legacy_discovery, n) for n in NAMES})
CORE = ["hwchase17", "sydneyrunkle", "simonw", "swyx"]
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def build(path):
    db = DB(path)
    m = Maker(db)
    m.profile("hwchase17", 100000, org="LangChain")
    m.profile("sydneyrunkle", 20000, org="LangChain")
    m.profile("simonw", 100000)
    m.profile("swyx", 100000)
    m.profile("acme", 50000, verified="Business")  # 기업: 3곳, 3주
    for who, d in (("hwchase17", 1), ("simonw", 10), ("swyx", 20)):
        m.tweet(who, d, "quote", "acme")
    for h, f in (("big", 40000), ("small", 20000)):  # 세계 개인: 통과 / 지켜보기
        m.profile(h, f)
        m.tweet("simonw", 1, "quote", h)
        m.tweet("swyx", 2, "reply", h)
    for h in ("kodev", "kolazy"):  # 국내 X: 꾸준함 확인 — kodev는 매주, kolazy는 조용함
        m.profile(h, 20000, lang="ko")
        for _ in range(2):
            m.tweet(h, 1, via="search:0", lang="ko", likes=300)
    for tag in ("에이전트", "클로드코드"):  # Threads 태그 두 곳 반응 큰 한국어 작성자
        db.upsert_tweets([{"id": f"th-{tag}", "author": "thdev", "author_name": "TH", "created_at": ago(1), "kind": "post",
                           "text": "클로드 코드 에이전트 팁", "likes": 800, "via": f"th-tag:{tag}", "platform": "threads",
                           "lang": "ko"}])
        db.q("INSERT OR IGNORE INTO sightings (id, via, seen_at) VALUES (?,?,?)", f"th-{tag}", f"th-tag:{tag}", ago(1))
    m.profile("thdev", 20000, platform="threads")
    m.profile("smalldev", 800)  # 실적 후보: 브리핑 카드 2일
    post(db, "101", "smalldev", 3)
    post(db, "102", "smalldev", 1)
    brief(db, 3, ("에이전트 보안 검사 도구", ["https://x.com/smalldev/status/101"]))
    brief(db, 1, ("세션 기억 플러그인", ["https://x.com/smalldev/status/102"]))
    _added(db, "firehose", 60)  # 정리 추천: 글 많고 0번 쓰임
    for i in range(120):
        post(db, str(5000 + i), "firehose", 2)
    _added(db, "useful", 60)
    post(db, "6000", "useful", 2)
    brief(db, 2, ("쓸모 있던 글", ["https://x.com/useful/status/6000"]))
    db.conn().commit()
    return db


def run(api, db):
    api.update(db, CORE, None, seeds=CORE)
    api.update_threads(db, [], None)
    api.evaluate(db, None)
    checked = {}
    for p in ("x", "threads"):
        todo = api.needs_check(db, None, p)
        checked[p] = todo
        for h in todo:
            name = h.split("/")[-1]
            if name in ("kodev", "thdev"):  # 프로필 확인으로 받은 최근 글
                for d in (9, 23):  # 검색 글 2개와 합쳐 30일 4개·3주 — 꾸준함 기준에 딱 맞게
                    db.upsert_tweets([{"id": f"chk-{name}-{d}", "author": name, "created_at": ago(d), "kind": "post",
                                       "text": "Claude Code 에이전트 팁", "likes": 30, "via": f"check:{name}",
                                       "platform": p}])
        db.mark_checked(todo)
    api.evaluate(db, None)
    for p in ("x", "threads"):
        api.review(db, None, p)
    items = [{"cat": "발굴", "title": "@big — 에이전트 도구 소식 볼 만함", "body": "도구",
              "links": [{"label": "X", "url": "https://x.com/big/status/1"}]},
             {"cat": "발굴", "title": "@acme — 비추천: 홍보 위주", "body": "홍보"},
             {"cat": "발굴", "title": "@thdev — 보류: 대표글이 없어 판단 불가", "body": ""}]
    api.remember_verdicts(db, items, NOW.date().isoformat())
    api.backfill_verdicts(db)
    s = api.settings(None)
    out = {
        "checked": checked,
        "candidates": [dict(r) for r in db.q("SELECT * FROM candidates ORDER BY handle")],
        "to_review": [api.for_view(c) for c in api.to_review(db, None)],
        "account_ledger": api.account_ledger(db, s),
        "idle": [dict(c) for c in api.idle(db, s)],
        "ledger": api.ledger(db, s["proof_window_days"]),
        "view": [api.for_view(c) for c in api.candidates(db, limit=15)],
    }
    return normalize(out)


def normalize(o):
    """지금 시각으로 찍힌 값(updated_at·fail_since 등)은 두 실행 사이에 몇 ms 다르다 — 「지금」으로 바꾼다."""
    if isinstance(o, dict):
        return {k: normalize(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [normalize(v) for v in (sorted(o) if isinstance(o, set) else o)]
    if isinstance(o, str) and ISO.match(o):
        try:
            t = datetime.fromisoformat(o)
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            if abs(datetime.now(timezone.utc) - t) < timedelta(minutes=5):
                return "<지금>"
        except ValueError:
            pass
    return o


@pytest.fixture
def pair(tmp_path):
    return build(tmp_path / "a.db"), build(tmp_path / "b.db")  # 같은 데이터로 두 벌 (WAL이라 파일 복사로는 다 안 옮겨진다)


def test_scenario_covers_every_path(pair):
    out = run(OLD, pair[1])
    c = {r["handle"]: r for r in out["candidates"]}
    assert {"company", "global", "ko", "threads"} <= {r["kind"] for r in c.values()}
    assert {"pass", "watch", "fail"} <= {r["stage"] for r in c.values()}
    assert c["smalldev"]["used"] == 2  # 실적 후보
    assert [r["handle"] for r in out["to_review"]] == ["firehose"]  # 정리 추천
    assert {"추천", "비추천", "보류"} <= {r["ai_verdict"] for r in c.values()}
    assert out["view"] and out["account_ledger"] and out["ledger"]


def test_discovery_same_as_before(pair):
    assert run(NEW, pair[0]) == run(OLD, pair[1])
