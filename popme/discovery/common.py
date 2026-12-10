"""발굴 공통: 설정(DEFAULTS·settings), 계정 갈래(kind_of), 시간 도우미."""
from datetime import date, datetime, timedelta, timezone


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


KIND_LABEL = {"company": "세계 기업", "global": "세계 개인", "ko": "국내 X", "threads": "Threads"}


def settings(cfg):
    d = (cfg or {}).get("discovery", {})
    s = {**DEFAULTS, **{k: v for k, v in d.items() if k != "followers"}}
    s["followers"] = {**DEFAULTS["followers"], **d.get("followers", {})}
    return s


def now():
    return datetime.now(timezone.utc)


def ago(days):
    return (now() - timedelta(days=days)).isoformat()


def week(iso):
    y, w, _ = date.fromisoformat(iso[:10]).isocalendar()
    return f"{y}-W{w:02d}"


def split(handle, platform):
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
