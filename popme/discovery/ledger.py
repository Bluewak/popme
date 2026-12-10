"""발굴 장부: 계정 글이 브리핑 카드에 쓰인 기록(실적·정리 추천의 근거)과 브리핑 발굴 카드의 AI 판단 기억."""
import json
import re
from collections import defaultdict
from datetime import datetime, timedelta

from popme.discovery import common


# ---------------- 브리핑 장부: 어느 계정의 글이 브리핑 카드에 쓰였나 ----------------
X_POST = re.compile(r"x\.com/(\w+)/status/(\d+)")
TH_POST = re.compile(r"threads\.(?:com|net)/@([\w.]+)/post/")


def ledger(db, days):
    """최근 days일 브리핑 카드(발굴 카드 제외)에 쓰인 글 → 계정(소문자, Threads는 'threads/이름')별
    {handle, days: 그 계정 글이 직접 쓰인 날, used: 쓰인 날짜 목록(직접 + 리트윗·인용으로 실어 온 것, 카드마다 하나), titles}.
    브리핑 AI가 관심사를 보고 고른 결과를 그대로 쓴다 — 낱말 사전도, AI 추가 호출도 없다."""
    since = (common.now().date() - timedelta(days=days)).isoformat()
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


def _posts30(db):
    """(platform, 작성자 소문자) → 최근 30일에 들어온 글 수 (보는 데 드는 몫)."""
    return {(r["p"], r["a"]): r["n"] for r in db.q(
        "SELECT COALESCE(platform,'x') p, lower(author) a, COUNT(*) n FROM tweets WHERE created_at >= ? "
        "GROUP BY p, a", common.ago(30))}


def account_ledger(db, s=None):
    """승인한 계정마다 들인 것(30일 글 수)과 얻은 것(브리핑 카드에 쓰인 횟수 — 30일·8주) → 화면용 장부와 정리 판단에 쓴다."""
    s = s or common.settings(None)
    led, posts = ledger(db, s["proof_window_days"]), _posts30(db)
    cut30 = (common.now().date() - timedelta(days=30)).isoformat()
    out = []
    for c in db.q("SELECT * FROM candidates WHERE status='added' ORDER BY handle"):
        plat = c["platform"] or "x"
        e = led.get(c["handle"].lower())
        used = e["used"] if e else []
        out.append({**c, "posts30": posts.get((plat, common.split(c["handle"], plat).lower()), 0),
                    "used30": sum(1 for d in used if d >= cut30), "used56": len(used)})
    return out


def idle(db, s):
    """글은 많이 들어오는데 브리핑에 안 쓰이는 승인 계정. 수습 기간은 근거가 쌓이는 속도에 맞춘다:
    글이 많은 계정(idle_heavy_posts)은 추가 2주 뒤, 보통 계정(idle_posts)은 review_after_days(4주) 뒤부터 본다.
    (2026-12-02의 business·nypost는 추가 2주 만에 글 1,800·680개, 브리핑 0번 — 4주를 기다릴 근거가 이미 있었다.)
    글이 적은 계정은 둬도 부담이 없어서 묻지 않는다. 「n일 동안」은 추가한 뒤로만 센다."""
    now = common.now()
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
