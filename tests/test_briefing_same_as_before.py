"""브리핑 경계 정리(PR2) 검증: 나누기 전 briefing.py(tests/legacy_briefing.py)와 지금 코드가 같은 DB·같은 가짜 AI에서
프롬프트·카드·마크다운·질문 답변 재료를 글자 하나까지 똑같이 만드는지. 재료에 지금 시각이 들어가서 고정 파일 대신 나란히 돌린다."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from popme import accounts, briefing, discovery, material
from tests import legacy_briefing
from tests.test_window_and_funnel import _brief, _db, _item, _post

SECTIONS = ("# 여러 사람이 반응한 글", "# X 핵심 계정", "## @me (me)", "## @found (found)", "# 한국어 X 반응 큰 글 (검색)",
            "# Threads 계정", "## Threads @thme", "# 한국어 Threads 반응 큰 글 (검색·태그)", "# RSS", "같은 소식 기사 2건", "# 발굴 후보")


def material_build_data(*a, **k):
    return material.build_data(*a, **k)


def _th(db, i, author, via, created, collected, likes=10):
    db.upsert_tweets([{"id": i, "author": author, "text": f"쓰레드 글 {i} 한국어 문장입니다", "created_at": created.isoformat(),
                       "lang": "ko", "likes": likes, "urls": "[]", "kind": "post", "ref_author": None, "via": via,
                       "platform": "threads"}])
    db.conn().execute("UPDATE tweets SET collected_at=? WHERE id=?", (collected.isoformat(), i))
    db.conn().commit()


@pytest.fixture
def world(tmp_path, monkeypatch):
    db = _db(tmp_path)
    now = datetime.now(timezone.utc)
    h = lambda n: now - timedelta(hours=n)
    _brief(db, (now - timedelta(days=1)).strftime("%Y-%m-%d"), h(20), [{"title": "어제 카드", "cat": "발굴", "links": []}])
    # X: 내 계정 글, 발굴 추가 계정 글(늦게 받은 며칠 전 글 포함), 원문 인용, 두 사람이 같은 글에 반응
    _post(db, "o1", "someone", "user:someone", h(30), h(29), text="원문: 새 에이전트 프레임워크 공개")
    _post(db, "m1", "me", "user:me", h(5), h(4), kind="quote", ref="o1", ref_author="someone", text="neat")
    _post(db, "m2", "me", "user:me", h(3), h(2), kind="reply", ref="hot", ref_author="star")
    _post(db, "f1", "found", "user:found", h(4), h(3), likes=50)
    _post(db, "f2", "found", "user:found", h(60), h(1), likes=5, text="늦게 받은 며칠 전 글")
    _post(db, "hot", "star", "user:star", h(6), h(5), text="화제의 글", likes=900)
    _post(db, "y1", "you", "user:you", h(3), h(2), kind="quote", ref="hot", ref_author="star")
    _post(db, "k1", "kor", "search:0", h(5), h(4), likes=300, text="한국어 검색 글입니다 반응 큼")
    db.conn().execute("UPDATE tweets SET lang='ko' WHERE id='k1'")
    db.conn().commit()
    # Threads: 계정 글, 태그 글
    _th(db, "t1", "thme", "th-user:thme", h(5), h(4))
    _th(db, "t2", "other", "th-tag:AI", h(5), h(4), likes=500)
    # RSS: 같은 사건 기사 둘(뉴스 검색 cap 출처) + 다른 글 하나
    _item(db, "https://ex.com/a", h(6), h(5), title="카카오 AI TOP 100 결선 진행")
    _item(db, "https://ex.com/b", h(5), h(4), title="Claude Code 2.1 릴리스")
    _item(db, "https://news.ex/1", h(6), h(5), title="카카오 AI TOP 100 결선 열려")
    _item(db, "https://news.ex/2", h(5), h(4), title="카카오 AI TOP 100 결선 개최 성료")
    db.conn().execute("UPDATE items SET source='뉴스: 카카오', grp='뉴스' WHERE url LIKE 'https://news.ex/%'")
    db.conn().commit()
    feeds = [{"name": "Claude Code", "group": "공식 변경내역", "interests": ["ai-coding"]},
             {"name": "뉴스: 카카오", "id": "news:x:카카오", "group": "뉴스", "cap": 3, "interests": ["ai-coding"]}]
    monkeypatch.setattr(briefing.catalog, "active", lambda cfg: feeds)
    # 일정 (질문 답변 재료)
    ev = {"id": "e1", "calendar_id": "tt:집", "title": "치과", "start_at": (now + timedelta(days=1)).isoformat(),
          "end_at": (now + timedelta(days=1, hours=1)).isoformat(), "all_day": 0, "updated_at": "1", "deleted": 0,
          "recurrences": None, "location": None}
    db.upsert_events([ev], ["tt:집"])
    accts = [{"handle": h_, "name": h_, "group": "내 계정", "focus": "AI"} for h_ in ("me", "you")]
    accts.append({"handle": "found", "name": "found", "group": accounts.ADDED_GROUP, "focus": ""})
    monkeypatch.setattr(accounts, "core_accounts", lambda cfg, db: accts)
    monkeypatch.setattr(accounts, "threads_accounts", lambda cfg, db: ["thme"])
    monkeypatch.setattr(discovery, "candidates", lambda db, limit=5: [
        {"platform": "x", "handle": "newbie", "name": "New", "reason": "인용 3번", "check_note": "꾸준함 통과"}])
    return db


def run(mod, db):
    """mod.make_briefing을 가짜 AI로 → (AI가 받은 (system, prompt)들, 반환값). 카드 하나는 버전이 든 제목(제목 고치기를 부른다),
    링크는 데이터에 있는 것 하나와 지어낸 것 하나."""
    asked = []

    def ask(cfg, system, prompt, timeout=600, effort=None):
        asked.append((system, prompt))
        if len(asked) == 1:
            return json.dumps({"items": [
                {"cat": "업데이트·단종", "rel": 3, "status": "확인됨", "title": "Claude Code 2.1.3 버그 고침",
                 "body": "고침", "links": [{"label": "공식 변경내역 페이지 원문 링크입니다", "url": "https://ex.com/b"},
                                          {"label": "지어냄", "url": "https://made.up/x"}]},
                {"cat": "흐름", "rel": 2, "title": "화제의 에이전트 글", "body": "x", "chips": ["무료", "~12/31"], "me": "해당"}],
                "lines": ["오늘도 힘내"]}, ensure_ascii=False)
        return json.dumps({"0": "Claude Code, 버그 고침"}, ensure_ascii=False)
    import popme.llm as llm
    orig = llm.ask
    llm.ask = ask
    try:
        out = mod.make_briefing({}, db)
    finally:
        llm.ask = orig
    return asked, out


def test_prompt_has_every_section(world):
    asked, _ = run(legacy_briefing, world)
    for head in SECTIONS:
        assert head in asked[0][1], head
    assert len(asked) == 2  # 제목 고치기까지


def test_make_briefing_same_as_before(world):
    assert run(briefing, world) == run(legacy_briefing, world)


def test_question_material_same_as_before(world):
    since = (datetime.now(timezone.utc) - timedelta(hours=36)).isoformat()
    new = material_build_data({}, world, since, with_events=True)
    assert "치과" in new and new == legacy_briefing.build_data({}, world, since, with_events=True)
