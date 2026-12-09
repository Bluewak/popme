"""소식 카드 형식: 분류 8칸, AI가 준 카드 검사·정리(지어낸 링크 버리기), 저장된 카드 보여 주기·헤드라인.
카드를 만드는 일(프롬프트·AI 호출)은 popme/briefing.py."""
import json
import logging
import re

log = logging.getLogger(__name__)


# 분류 8칸 — 관심사가 달라도 같은 칸을 쓴다 (docs/INTERESTS-DESIGN.md 3-1). 화면은 카드가 있는 칸만 보여 준다
CATS = ["혜택·비용", "보안·장애", "규제·정책", "업데이트·단종", "새 모델·도구", "방법·흐름", "사례·커뮤니티", "발굴"]


OLD_CATS = {"혜택": "혜택·비용", "업데이트": "업데이트·단종", "흐름": "방법·흐름", "오픈소스": "새 모델·도구",
            "커뮤니티": "사례·커뮤니티"}  # 예전 브리핑은 보여 줄 때만 새 칸으로 (저장된 건 그대로)


VERSION_RE = re.compile(r"\bv?\d+\.\d+(\.\d+)+\b")


def title_problems(title):
    """코드로 기계적으로 잴 수 있는 제목 규칙만 검사 (뜻이 통하는지는 모델 몫)."""
    p = []
    if len(title) > 38:
        p.append(f"{len(title)}자 (35자 이내)")
    if VERSION_RE.search(title):
        p.append("버전 번호가 제목에 있음")
    return p


def short(s, n):
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[:n - 1] + "…"


def clean_items(raw, data, tags=()):
    """모델이 준 카드를 검사·정리: 빠진 칸 채우기, 허용값 맞추기, 데이터에 없는 링크 버리기.
    tags: 고른 관심사의 태그. 그 밖의 태그는 버리고, 관심사가 하나면 모든 카드에 그 태그."""
    known = {u.rstrip("/.,)") for u in re.findall(r"https?://[^\s|<>\"]+", data)}
    out, dropped = [], 0
    for it in raw.get("items", []):
        if not isinstance(it, dict) or not it.get("title"):
            continue
        links = []
        for l in it.get("links") or []:
            url = str((l or {}).get("url", "")).rstrip("/.,)")
            if url in known:
                links.append({"label": short(l.get("label") or "원문", 14), "url": url})
            else:
                dropped += 1  # 데이터에 없는 URL = 지어낸 링크일 수 있음
        rel = it.get("rel")
        cat = OLD_CATS.get(it.get("cat"), it.get("cat"))
        if len(tags) == 1:
            card_tags = list(tags)
        else:
            card_tags = list(dict.fromkeys(t for t in (it.get("tags") or []) if t in tags))[:2]
        out.append({
            "cat": cat if cat in CATS else "사례·커뮤니티",
            "status": "확인됨" if it.get("status") == "확인됨" else "미확인",
            "urgent": bool(it.get("urgent")),
            "rel": rel if rel in (1, 2, 3) else 2,
            "title": " ".join(str(it["title"]).split()),
            "me": short(it.get("me"), 16),
            "todo": short(it.get("todo"), 16),
            "chips": [short(c, 10) for c in (it.get("chips") or [])][:3],
            "tags": card_tags,
            "body": " ".join(str(it.get("body", "")).split()),
            "links": links[:2],
        })
    if dropped:
        log.warning("데이터에 없는 링크 %d개 버림", dropped)
    lines = [short(l, 80) for l in raw.get("lines", []) if isinstance(l, str) and l.strip()]
    return {"items": out, "lines": lines}


def headlines_from(items, n=8):
    """카드 → 말풍선·알림용 헤드라인 (중요도·긴급 순)."""
    top = sorted(items, key=lambda it: (-it["rel"], not it["urgent"]))[:n]
    return [{"md": it["title"], "urgent": it["urgent"], "status": it["status"]} for it in top if it["cat"] != "발굴"]


def load_payload(b):
    """저장된 카드 JSON (예전 글 형식 브리핑이면 None)."""
    try:
        return json.loads(b["items"]) if b and b.get("items") else None
    except ValueError:
        return None


def for_view(payload):
    """저장된 카드 → 화면용: 예전 분류는 새 칸으로, 태그 칸이 없던 예전 카드는 []."""
    items = [{**it, "cat": OLD_CATS.get(it.get("cat"), it.get("cat")), "tags": it.get("tags") or []}
             for it in payload["items"]]
    return items
