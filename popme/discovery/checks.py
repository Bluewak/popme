"""1·2단계 판정과 승인 계정 점검: 갈래·분야별 팔로워 기준, 국내 X·Threads 꾸준함, 정리 추천."""
import re

from popme.discovery import common, ledger


EXEMPT = ("company", "global")  # 꾸준함 검사 면제
# 영어 낱말은 앞뒤가 영문자가 아닐 때만 센다 ("AI가"는 걸리고 said·again은 안 걸리게 — 예전엔 FoxNews가 AI 글 57%로 나왔다)
TOPIC = re.compile(r"인공지능|에이전트|클로드|코덱스|제미나이|바이브|코딩|개발|오픈소스|프롬프트|모델|자동화|커서|깃허브|"
                   r"앤트로픽|오픈AI|딥러닝|머신러닝|"
                   r"(?<![A-Za-z])(?:AI|agents?|LLMs?|GPTs?|Claude|Codex|Gemini|MCP|open.?source|prompts?|models?|"
                   r"APIs?|Cursor|GitHub|OpenAI|Anthropic|deep.?learning|machine.?learning)(?![A-Za-z])", re.I)


# ---------------- 1·2단계: 인기 → 꾸준함 ----------------
def consistency(db, platform, user, s, interest=None):
    """최근 글로 꾸준함 판단. s = settings(cfg). interest가 있으면 그 분야 낱말로 「분야 글」 비율을 본다 (없으면 AI·개발 글).
    반환: (통과 여부, 설명)."""
    from popme import fieldscale
    field_topic = fieldscale.rules_for(interest)["topic"] if interest else None
    topic_re, topic_name = (field_topic, "분야 글") if field_topic else (TOPIC, "AI·개발 글")
    rows = db.q("SELECT text, likes, created_at FROM tweets WHERE COALESCE(platform,'x')=? AND author=? COLLATE NOCASE "
                "AND created_at >= ?", platform, user, common.ago(30))
    if not rows:
        last = db.q("SELECT MAX(created_at) m FROM tweets WHERE COALESCE(platform,'x')=? AND author=? COLLATE NOCASE",
                    platform, user)[0]["m"]
        return False, f"꾸준함 미달: 최근 30일 글 없음 (마지막 글 {last[:10] if last else '모름'})"
    last = max(r["created_at"] for r in rows)
    weeks = {common.week(r["created_at"]) for r in rows if r["created_at"] >= common.ago(28)}
    topic = sum(1 for r in rows if topic_re.search(r["text"] or "")) / len(rows)
    liked = sum(1 for r in rows if (r["likes"] or 0) >= s["liked_min"])
    checks = [
        (last >= common.ago(s["recent_days"]), f"마지막 글 {last[:10]}"),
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
    label = common.KIND_LABEL[kind]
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
    if not checked_at or checked_at < common.ago(s["recheck_days"]):
        return "pool", f"{head} · 꾸준함 확인 대기"
    ok, why = consistency(db, platform, user, s, interest)
    return ("pass" if ok else "fail"), f"{head} · {why}"


def evaluate(db, cfg=None, platform=None):
    """대기 중인 후보마다 1단계(팔로워)·2단계(꾸준함) 판정을 다시 매긴다."""
    s = common.settings(cfg)
    for c in db.q("SELECT * FROM candidates WHERE status='new' AND COALESCE(stage,'pool') != 'gone'"):
        plat = c["platform"] or "x"
        if platform and plat != platform:
            continue
        user = common.split(c["handle"], plat)
        kind = c["kind"] or common.kind_of(db, user, plat)
        stage, note = _judge(db, s, plat, user, kind, c["checked_at"], c.get("interest"), c.get("used") or 0)
        db.set_candidate_stage(c["handle"], stage, note, kind)


def needs_check(db, cfg, platform):
    """프로필을 열어 확인할 후보 (점수 순, 실행마다 checks_per_run명).
    X는 팔로워가 수집 응답에 실려 오니 꾸준함 확인 대기만, Threads는 팔로워도 프로필에서만 보이니
    지켜보기는 recheck_days, 탈락은 30일 지나면 다시 본다 (팔로워가 지켜보기 기준도 못 넘은 탈락은 제외)."""
    s = common.settings(cfg)
    fresh = common.ago(s["recheck_days"])
    out = []
    for c in db.q("SELECT * FROM candidates WHERE status='new' AND COALESCE(platform,'x')=? "
                  "AND stage IN ('pool','watch','fail') ORDER BY score DESC", platform):
        if c["stage"] == "pool":
            due = (c["checked_at"] or "") < fresh
        elif platform != "threads":
            due = False
        else:  # 지켜보기·탈락은 팔로워를 마지막으로 본 때 기준
            p = db.profile("threads", common.split(c["handle"], platform))
            seen = (p["seen_at"] if p else "") or ""
            if c["stage"] == "watch":
                due = seen < fresh
            else:
                due = seen < common.ago(30) and p is not None and p["followers"] >= s["followers"]["threads"][1]
        if due:
            out.append(c["handle"])
        if len(out) >= s["checks_per_run"]:
            break
    return out


# ---------------- 승인 계정 정기 점검 ----------------
def review(db, cfg=None, platform=None):
    """승인한 국내 X·Threads 계정에 꾸준함 기준을 다시 적용. 처음 못 미친 때를 기록해 둔다."""
    s = common.settings(cfg)
    for c in db.q("SELECT * FROM candidates WHERE status='added'"):
        plat = c["platform"] or "x"
        if platform and plat != platform:
            continue
        user = common.split(c["handle"], plat)
        if (c["kind"] or common.kind_of(db, user, plat)) in EXEMPT:
            continue
        ok, why = consistency(db, plat, user, s, c["interest"] if "interest" in c.keys() else None)
        db.set_fail_since(c["handle"], None if ok else (c["fail_since"] or common.now().isoformat()), why)


def to_review(db, cfg=None):
    """정리 추천: 꾸준함 기준에 review_after_days(4주) 넘게 못 미쳤거나, 마지막 글이 그보다 오래된 승인 계정
    + 글은 많이 들어오는데 브리핑에 안 쓰이는 승인 계정 (idle). 「그대로 두기」를 누른 계정(kept_at)은 빼고."""
    s = common.settings(cfg)
    cutoff = common.ago(s["review_after_days"])
    out = []
    for c in db.q("SELECT * FROM candidates WHERE status='added' AND fail_since IS NOT NULL AND kept_at IS NULL "
                  "ORDER BY handle"):
        plat = c["platform"] or "x"
        last = db.q("SELECT MAX(created_at) m FROM tweets WHERE COALESCE(platform,'x')=? AND author=? COLLATE NOCASE",
                    plat, common.split(c["handle"], plat))[0]["m"]
        if c["fail_since"] <= cutoff or (last or "") <= cutoff:
            out.append({**c, "last_post": last})
    seen = {c["handle"].lower() for c in out}
    return out + [c for c in ledger.idle(db, s) if c["handle"].lower() not in seen]
