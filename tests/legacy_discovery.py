# PR2b 검증용 복사본 (main c11ecbf의 popme/discovery.py). 발굴 경계 정리 마지막 커밋에서 지운다.
"""발굴: 계속 지켜볼 만한 계정을 찾아 후보로 올린다. 목적은 AI 업계의 중요한 소식을 놓치지 않는 것.

0단계 후보 풀 (추가 요청 없음)
  실적: 아직 안 보는 계정인데 그 글이 브리핑 카드에 서로 다른 날 2번 이상 쓰였다 (8주). 브리핑 AI가 관심사를 보고
     이미 고른 결과라 낱말 사전 없이 「이 사람 글이 내게 쓸모 있었다」는 직접 증거다. 실적 후보는 팔로워 기준을 면제한다.
  X: 직접 고른 계정(내 핵심 + 관심사 계정)이 인용·답글한 계정, 한국어 검색에서 반응 큰 작성자.
     발굴로 추가한 계정은 글만 받고 추천은 하지 않는다 — 추천인이 되면 그 계정이 반응한 계정이 또 후보가 돼 눈덩이처럼
     불어났다 (2026-12-02: 후보 339명, 그중 64명은 발굴로 추가한 계정만 추천. 뉴스 계정이 아무 글에나 반응한 것까지 셌다).
     (리트윗은 신호가 없다: X 계정 페이지가 원글만 준다(UserOriginalsTimeline) — 2026-11 DB에 kind=retweet 0행)
     같은 회사 사람끼리의 반응은 한 번으로 세고, 자기 회사 직원의 반응은 세지 않는다 (X 소속 배지).
     기업 계정은 더 엄격하게: 서로 다른 회사 3곳 이상이 8주 중 3주 이상에 걸쳐 반응해야 한다.
  Threads: 여러 태그·검색에 반복 등장하고 반응 큰 한국어 작성자 (사용자 승인 로직).
1단계 인기: 카테고리별 팔로워 기준. 시장 크기가 달라 세계 기업·세계 개인·국내 X·Threads 기준이 다르다.
  분야마다도 다르다 (K팝 수천만, 부동산 수천): 후보가 어느 관심사 계정들의 반응으로 올라왔는지 기억해(interest)
  그 분야 카드의 기준·분야 낱말로 판정한다 (popme/fieldscale.py). 분야 기준이 없으면(AI 관심사) 아래 DEFAULTS.
2단계 꾸준함: 국내 X·Threads만. 세계 기업·개인은 가끔 올려도 하나하나 파급력이 커서 면제.
  후보 프로필을 한 번 열어 최근 글로 판단한다 (실행마다 몇 명씩, 한 번 확인하면 recheck_days 동안 재사용).
두 단계를 통과한 후보(stage='pass')만 화면·브리핑에 보인다.
승인한 국내 X·Threads 계정도 같은 꾸준함 기준으로 점검해, 4주 넘게 못 미치면 정리 추천으로 보여준다.
승인한 계정은 브리핑 장부(ledger)로도 본다: 글은 많이 들어오는데 브리핑에 한 번도 안 쓰이면 정리 추천
(2026-12-02: 발굴로 추가한 294개 중 9개가 30일 동안 0번 쓰이며 발굴 계정 글의 20%를 차지). 추가 4주 안은 판단하지 않고,
「그대로 두기」를 누른 계정은 다시 묻지 않는다.
"""
import json
import math
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from popme.collectors import VIA_TH_SEARCH, VIA_TH_TAG, VIA_X_SEARCH

DEFAULTS = {
    # 카테고리별 팔로워 [통과, 지켜보기]. 2026-10 표본(X 119명·Threads 43명)의 상위 25%~10% 선
    "followers": {"company": [10000, 10000], "global": [30000, 15000], "ko": [15000, 7000],
                  "threads": [10000, 3000]},
    "person_min_orgs": 2, "person_window_days": 14,  # 세계·국내 개인: 서로 다른 회사 2곳 이상 (최근 14일)
    "company_min_orgs": 3, "company_min_weeks": 3, "company_window_days": 56,  # 기업: 3곳 이상, 8주 중 3주 이상
    "recent_days": 14, "min_posts_30d": 4, "min_active_weeks": 3,  # 꾸준함
    "min_topic_share": 0.5, "liked_min": 10, "min_liked_posts": 3,
    "checks_per_run": 5, "recheck_days": 14, "review_after_days": 28,
    "proof_min_days": 2, "proof_window_days": 56,  # 실적 후보: 8주 안에 서로 다른 날 2번 이상 브리핑 카드에 쓰임
    # 장부 정리 추천: 30일 글 100개 이상인데 30일 동안 0번, 또는 20개 이상인데 8주 동안 0번 쓰임
    "idle_heavy_posts": 100, "idle_posts": 20,
}
EXEMPT = ("company", "global")  # 꾸준함 검사 면제
KIND_LABEL = {"company": "세계 기업", "global": "세계 개인", "ko": "국내 X", "threads": "Threads"}
# 넓은 태그는 아무나 걸리므로 등장 횟수를 절반만 인정
BROAD_TAGS = {"AI Threads", "Tech Threads", "AI", "인공지능AI", "AGI", "GPT", "AI 소식"}
# 영어 낱말은 앞뒤가 영문자가 아닐 때만 센다 ("AI가"는 걸리고 said·again은 안 걸리게 — 예전엔 FoxNews가 AI 글 57%로 나왔다)
TOPIC = re.compile(r"인공지능|에이전트|클로드|코덱스|제미나이|바이브|코딩|개발|오픈소스|프롬프트|모델|자동화|커서|깃허브|"
                   r"앤트로픽|오픈AI|딥러닝|머신러닝|"
                   r"(?<![A-Za-z])(?:AI|agents?|LLMs?|GPTs?|Claude|Codex|Gemini|MCP|open.?source|prompts?|models?|"
                   r"APIs?|Cursor|GitHub|OpenAI|Anthropic|deep.?learning|machine.?learning)(?![A-Za-z])", re.I)


def settings(cfg):
    d = (cfg or {}).get("discovery", {})
    s = {**DEFAULTS, **{k: v for k, v in d.items() if k != "followers"}}
    s["followers"] = {**DEFAULTS["followers"], **d.get("followers", {})}
    return s


def _now():
    return datetime.now(timezone.utc)


def _ago(days):
    return (_now() - timedelta(days=days)).isoformat()


def _week(iso):
    y, w, _ = date.fromisoformat(iso[:10]).isocalendar()
    return f"{y}-W{w:02d}"


def _split(handle, platform):
    """후보 handle → 프로필·글의 작성자 이름 (Threads 후보는 'threads/username')."""
    return handle.split("/", 1)[1] if platform == "threads" else handle


# ---------------- 0단계: 후보 풀 ----------------
def kind_of(db, handle, platform, korean=False):
    if platform == "threads":
        return "threads"
    p = db.profile("x", handle)
    if p and (p["verified"] == "Business"
              or db.q("SELECT 1 FROM profiles WHERE platform='x' AND org=? COLLATE NOCASE LIMIT 1", handle)):
        return "company"  # 공식 기업 인증이거나, 다른 계정들의 소속 배지에 회사로 등장
    if korean or (p and p["lang"] == "ko"):
        return "ko"
    return "global"


def growth(db, platform, handle, days=30):
    """팔로워 증가율 (days일 전 기록이 있을 때만)."""
    now = db.profile(platform, handle)
    old = db.q("SELECT followers FROM profile_snapshots WHERE platform=? AND handle=? AND day <= ? "
               "ORDER BY day DESC LIMIT 1", platform, handle, _ago(days)[:10])
    if not now or not old or not old[0]["followers"]:
        return None
    return (now["followers"] - old[0]["followers"]) / old[0]["followers"]


def _drop_stale(db, platform, keep):
    """이번에 조건을 못 채운 대기 후보는 풀에서 뺀다 (다시 채우면 upsert_candidate가 되돌림)."""
    for r in db.q("SELECT handle FROM candidates WHERE status='new' AND COALESCE(platform,'x')=? "
                  "AND COALESCE(stage,'pool') != 'gone'", platform):
        if r["handle"].lower() not in keep:
            db.set_candidate_stage(r["handle"], "gone", "후보 조건에서 빠짐")


def _interest_of(cfg):
    """핵심 X 계정 → 관심사 id (그 계정이 반응한 후보는 그 관심사 후보)."""
    from popme import catalog
    try:
        return {a["handle"].lower(): a["interest"] for a in catalog.x_accounts(cfg or {}) if a.get("interest")}
    except Exception:
        return {}


# ---------------- 브리핑 장부: 어느 계정의 글이 브리핑 카드에 쓰였나 ----------------
X_POST = re.compile(r"x\.com/(\w+)/status/(\d+)")
TH_POST = re.compile(r"threads\.(?:com|net)/@([\w.]+)/post/")


def ledger(db, days):
    """최근 days일 브리핑 카드(발굴 카드 제외)에 쓰인 글 → 계정(소문자, Threads는 'threads/이름')별
    {handle, days: 그 계정 글이 직접 쓰인 날, used: 쓰인 날짜 목록(직접 + 리트윗·인용으로 실어 온 것, 카드마다 하나), titles}.
    브리핑 AI가 관심사를 보고 고른 결과를 그대로 쓴다 — 낱말 사전도, AI 추가 호출도 없다."""
    since = (_now().date() - timedelta(days=days)).isoformat()
    out = defaultdict(lambda: {"handle": "", "days": set(), "used": [], "titles": []})
    cards = []
    for b in db.q("SELECT date, items, created_at FROM briefings WHERE date >= ? AND items IS NOT NULL ORDER BY date",
                  since):
        try:
            payload = json.loads(b["items"])
        except ValueError:
            continue
        for it in payload.get("items", []) if isinstance(payload, dict) else payload:
            if not isinstance(it, dict) or it.get("cat") == "발굴":
                continue
            text = json.dumps(it, ensure_ascii=False)
            posts = X_POST.findall(text)
            cards.append((b["date"], (it.get("title") or "").strip(), posts,
                          {"threads/" + u for u in TH_POST.findall(text)}, b["created_at"] or b["date"] + "T23:59"))
    ids = sorted({i for c in cards for _, i in c[2]})
    author_of, carried = {}, defaultdict(set)
    for n in range(0, len(ids), 500):
        part = ids[n:n + 500]
        marks = ",".join("?" * len(part))
        for r in db.q(f"SELECT id, author FROM tweets WHERE id IN ({marks})", *part):
            author_of[r["id"]] = r["author"]
        for r in db.q(f"SELECT author, ref_id, created_at FROM tweets WHERE kind IN ('retweet','quote') "
                      f"AND ref_id IN ({marks})", *part):
            carried[r["ref_id"]].add((r["author"], r["created_at"] or ""))
    for day, title, posts, threads_users, made in cards:
        direct = {(author_of.get(i) or h) for h, i in posts if h.lower() != "i" or author_of.get(i)} | threads_users
        # 실어 온 것은 브리핑을 만들기 전에 리트윗·인용한 것만 (나중에 인용한 계정이 지난 카드의 실적을 가져가지 않게)
        via = {a for _, i in posts for a, t in carried.get(i, ()) if t and t <= made}
        for h in direct | via:
            e = out[h.lower()]
            e["handle"] = e["handle"] or h
            e["used"].append(day)
            if h in direct:
                e["days"].add(day)
                if title and title not in e["titles"]:
                    e["titles"].append(title)
    return out


def _proof(db, watched, s, platform):
    """실적 후보: 안 보는 계정 중 그 글이 브리핑 카드에 서로 다른 날 proof_min_days번 이상 쓰인 계정."""
    out = {}
    for low, e in ledger(db, s["proof_window_days"]).items():
        if low.startswith("threads/") != (platform == "threads") or low.split("/", 1)[-1] in watched:
            continue
        if len(e["days"]) >= s["proof_min_days"]:
            out[low] = e
    return out


def _proof_reason(e):
    titles = " / ".join(t.replace(" · ", ", ") for t in e["titles"][-3:])
    return f"브리핑 카드 {len(e['days'])}일 쓰임: {titles}"


def update(db, core_handles, cfg=None, seeds=None):
    """core_handles: 이미 보는 X 계정 전부(후보에서 뺀다). seeds: 추천할 수 있는 계정 — 직접 고른 계정만
    (내 핵심 + 관심사 계정, accounts.seed_handles). 없으면 core 전부 (예전 방식)."""
    s = settings(cfg)
    core = {h.lower() for h in core_handles}
    seeds = core if seeds is None else {h.lower() for h in seeds}
    interest_of = _interest_of(cfg)
    orgs = {r["handle"].lower(): (r["org"] or "").lower() for r in db.q("SELECT handle, org FROM profiles WHERE platform='x'")}
    org_of = lambda h: orgs.get(h.lower()) or h.lower()  # 소속 배지가 없으면 그 사람 자체가 하나의 출처
    person_since = _ago(s["person_window_days"])
    stats = defaultdict(lambda: {"name": None, "by": set(), "orgs": set(), "orgs_recent": set(), "weeks": set(),
                                 "inter": 0, "ko": 0, "ko_likes": 0, "interests": defaultdict(int)})

    # 1) 직접 고른 계정이 인용·답글한 대상 (retweet은 계정 페이지에서 오지 않지만 다른 경로로 들어오면 센다)
    for r in db.q("SELECT author, ref_author, created_at FROM tweets WHERE kind IN ('retweet','quote','reply') "
                  "AND ref_author IS NOT NULL AND created_at >= ?", _ago(s["company_window_days"])):
        a, ref = r["author"].lower(), r["ref_author"]
        if a not in seeds or ref.lower() in core | {a}:
            continue
        src, ref_org = org_of(a), org_of(ref)
        if src in (ref_org, ref.lower()) or a == ref_org:
            continue  # 같은 회사 사람끼리, 회사와 그 직원 사이의 반응은 독립된 추천이 아님
        st = stats[ref]
        st["inter"] += 1
        st["by"].add(r["author"])
        if interest_of.get(a):
            st["interests"][interest_of[a]] += 1
        st["orgs"].add(src)
        st["weeks"].add(_week(r["created_at"]))
        if r["created_at"] >= person_since:
            st["orgs_recent"].add(src)

    # 2) 한국어 검색에서 반응이 큰 글의 작성자
    for r in db.q(f"SELECT author, author_name, likes, lang FROM tweets WHERE via LIKE '{VIA_X_SEARCH}%' "
                  "AND created_at >= ?", person_since):
        if r["author"].lower() in core or r["lang"] != "ko":
            continue
        st = stats[r["author"]]
        st["name"] = r["author_name"]
        st["ko"] += 1
        st["ko_likes"] += r["likes"] or 0

    names = {r["author"].lower(): r["author_name"] for r in db.q(
        "SELECT author, author_name FROM tweets WHERE created_at >= ?", person_since)}
    proof = _proof(db, core, s, "x")
    handles = {e["handle"].lower(): e["handle"] for e in proof.values()}
    handles.update({h.lower(): h for h in stats})
    keep = set()
    for low, handle in handles.items():
        st, pr = stats.get(handle), proof.get(low)
        if st is None:
            st = {"name": None, "ko": 0, "interests": {}}
        rec = _recommended(db, s, handle, st) if "by" in st else None
        if not rec and not pr:
            continue
        kind, score, reason = rec or (kind_of(db, handle, "x", korean=st["ko"] > 0), 0, "")  # 국내면 꾸준함 검사는 그대로
        if pr:
            score += 10 * len(pr["days"]) + len(pr["used"])
            reason = " · ".join(r for r in (_proof_reason(pr), reason) if r)
        top = max(st["interests"], key=st["interests"].get) if st["interests"] else None  # 가장 많이 반응한 관심사
        db.upsert_candidate(handle, st["name"] or names.get(low), reason, round(score, 1), "x", kind, top,
                            used=len(pr["days"]) if pr else 0)
        keep.add(low)
    _drop_stale(db, "x", keep)


def _recommended(db, s, handle, st):
    """직접 고른 계정의 인용·답글·한국어 검색 반응으로 후보 조건을 채웠나 → (kind, 점수, 이유) 또는 None."""
    kind = kind_of(db, handle, "x", korean=st["ko"] > 0)
    if kind == "company":
        if len(st["orgs"]) < s["company_min_orgs"] or len(st["weeks"]) < s["company_min_weeks"]:
            return None
        g = growth(db, "x", handle) or 0
        score = 5 * len(st["orgs"]) + 3 * len(st["weeks"]) + min(max(g, 0) * 50, 10)  # 떠오르는 회사는 가산
        reason = (f"서로 다른 회사 {len(st['orgs'])}곳의 핵심 계정({', '.join('@' + b for b in sorted(st['by']))})이 "
                  f"{len(st['weeks'])}주에 걸쳐 {st['inter']}번 인용·답글")
        if g >= 0.1:
            reason += f" · 떠오르는 중(30일 팔로워 +{g:.0%})"
    else:
        recent = len(st["orgs_recent"])
        by_core = recent >= s["person_min_orgs"]
        if not by_core and not (st["ko"] >= 2 or st["ko_likes"] >= 200):
            return None
        score = 5 * recent + 3 * st["inter"] + 2 * st["ko"] + 2 * math.log10(1 + st["ko_likes"])
        reasons = []
        if by_core:
            reasons.append(f"서로 다른 회사 {recent}곳의 핵심 계정({', '.join('@' + b for b in sorted(st['by']))})이 "
                           f"인용·답글")
        if st["ko"]:
            reasons.append(f"한국어 글 {st['ko']}개, 반응 합계 ♥{st['ko_likes']:,}")
        reason = " · ".join(reasons)
    return kind, score, reason


def update_threads(db, core_usernames, cfg=None):
    """Threads 발굴 (사용자 승인 로직): 여러 검색어·태그에 반복 등장 + 반응 큰 한국어 작성자.
    같은 단어의 검색·태그는 한 곳으로, 넓은 태그는 반 곳으로 센다. 좋아요는 로그로 줄여 글 하나가 점수를 지배하지 않게."""
    core = {u.lower() for u in core_usernames}
    since = _ago(7)
    stats = defaultdict(lambda: {"name": None, "kw": set(), "likes": 0, "ids": set(), "best": (0, "")})
    for r in db.q("SELECT t.id, t.author, t.author_name, t.likes, t.text, s.via FROM sightings s "
                  "JOIN tweets t ON t.id = s.id WHERE t.platform='threads' AND t.lang='ko' "
                  f"AND (s.via LIKE '{VIA_TH_SEARCH}%' OR s.via LIKE '{VIA_TH_TAG}%') AND s.seen_at >= ?", since):
        if r["author"].lower() in core:
            continue
        st = stats[r["author"]]
        st["name"] = r["author_name"]
        st["kw"].add(r["via"].split(":", 1)[1])
        if r["id"] not in st["ids"]:  # 같은 글이 여러 검색에 나와도 좋아요는 한 번만
            st["ids"].add(r["id"])
            st["likes"] += r["likes"] or 0
            st["best"] = max(st["best"], (r["likes"] or 0, " ".join((r["text"] or "").split())[:80]))
    proof = _proof(db, core, settings(cfg), "threads")
    users = {e["handle"].split("/", 1)[1].lower(): e["handle"].split("/", 1)[1] for e in proof.values()}
    users.update({u.lower(): u for u in stats})
    keep = set()
    for low, user in users.items():
        st, pr = stats.get(user), proof.get(f"threads/{low}")
        score, reasons = 0, []
        if st and (len(st["kw"]) >= 2 or st["likes"] >= 1000):
            specific = [k for k in st["kw"] if k not in BROAD_TAGS]
            places = len(specific) + 0.5 * (len(st["kw"]) - len(specific))
            score = 2 * places + 3 * math.log10(1 + st["likes"])
            reasons.append(f"Threads 검색·태그 {len(st['kw'])}곳 등장({', '.join(sorted(st['kw']))[:80]}), "
                           f"글 {len(st['ids'])}개, ♥{st['likes']:,} · 대표글: {st['best'][1]}")
        if pr:
            score += 10 * len(pr["days"]) + len(pr["used"])
            reasons.insert(0, _proof_reason(pr))
        if not reasons:
            continue
        db.upsert_candidate(f"threads/{user}", st["name"] if st else None, " · ".join(reasons), round(score, 1),
                            "threads", "threads", used=len(pr["days"]) if pr else 0)
        keep.add(f"threads/{low}")
    _drop_stale(db, "threads", keep)


# ---------------- 1·2단계: 인기 → 꾸준함 ----------------
def consistency(db, platform, user, s, interest=None):
    """최근 글로 꾸준함 판단. s = settings(cfg). interest가 있으면 그 분야 낱말로 「분야 글」 비율을 본다 (없으면 AI·개발 글).
    반환: (통과 여부, 설명)."""
    from popme import fieldscale
    field_topic = fieldscale.rules_for(interest)["topic"] if interest else None
    topic_re, topic_name = (field_topic, "분야 글") if field_topic else (TOPIC, "AI·개발 글")
    rows = db.q("SELECT text, likes, created_at FROM tweets WHERE COALESCE(platform,'x')=? AND author=? COLLATE NOCASE "
                "AND created_at >= ?", platform, user, _ago(30))
    if not rows:
        last = db.q("SELECT MAX(created_at) m FROM tweets WHERE COALESCE(platform,'x')=? AND author=? COLLATE NOCASE",
                    platform, user)[0]["m"]
        return False, f"꾸준함 미달: 최근 30일 글 없음 (마지막 글 {last[:10] if last else '모름'})"
    last = max(r["created_at"] for r in rows)
    weeks = {_week(r["created_at"]) for r in rows if r["created_at"] >= _ago(28)}
    topic = sum(1 for r in rows if topic_re.search(r["text"] or "")) / len(rows)
    liked = sum(1 for r in rows if (r["likes"] or 0) >= s["liked_min"])
    checks = [
        (last >= _ago(s["recent_days"]), f"마지막 글 {last[:10]}"),
        (len(rows) >= s["min_posts_30d"], f"30일 글 {len(rows)}개"),
        (len(weeks) >= s["min_active_weeks"], f"최근 4주 중 {len(weeks)}주 활동"),
        (topic >= s["min_topic_share"], f"{topic_name} {topic:.0%}"),
        (liked >= s["min_liked_posts"], f"♥{s['liked_min']}+ 글 {liked}개"),
    ]
    if all(ok for ok, _ in checks):
        return True, f"꾸준함 통과: 30일 글 {len(rows)}개 · {len(weeks)}주 활동 · {topic_name} {topic:.0%}"
    return False, "꾸준함 미달: " + ", ".join(t for ok, t in checks if not ok)


def _judge(db, s, platform, user, kind, checked_at, interest=None, used=0):
    """used: 그 계정 글이 브리핑 카드에 쓰인 날 수 (실적 후보). 실적이 기준을 넘으면 팔로워 기준을 면제한다 —
    팔로워는 「볼 만한 계정인가」를 짐작하는 값이고 브리핑 실적은 직접 증거라서 (2026-12-02: 실적 후보 8명 중 6명이
    국내 계정이라 팔로워 기준에 걸려 있었다)."""
    from popme import fieldscale
    p = db.profile(platform, user)
    f = p["followers"] if p else None
    label = KIND_LABEL[kind]
    if (used or 0) >= s["proof_min_days"]:
        head = (f"{label} 팔로워 {f:,}명" if f is not None else label) + " · 브리핑 실적으로 팔로워 기준 면제"
    else:
        field = (fieldscale.rules_for(interest)["followers"] or {}) if interest else {}
        if interest and interest not in fieldscale.AI_INTERESTS and not field.get(kind):
            # 다른 분야(AI) 기준을 빌리지 않는다 — 그 분야 유명 계정에서 타고 내려간 조사가 쌓일 때까지 판정을 미룬다
            return "pool", f"{label} · 분야 기준 조사 중"
        pass_f, watch_f = field.get(kind) or s["followers"][kind]  # 그 분야 기준 (AI 관심사는 DEFAULTS가 그 기준)
        if f is None:
            return "pool", f"{label} · 팔로워 확인 대기"
        head = f"{label} 팔로워 {f:,}명"
        if f < watch_f:
            return "fail", f"{head} (기준 {pass_f:,})"
        if f < pass_f:
            return "watch", f"{head} · 지켜보기 (기준 {pass_f:,})"
    if kind in EXEMPT:
        return "pass", f"{head} · 꾸준함 검사 면제"
    if not checked_at or checked_at < _ago(s["recheck_days"]):
        return "pool", f"{head} · 꾸준함 확인 대기"
    ok, why = consistency(db, platform, user, s, interest)
    return ("pass" if ok else "fail"), f"{head} · {why}"


def evaluate(db, cfg=None, platform=None):
    """대기 중인 후보마다 1단계(팔로워)·2단계(꾸준함) 판정을 다시 매긴다."""
    s = settings(cfg)
    for c in db.q("SELECT * FROM candidates WHERE status='new' AND COALESCE(stage,'pool') != 'gone'"):
        plat = c["platform"] or "x"
        if platform and plat != platform:
            continue
        user = _split(c["handle"], plat)
        kind = c["kind"] or kind_of(db, user, plat)
        stage, note = _judge(db, s, plat, user, kind, c["checked_at"], c.get("interest"), c.get("used") or 0)
        db.set_candidate_stage(c["handle"], stage, note, kind)


def needs_check(db, cfg, platform):
    """프로필을 열어 확인할 후보 (점수 순, 실행마다 checks_per_run명).
    X는 팔로워가 수집 응답에 실려 오니 꾸준함 확인 대기만, Threads는 팔로워도 프로필에서만 보이니
    지켜보기는 recheck_days, 탈락은 30일 지나면 다시 본다 (팔로워가 지켜보기 기준도 못 넘은 탈락은 제외)."""
    s = settings(cfg)
    fresh = _ago(s["recheck_days"])
    out = []
    for c in db.q("SELECT * FROM candidates WHERE status='new' AND COALESCE(platform,'x')=? "
                  "AND stage IN ('pool','watch','fail') ORDER BY score DESC", platform):
        if c["stage"] == "pool":
            due = (c["checked_at"] or "") < fresh
        elif platform != "threads":
            due = False
        else:  # 지켜보기·탈락은 팔로워를 마지막으로 본 때 기준
            p = db.profile("threads", _split(c["handle"], platform))
            seen = (p["seen_at"] if p else "") or ""
            if c["stage"] == "watch":
                due = seen < fresh
            else:
                due = seen < _ago(30) and p is not None and p["followers"] >= s["followers"]["threads"][1]
        if due:
            out.append(c["handle"])
        if len(out) >= s["checks_per_run"]:
            break
    return out


# ---------------- 승인 계정 정기 점검 ----------------
def review(db, cfg=None, platform=None):
    """승인한 국내 X·Threads 계정에 꾸준함 기준을 다시 적용. 처음 못 미친 때를 기록해 둔다."""
    s = settings(cfg)
    for c in db.q("SELECT * FROM candidates WHERE status='added'"):
        plat = c["platform"] or "x"
        if platform and plat != platform:
            continue
        user = _split(c["handle"], plat)
        if (c["kind"] or kind_of(db, user, plat)) in EXEMPT:
            continue
        ok, why = consistency(db, plat, user, s, c["interest"] if "interest" in c.keys() else None)
        db.set_fail_since(c["handle"], None if ok else (c["fail_since"] or _now().isoformat()), why)


def to_review(db, cfg=None):
    """정리 추천: 꾸준함 기준에 review_after_days(4주) 넘게 못 미쳤거나, 마지막 글이 그보다 오래된 승인 계정
    + 글은 많이 들어오는데 브리핑에 안 쓰이는 승인 계정 (idle). 「그대로 두기」를 누른 계정(kept_at)은 빼고."""
    s = settings(cfg)
    cutoff = _ago(s["review_after_days"])
    out = []
    for c in db.q("SELECT * FROM candidates WHERE status='added' AND fail_since IS NOT NULL AND kept_at IS NULL "
                  "ORDER BY handle"):
        plat = c["platform"] or "x"
        last = db.q("SELECT MAX(created_at) m FROM tweets WHERE COALESCE(platform,'x')=? AND author=? COLLATE NOCASE",
                    plat, _split(c["handle"], plat))[0]["m"]
        if c["fail_since"] <= cutoff or (last or "") <= cutoff:
            out.append({**c, "last_post": last})
    seen = {c["handle"].lower() for c in out}
    return out + [c for c in idle(db, s) if c["handle"].lower() not in seen]


def _posts30(db):
    """(platform, 작성자 소문자) → 최근 30일에 들어온 글 수 (보는 데 드는 몫)."""
    return {(r["p"], r["a"]): r["n"] for r in db.q(
        "SELECT COALESCE(platform,'x') p, lower(author) a, COUNT(*) n FROM tweets WHERE created_at >= ? "
        "GROUP BY p, a", _ago(30))}


def account_ledger(db, s=None):
    """승인한 계정마다 들인 것(30일 글 수)과 얻은 것(브리핑 카드에 쓰인 횟수 — 30일·8주) → 화면용 장부와 정리 판단에 쓴다."""
    s = s or settings(None)
    led, posts = ledger(db, s["proof_window_days"]), _posts30(db)
    cut30 = (_now().date() - timedelta(days=30)).isoformat()
    out = []
    for c in db.q("SELECT * FROM candidates WHERE status='added' ORDER BY handle"):
        plat = c["platform"] or "x"
        e = led.get(c["handle"].lower())
        used = e["used"] if e else []
        out.append({**c, "posts30": posts.get((plat, _split(c["handle"], plat).lower()), 0),
                    "used30": sum(1 for d in used if d >= cut30), "used56": len(used)})
    return out


def idle(db, s):
    """글은 많이 들어오는데 브리핑에 안 쓰이는 승인 계정. 수습 기간은 근거가 쌓이는 속도에 맞춘다:
    글이 많은 계정(idle_heavy_posts)은 추가 2주 뒤, 보통 계정(idle_posts)은 review_after_days(4주) 뒤부터 본다.
    (2026-12-02의 business·nypost는 추가 2주 만에 글 1,800·680개, 브리핑 0번 — 4주를 기다릴 근거가 이미 있었다.)
    글이 적은 계정은 둬도 부담이 없어서 묻지 않는다. 「n일 동안」은 추가한 뒤로만 센다."""
    now = _now()
    out = []
    for c in account_ledger(db, s):
        since = c.get("added_at") or c.get("updated_at")
        if c.get("kept_at") or not since:
            continue
        age = (now - datetime.fromisoformat(since)).days
        n = c["posts30"]
        if n >= s["idle_heavy_posts"] and age >= 14 and not c["used30"]:
            note = f"30일 글 {n:,}개 · 브리핑에 {min(age, 30)}일 동안 0번"
        elif n >= s["idle_posts"] and age >= s["review_after_days"] and not c["used56"]:
            note = f"30일 글 {n:,}개 · 브리핑에 {min(age, s['proof_window_days'])}일 동안 0번"
        else:
            continue
        out.append({**c, "check_note": note, "reason": "", "last_post": None, "idle": True})  # 근거는 장부만
    return out


def added(db, platform):
    return [c for c in db.q("SELECT * FROM candidates WHERE status='added' ORDER BY score DESC")
            if (c.get("platform") or "x") == platform]


# ---------------- 화면용: 기준은 태그로, 추천 이유는 브리핑의 AI 판단으로 ----------------
CARD_TITLE = re.compile(r"^@([\w.]+)\s*[—–-]+\s*(.+)$")
VERDICTS = ("비추천", "보류", "추천")


def verdict_of(head):
    """발굴 카드 제목의 뒷부분 → (판정 뺀 이유, 판정). 판정 낱말은 앞 12자 안에서 찾는다 — AI는 "판단 보류: 대표글 없음"처럼도 쓴다.
    예전엔 맨 앞에 있을 때만 봐서 그런 카드가 「추천」으로 저장됐다 (2026-10~11 다섯 건)."""
    m = re.match(r"^(.{0,12}?)(비추천|보류)\s*[:：]?\s*", head)
    if m:
        return head[m.end():].strip() or head, m.group(2)
    return re.sub(r"^추천\s*[:：]?\s*", "", head) or head, "추천"


def remember_verdicts(db, items, date):
    """브리핑 발굴 카드("@handle — 볼 만한 이유" / "— 비추천: 이유" / "— 보류: 이유")를 후보에 붙여 둔다.
    발굴 탭이 브리핑과 같은 판단을 보여 주게 — AI를 다시 부르지 않는다."""
    known = defaultdict(list)
    for c in db.q("SELECT handle FROM candidates"):
        known[c["handle"].split("/")[-1].lower()].append(c["handle"])
    for it in items:
        m = CARD_TITLE.match((it.get("title") or "").strip()) if it.get("cat") == "발굴" else None
        if not m:
            continue
        head, verdict = verdict_of(m.group(2).strip())
        links = [l.get("url") for l in it.get("links") or [] if l.get("url")]
        note = json.dumps({"title": head, "body": (it.get("body") or "").strip(), "date": date,
                           "link": links[0] if links else ""}, ensure_ascii=False)
        for handle in known.get(m.group(1).lower(), []):
            db.set_candidate_ai(handle, verdict, note)


def backfill_verdicts(db, n=14):
    """최근 브리핑 n개의 발굴 카드로 AI 판단을 채운다 (오래된 것부터 → 최신 판단이 남는다). 업데이트 직후 한 번."""
    for b in reversed(db.q("SELECT date, items FROM briefings WHERE items IS NOT NULL ORDER BY date DESC LIMIT ?", n)):
        try:
            payload = json.loads(b["items"])
        except ValueError:
            continue
        items = payload.get("items", []) if isinstance(payload, dict) else payload
        remember_verdicts(db, [it for it in items if isinstance(it, dict)], b["date"])


def _count(n):
    n = int(n.replace(",", ""))
    return f"{n / 10000:.1f}만".replace(".0만", "만") if n >= 10000 else f"{n:,}"


def tags(c):
    """기준 판정(check_note)·발굴 근거(reason) 문장 → 짧은 태그 [{text, tone, tip}] 와 대표글.
    tone: ok(통과) | bad(미달) | "" . 모르는 모양은 문장 그대로 태그로 (잘리면 tip에 전체)."""
    out, quote = [], ""

    def add(text, tone="", tip=""):
        out.append({"text": text if len(text) <= 28 else text[:27] + "…", "tone": tone,
                    "tip": tip or (text if len(text) > 28 else "")})
    for part in [p.strip() for p in (c.get("check_note") or "").split(" · ") if p.strip()]:
        if m := re.fullmatch(r"(.+?) 팔로워 ([\d,]+)명", part):
            add(m.group(1)), add(f"팔로워 {_count(m.group(2))}")
        elif part == "브리핑 실적으로 팔로워 기준 면제":
            add("팔로워 기준 면제", "ok", "브리핑에 글이 여러 번 쓰인 계정은 팔로워 수를 보지 않아요")
        elif m := re.fullmatch(r"브리핑에 (\d+)일 동안 0번", part):
            add(f"브리핑 {m.group(1)}일 0번", "bad", f"최근 {m.group(1)}일 동안 이 계정 글이 브리핑 카드에 한 번도 쓰이지 않았어요")
        elif m := re.fullmatch(r"30일 글 ([\d,]+)개", part):
            add(f"30일 글 {m.group(1)}개")
        elif part == "꾸준함 검사 면제":
            add("꾸준함 면제", "ok", "세계 기업·개인 계정은 꾸준함 검사를 하지 않아요")
        elif m := re.fullmatch(r"꾸준함 통과: (.+)", part):
            add("꾸준함 ✓", "ok"), add(m.group(1))
        elif m := re.fullmatch(r"꾸준함 미달: (.+)", part):
            add("꾸준함 미달", "bad")
            for why in m.group(1).split(", "):
                add(why, "bad")
        else:
            add(part)
    for part in [p.strip() for p in (c.get("reason") or "").split(" · ") if p.strip()]:
        if m := re.match(r"서로 다른 회사 (\d+)곳의 핵심 계정\((.+?)\)이 (?:(\d+)주에 걸쳐 (\d+)번 )?", part):
            text = f"회사 {m.group(1)}곳이 " + (f"{m.group(3)}주간 {m.group(4)}번 " if m.group(3) else "") + "언급"
            add(text, "", f"{m.group(2)}이 인용·답글")
        elif m := re.fullmatch(r"떠오르는 중\(30일 팔로워 (\+\d+%)\)", part):
            add(f"떠오르는 중 {m.group(1)}", "ok")
        elif m := re.fullmatch(r"한국어 글 (\d+)개, 반응 합계 (♥[\d,]+)", part):
            add(f"한국어 글 {m.group(1)}개 {m.group(2)}")
        elif m := re.fullmatch(r"Threads 검색·태그 (\d+)곳 등장\((.*?)\), 글 (\d+)개, (♥[\d,]+)", part):
            add(f"검색·태그 {m.group(1)}곳 등장", "", m.group(2)), add(f"글 {m.group(3)}개 {m.group(4)}")
        elif m := re.fullmatch(r"브리핑 카드 (\d+)일 쓰임: (.*)", part):
            add(f"브리핑 {m.group(1)}일 쓰임", "ok", m.group(2))
            quote = quote or "브리핑에 쓰인 글: " + m.group(2)
        elif part.startswith("대표글: "):
            quote = part[len("대표글: "):]
        else:
            add(part)
    return out, quote


def for_view(c):
    """발굴 탭 카드: 원래 칸 + tags·quote + ai({verdict, title, body, date, link} 또는 None)."""
    t, quote = tags(c)
    try:
        ai = {"verdict": c["ai_verdict"], **json.loads(c["ai_note"])} if c.get("ai_note") else None
    except ValueError:
        ai = None
    return {**c, "tags": t, "quote": quote, "ai": ai}


def candidates(db, limit=10):
    """화면·브리핑에 보일 후보: 1·2단계를 통과한 것만."""
    return db.q("SELECT * FROM candidates WHERE status='new' AND stage='pass' ORDER BY score DESC LIMIT ?", limit)
