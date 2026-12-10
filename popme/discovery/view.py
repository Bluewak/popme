"""발굴 탭·브리핑에 보일 후보와 꼬리표."""
import json
import re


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
