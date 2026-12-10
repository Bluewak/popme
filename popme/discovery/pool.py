"""0단계 후보 풀: 직접 고른 계정의 인용·답글, 한국어 검색, Threads 태그·검색, 브리핑 실적으로 후보를 올린다."""
import math
from collections import defaultdict

from popme.collectors import VIA_TH_SEARCH, VIA_TH_TAG, VIA_X_SEARCH
from popme.discovery import common, ledger


# 넓은 태그는 아무나 걸리므로 등장 횟수를 절반만 인정
BROAD_TAGS = {"AI Threads", "Tech Threads", "AI", "인공지능AI", "AGI", "GPT", "AI 소식"}


def growth(db, platform, handle, days=30):
    """팔로워 증가율 (days일 전 기록이 있을 때만)."""
    now = db.profile(platform, handle)
    old = db.q("SELECT followers FROM profile_snapshots WHERE platform=? AND handle=? AND day <= ? "
               "ORDER BY day DESC LIMIT 1", platform, handle, common.ago(days)[:10])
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


def _proof(db, watched, s, platform):
    """실적 후보: 안 보는 계정 중 그 글이 브리핑 카드에 서로 다른 날 proof_min_days번 이상 쓰인 계정."""
    out = {}
    for low, e in ledger.ledger(db, s["proof_window_days"]).items():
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
    s = common.settings(cfg)
    core = {h.lower() for h in core_handles}
    seeds = core if seeds is None else {h.lower() for h in seeds}
    interest_of = _interest_of(cfg)
    orgs = {r["handle"].lower(): (r["org"] or "").lower() for r in db.q("SELECT handle, org FROM profiles WHERE platform='x'")}
    org_of = lambda h: orgs.get(h.lower()) or h.lower()  # 소속 배지가 없으면 그 사람 자체가 하나의 출처
    person_since = common.ago(s["person_window_days"])
    stats = defaultdict(lambda: {"name": None, "by": set(), "orgs": set(), "orgs_recent": set(), "weeks": set(),
                                 "inter": 0, "ko": 0, "ko_likes": 0, "interests": defaultdict(int)})

    # 1) 직접 고른 계정이 인용·답글한 대상 (retweet은 계정 페이지에서 오지 않지만 다른 경로로 들어오면 센다)
    for r in db.q("SELECT author, ref_author, created_at FROM tweets WHERE kind IN ('retweet','quote','reply') "
                  "AND ref_author IS NOT NULL AND created_at >= ?", common.ago(s["company_window_days"])):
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
        st["weeks"].add(common.week(r["created_at"]))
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
        kind, score, reason = rec or (common.kind_of(db, handle, "x", korean=st["ko"] > 0), 0, "")  # 국내면 꾸준함 검사는 그대로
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
    kind = common.kind_of(db, handle, "x", korean=st["ko"] > 0)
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
    since = common.ago(7)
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
    proof = _proof(db, core, common.settings(cfg), "threads")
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
