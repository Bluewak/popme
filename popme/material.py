"""브리핑·질문 답변 재료 모으기: 보는 X·Threads 계정 글, 여러 사람이 반응한 글, 한국어 검색 글, RSS, 발굴 후보, 일정.
글을 어느 시각부터 넣을지(window_start·briefing_start)도 여기서 정한다. 재료로 AI에게 쓰게 하는 일은 popme/briefing.py."""
import json
import logging
import re
from datetime import datetime, timedelta, timezone

from popme import accounts, agenda, catalog, clock, discovery, event_weather, stories, topics
from popme.accounts import X_LATE_PER_ACCOUNT, X_LOOKBACK
from popme.collectors import VIA_TH_SEARCH, VIA_TH_TAG, VIA_X_SEARCH

log = logging.getLogger(__name__)


def _local(iso):
    if not iso:
        return "?"
    return datetime.fromisoformat(iso).astimezone(clock.tz()).strftime("%m-%d %H:%M")


def _tweet_line(t):
    link = t.get("link") or f"https://x.com/{t['author']}/status/{t['id']}"
    tag = {"retweet": f"RT @{t['ref_author']}", "quote": f"인용 @{t['ref_author']}",
           "reply": f"답글 @{t['ref_author']}"}.get(t["kind"], "")
    urls = json.loads(t["urls"] or "[]")
    text = " ".join((t["text"] or "").split())[:700]
    return (f"- [{_local(t['created_at'])}] {('(' + tag + ') ') if tag else ''}{text}"
            f" | ♥{t['likes']} | {link}{(' | 링크: ' + ' '.join(urls)) if urls else ''}")


BADGE = {"new": "새로 생김", "changed": "바뀜", "deleted": "지워짐"}


def events_block(db, cfg):
    """반환: (위젯용 항목 리스트, 브리핑용 텍스트). 최근 36시간 안에 바뀐 일정에는 배지를 단다."""
    days = cfg.get("calendar", {}).get("days_ahead", cfg.get("timetree", {}).get("days_ahead", 2))
    today, items = agenda.upcoming(db, int(days))
    try:
        event_weather.attach(db, items)  # 장소가 있는 일정에 그날 그곳 날씨
    except Exception:
        pass
    recent = (datetime.now(timezone.utc) - timedelta(hours=36)).isoformat()
    out, lines, cur = [], [], None
    for e in items:
        badge = BADGE.get(e["change_kind"], "") if (e["changed_at"] or "") >= recent else ""
        label = agenda.day_label(e["day"], today)
        holiday = e["id"].startswith("holiday:")
        w = e.get("weather")
        out.append({"day": label, "time": e["time"] or "종일", "title": e["title"] + e["note"],
                    "badge": badge, "holiday": holiday,
                    "weather": f"{w['place']} {w['chip']}" if w else ""})
        if label != cur:
            lines.append(f"### {label}")
            cur = label
        wtxt = f" (날씨: {w['place']} {w['chip']})" if w else ""
        lines.append(f"- {e['time'] or '종일'} {e['title']}{e['note']}{' (공휴일)' if holiday else ''}"
                     f"{f' [{badge}]' if badge else ''}{wtxt}")
    gone = db.q("SELECT title, start_at FROM events WHERE deleted=1 AND changed_at >= ?", recent)
    for g in gone:
        lines.append(f"- [지워짐] {g['title']} (원래 {_local(g['start_at'])})")
        out.append({"day": "최근 지워짐", "time": _local(g["start_at"]), "title": g["title"],
                    "badge": "지워짐", "holiday": False})
    return out, "\n".join(lines) or "(일정 데이터 없음)"


def prev_briefing_at(db):
    """사이 글(late_posts)을 고를 기준: 오늘 전 마지막 브리핑을 만든 시각. 그 뒤에 처음 받은 글은 어느 브리핑에도 안 들어갔다.
    (window_start처럼 1시간을 당기면 브리핑 직전 수집에서 받은 글이 다음 날 또 들어간다.) 오늘 다시 만들 때도 같은 기준. 처음이면 None."""
    rows = db.q("SELECT created_at FROM briefings WHERE date < ? ORDER BY date DESC LIMIT 1", clock.now().strftime("%Y-%m-%d"))
    return rows[0]["created_at"] if rows else None


def late_posts(db, handle, since_iso, seen_after):
    """돌아가며 보는 계정의 사이 글: since_iso 전에 올라왔지만 seen_after 뒤에 처음 받은 글 (X_LOOKBACK 안).
    그 계정 페이지를 seen_after 전에 연 적이 있을 때만 (via = user:<handle>) — 처음 연 계정의 지난 글이 쏟아지지 않게.
    리트윗·인용 원문이나 발굴 확인으로 들어온 글은 그 페이지를 본 게 아니라 치지 않는다.
    며칠 지난 글은 큰 것만: 반응 큰 X_LATE_PER_ACCOUNT개, 남에게 단 답글은 빼고. 시간순으로."""
    early = (datetime.fromisoformat(since_iso) - X_LOOKBACK).isoformat()
    rows = db.q("SELECT * FROM tweets WHERE platform='x' AND author = ? COLLATE NOCASE AND created_at < ? AND created_at >= ? "
                "AND collected_at > ? AND NOT (kind = 'reply' AND COALESCE(ref_author, '') <> author COLLATE NOCASE) "
                "AND EXISTS (SELECT 1 FROM tweets o WHERE o.author = ? COLLATE NOCASE AND o.via = ? COLLATE NOCASE AND o.collected_at <= ?) "
                "ORDER BY likes DESC LIMIT ?",
                handle, since_iso, early, seen_after, handle, f"user:{handle}", seen_after, X_LATE_PER_ACCOUNT)
    return sorted(rows, key=lambda t: t["created_at"] or "")


def late_lines(db, where, args, since_iso, seen_after, limit):
    """검색·태그·Threads 계정 글 중 since_iso 전에 올라왔지만 seen_after(지난 브리핑) 뒤에 처음 받은 글 (X_LOOKBACK 안),
    반응 큰 limit개를 시간순으로. 늦게 받은 글은 「올라온 시각」 구간 밖이라 어느 브리핑에도 못 들어갔다 —
    2026-10-31 카카오 AI TOP 100 예선 후기(Threads 태그, ♥150+)는 사흘 넘게 늦게 받아 빠졌다 (W44 Threads 태그 지연 중앙값 71시간)."""
    if not seen_after:
        return []
    early = (datetime.fromisoformat(since_iso) - X_LOOKBACK).isoformat()
    rows = db.q(f"SELECT * FROM tweets WHERE {where} AND created_at < ? AND created_at >= ? AND collected_at > ? "
                f"ORDER BY likes DESC LIMIT {int(limit)}", *args, since_iso, early, seen_after)
    return sorted(rows, key=lambda t: t["created_at"] or "")


def threads_late(db, user, since_iso, seen_after):
    """Threads 계정의 늦게 받은 글. X late_posts처럼 그 계정 글을 seen_after 전에도 받은 적이 있을 때만 (새로 더한 계정의 지난 글이 쏟아지지 않게)."""
    if not seen_after or not db.q("SELECT 1 FROM tweets WHERE platform='threads' AND author = ? COLLATE NOCASE "
                                  "AND collected_at <= ? LIMIT 1", user, seen_after):
        return []
    return late_lines(db, "platform='threads' AND author = ? COLLATE NOCASE", [user], since_iso, seen_after,
                      X_LATE_PER_ACCOUNT)


SEARCH_LINES = 15  # 검색·태그 구획의 줄 수 (좋아요순)
SEARCH_LATE_LINES = 5  # 그중 늦게 받은 며칠 전 글 몫 (따로 더한다 — 오래된 글은 좋아요가 많아 새 글을 밀어내므로)


TALKED_DAYS = 7    # 「여러 사람이 반응한 글」: 이 기간 안의 반응을 센다 (돌아가며 보는 계정의 반응은 며칠에 걸쳐 들어온다)
TALKED_MIN = 2     # 보는 계정 중 이만큼 반응해야


TALKED_LINES = 15


def _clip(text, n):
    s = " ".join((text or "").split())
    return s[:n] + ("…" if len(s) > n else "")


def _status(t):
    return t["link"] or f"https://x.com/{t['author']}/status/{t['id']}"


def quoted_original(db, t):
    """인용 글 t가 인용한 원문 (DB에 있고 남의 글일 때) 또는 None.
    인용 글의 34%는 원문을 인용하는 사람 말뿐이고 그중 41%는 80자 미만이다(2026-11). 원문 작성자가 보는 계정이 아니면
    원문이 재료에 없어서, 모델은 「neat」「1.0」만 보고 무슨 소식인지 알 수 없었다 (Grok Bot 1.0, Harness Leaderboard 등)."""
    if t["kind"] != "quote" or not t["ref_id"]:
        return None
    rows = db.q("SELECT * FROM tweets WHERE id = ?", t["ref_id"])
    return rows[0] if rows and (rows[0]["author"] or "").lower() != (t["author"] or "").lower() else None


def talked_about(db, handles, fresh_after):
    """여러 사람이 반응한 글 → [(원문, [반응한 handle])], 반응한 사람 수 순.
    보는 X 계정(handles) 중 TALKED_MIN명 이상이 TALKED_DAYS 안에 그 원문을 인용·답글했고, 그 반응 중 하나라도
    fresh_after 뒤에 받은 것 (지난 브리핑에 이미 올린 화제를 다시 올리지 않게). 반응은 그 계정 페이지나 X 리스트에서 받은 자기 글만 센다.
    좋아요 수는 이 신호가 못 된다: 보는 계정의 반응 큰 글 상위는 대부분 AI 밖 글이었다(2026-11, 35개 중 6개)."""
    watched = {h.lower() for h in handles}
    floor = (datetime.now(timezone.utc) - timedelta(days=TALKED_DAYS)).isoformat()
    who, fresh = {}, set()
    for r in db.q("SELECT ref_id, author, collected_at FROM tweets WHERE platform='x' AND kind IN ('quote', 'reply') "
                  "AND ref_id IS NOT NULL AND created_at >= ? AND (lower(via) = 'user:' || lower(author) OR via LIKE 'list:%') "
                  "AND lower(COALESCE(ref_author, '')) <> lower(author)", floor):
        if r["author"].lower() not in watched:
            continue
        who.setdefault(r["ref_id"], {})[r["author"].lower()] = r["author"]
        if not fresh_after or r["collected_at"] > fresh_after:
            fresh.add(r["ref_id"])
    out = []
    for ref, people in sorted(who.items(), key=lambda kv: -len(kv[1])):
        if len(people) < TALKED_MIN or ref not in fresh:
            continue
        rows = db.q("SELECT * FROM tweets WHERE id = ?", ref)
        if rows:
            out.append((rows[0], list(people.values())))
        if len(out) >= TALKED_LINES:
            break
    return out


ADDED_BUDGET = 250_000  # 발굴로 추가한 계정 글을 브리핑 자료에 넣는 글자 한도 (합)
# 자료 전체 글자 한도: 넘치면 발굴 계정 몫을 그만큼 줄인다. 직접 고른 계정·RSS는 자르지 않는다.
# 실패가 이어져 기간이 72시간까지 늘면 직접 고른 계정·RSS도 커진다 (2026-12-06 사흘치 53만 자는 3분 반에 성공)
TOTAL_BUDGET = 600_000


def _post_lines(db, t):
    """X 글 한 줄 + 인용 원문 줄 (「- 」로 시작하지 않아 funnel의 줄 수에 안 들어간다)."""
    out = [_tweet_line(t)]
    o = quoted_original(db, t)
    if o:
        out.append(f"  ↳ 원문 @{o['author']} ♥{o['likes']}: {_clip(o['text'], 500)} | {_status(o)}")
    return out


def fit_added(db, posts, budget=None):
    """발굴 계정 글 {handle: [(글, 줄들)]} → {handle: 넣을 글 id 집합}. 다 들어가면 전부.
    넘치면 차례로 — 계정마다 반응(좋아요) 1등 글, 그다음 2등 글 … — 같은 차례 안에서는 최근 8주 브리핑 카드에
    자주 쓰인 계정(장부)부터. 한 계정이 몫을 다 쓰지 않고, 실적 있는 계정이 먼저 자리를 얻는다."""
    budget = ADDED_BUDGET if budget is None else budget
    size = {h: sum(len(l) + 1 for _, ls in ps for l in ls) for h, ps in posts.items()}
    if sum(size.values()) <= budget:
        return {h: {t["id"] for t, _ in ps} for h, ps in posts.items()}
    led = discovery.ledger.ledger(db, discovery.common.settings(None)["proof_window_days"])
    order = sorted(posts, key=lambda h: (-len(led.get(h.lower(), {}).get("used", [])), h.lower()))
    ranked = {h: sorted(posts[h], key=lambda p: -(p[0]["likes"] or 0)) for h in order}
    kept, used, turn = {h: set() for h in order}, 0, 0
    while any(turn < len(ranked[h]) for h in order):
        for h in order:
            if turn < len(ranked[h]):
                t, lines = ranked[h][turn]
                n = sum(len(l) + 1 for l in lines)
                if used + n > budget:
                    log.info("브리핑 자료: 발굴 계정 글 %d자 중 %d자만 넣음", sum(size.values()), used)
                    return kept
                kept[h].add(t["id"])
                used += n
        turn += 1
    return kept


def build_data(cfg, db, since_iso, with_events=False, late_since=None):
    """브리핑·질문 답변에 넘길 자료. late_since(브리핑만): 돌아가며 보는 계정의 사이 글을 이 시각 뒤에 처음 받은 것까지 넣는다."""
    parts = []
    if with_events:  # 질문 답변용. 브리핑 글에는 일정을 넣지 않는다 (위젯이 실시간 표시)
        _, ev = events_block(db, cfg)
        parts.append("# 일정 (TimeTree)\n" + ev)

    accts = accounts.core_accounts(cfg, db)
    talked = talked_about(db, [a["handle"] for a in accts], late_since or since_iso)
    if talked:
        parts.append("# 여러 사람이 반응한 글 (내가 보는 계정 중 N명이 인용·답글 — 화제 신호)")
        parts += [f"- [{len(who)}명: {', '.join('@' + h for h in who)}] @{o['author']} ♥{o['likes']}: {_clip(o['text'], 500)}"
                  f" | {_status(o)}" for o, who in talked]

    parts.append("# X 핵심 계정" + (" (돌아가며 보는 계정은 며칠에 한 번 열어서, 이번에 처음 본 며칠 전 글도 있다"
                                    " — 앞의 날짜를 보고 쓴다)" if late_since else ""))
    posts = {}  # handle → [(글, 줄들)] — 시간순
    for a in accts:
        rows = db.q("SELECT * FROM tweets WHERE platform='x' AND author = ? COLLATE NOCASE AND created_at >= ? "
                    "ORDER BY created_at", a["handle"], since_iso)
        late = late_posts(db, a["handle"], since_iso, late_since) if late_since else []
        if rows or late:
            posts[a["handle"]] = [(t, _post_lines(db, t)) for t in late + rows]
    x_at = len(parts)  # X 계정 줄은 나머지 자료를 다 모은 뒤 여기에 넣는다 (발굴 계정 몫 = 전체 한도 − 나머지)

    late_note = " (늦게 받은 며칠 전 글도 있다 — 앞의 날짜를 보고 쓴다)"
    ko_where = f"via LIKE '{VIA_X_SEARCH}%' AND lang='ko'"
    ko = db.q(f"SELECT * FROM tweets WHERE {ko_where} AND created_at >= ? ORDER BY likes DESC LIMIT {SEARCH_LINES}", since_iso)
    ko_late = late_lines(db, ko_where, [], since_iso, late_since, SEARCH_LATE_LINES)
    if ko or ko_late:
        parts.append("# 한국어 X 반응 큰 글 (검색)" + (late_note if ko_late else ""))
        parts += [f"- @{t['author']}: " + _tweet_line(t)[2:] for t in ko_late + ko]

    th_users = accounts.threads_accounts(cfg, db)
    if th_users:
        parts.append("# Threads 계정" + (late_note if late_since else ""))
        for u in th_users:
            rows = db.q("SELECT * FROM tweets WHERE platform='threads' AND author = ? COLLATE NOCASE "
                        "AND created_at >= ? ORDER BY created_at", u, since_iso)
            late = threads_late(db, u, since_iso, late_since)
            if rows or late:
                parts.append(f"## Threads @{u}")
                parts += [_tweet_line(t) for t in late + rows[-15:]]

    # 검색·태그 경로만 (예전엔 「계정·후보 확인이 아닌 것」이라, 경로를 더하면 그 글이 여기 섞였다)
    th_where = f"platform='threads' AND lang='ko' AND (via LIKE '{VIA_TH_SEARCH}%' OR via LIKE '{VIA_TH_TAG}%')"
    th = db.q(f"SELECT * FROM tweets WHERE {th_where} AND created_at >= ? ORDER BY likes DESC LIMIT {SEARCH_LINES}", since_iso)
    th_late = late_lines(db, th_where, [], since_iso, late_since, SEARCH_LATE_LINES)
    if th or th_late:
        parts.append("# 한국어 Threads 반응 큰 글 (검색·태그)" + (late_note if th_late else ""))
        parts += [f"- @{t['author']}: " + _tweet_line(t)[2:] for t in th_late + th]

    items = rss_items(cfg, db, since_iso, late_since)
    if items:
        parts.append("# RSS (공식 변경내역·공식 발표·실사용·화제·커뮤니티 — 커뮤니티는 내 관심사 관련 글만)")
        tag_of = feed_tags(cfg)
        parts += [f"- [{i['grp']} / {i['source']}{tag_of.get(i['source'], '')}] {i['title']} — {i['summary']} | {i['url']}"
                  for i in items]

    cands = discovery.view.candidates(db, limit=5)
    if cands:
        parts.append("# 발굴 후보")
        parts += [f"- [{c.get('platform') or 'x'}] @{c['handle'].split('/')[-1]} ({c['name'] or ''}): {c['reason']}"
                  f" / {c['check_note'] or ''}" for c in cands]

    # 직접 고른 계정은 전부, 발굴로 추가한 계정은 합쳐 ADDED_BUDGET 자까지 (2026-12-03~06 브리핑 네 번 실패 —
    # 발굴 계정 445개 글이 자료의 97%, 실패 뒤엔 사흘치가 쌓여 240만 자). 자료 전체가 TOTAL_BUDGET을 넘으면 그 몫을 더 줄인다
    added = {a["handle"]: posts[a["handle"]] for a in accts if a["group"] == accounts.ADDED_GROUP and a["handle"] in posts}
    rest = sum(len(p) + 1 for p in parts) + sum(len(l) + 1 for h, ps in posts.items() if h not in added
                                                 for _, ls in ps for l in ls)
    budget = max(0, min(ADDED_BUDGET, TOTAL_BUDGET - rest))
    if budget < ADDED_BUDGET:
        log.warning("브리핑 자료: 발굴 계정 말고도 %d자 — 발굴 계정 몫을 %d자로 줄임", rest, budget)
    kept = fit_added(db, added, budget)
    x_lines = []
    for a in accts:
        got = posts.get(a["handle"])
        if not got:
            continue
        if a["handle"] in kept:
            ids = kept[a["handle"]]
            if not ids:
                continue
            note = f" (글 {len(got)}개 중 반응 큰 {len(ids)}개)" if len(ids) < len(got) else ""
            got = [p for p in got if p[0]["id"] in ids]
        else:
            note = ""
        x_lines.append(f"## @{a['handle']} ({a['name']}) — {a['group']} / {a['focus']}{note}")
        for _, lines in got:
            x_lines += lines
    parts[x_at:x_at] = x_lines
    return "\n".join(parts)


def feed_tags(cfg):
    """출처 이름 → " · AI 코딩·데이터" (관심사를 2개 이상 골랐을 때만). 모델이 카드 태그를 붙일 때의 단서."""
    chosen = {p["id"]: p["tag"] for p in catalog.chosen(cfg)}
    if len(chosen) < 2:
        return {}
    out = {}
    for f in catalog.active(cfg):
        tags = [chosen[i] for i in f["interests"] if i in chosen]
        if tags and len(tags) < len(chosen):  # 모든 관심사가 쓰는 출처는 단서가 안 되니 생략
            out[f["name"]] = " · " + "·".join(tags)
    return out


def rss_items(cfg, db, since_iso, new_after=None):
    """브리핑에 넘길 RSS 글. 지금 받는 출처(popme/catalog.py active)의 글만, 출처마다 거르기 규칙(topic: "ai", "data",
    "ai+data" …)이 있으면 그 주제 글만 — 수집은 전부 해 두고 여기서 고른다 (관심사가 바뀌어도 같은 자료를 다른 기준으로).
    묶음(group)마다 최신순 상한(catalog.caps). 예전엔 묶음 이름순 정렬 뒤 앞 120개라 가나다순으로 뒤인 묶음이 잘렸다.
    new_after(브리핑만, prev_briefing_at): 「이번에 처음 본 글」을 이 시각 뒤에 처음 받은 글로 센다. 없으면 since_iso 뒤."""
    feeds = {f.get("name"): f for f in catalog.active(cfg)}
    only_active = "news" in cfg  # 예전 config는 DB의 모든 출처 (옮기기 전)
    skip = {n: re.compile(f["skip"], re.I) for n, f in feeds.items() if f.get("skip")}  # 이미 저장된 시험판도
    caps = catalog.caps(cfg)
    # 넣을 글: 올라온 시각이 구간 안이거나, 이번에 처음 본 글이면서 이틀 안에 올라온 글.
    # 미러 피드(Anthropic·Claude)는 시각 없이 날짜만 줘서 0시로 찍히는데, 그러면 낮에 올라온 글이 구간 밖으로 밀린다.
    # 「처음 본」 기준은 지난 브리핑을 만든 시각이다. since(지난 브리핑 − 1시간)로 세면 브리핑 직전 수집에서 받은 글이
    # 다음 날 또 새 글이 됐다 (2026-11-10~16 RSS 재료의 26%, 카드 링크 브리핑당 4개가 전날과 같았다)
    since = datetime.fromisoformat(since_iso)
    first = datetime.fromisoformat(new_after) if new_after else since
    early = (since - timedelta(days=2)).isoformat()
    rows = db.q("SELECT * FROM items WHERE COALESCE(published, collected_at) >= ? "
                "ORDER BY COALESCE(published, collected_at) DESC", early)
    groups, capped = {}, {}
    for r in rows:
        seen = datetime.fromisoformat(r["collected_at"])
        new = seen > first if new_after else seen >= since
        # 앞날짜로 찍힌 글(예: 미리 써 둔 변경내역)은 처음 본 시각으로 — 날짜가 될 때까지 매일 다시 들어가지 않게
        posted = min(datetime.fromisoformat(r["published"]), seen) if r["published"] else seen
        if posted < since and not new:
            continue
        feed = feeds.get(r["source"])
        if feed is None and only_active:
            continue
        if not topics.matches(r, (feed or {}).get("topic")):
            continue
        if r["source"] in skip and skip[r["source"]].search(r["title"] or ""):
            continue
        if feed and feed.get("cap"):  # 뉴스 검색: 아래에서 같은 사건끼리 묶어 고른다
            capped.setdefault(r["source"], (feed, []))[1].append(r)
            continue
        groups.setdefault((feed or {}).get("group") or r["grp"], []).append(r)  # 묶음을 옮긴 출처는 지금 묶음으로
    # 뉴스 검색: 한 사람·기업이 묶음을 다 차지하지 않게 사건 cap개만, 기사 많은 사건부터. 예전엔 최신 기사 cap개라
    # 하루 17건 중 지자체 행사 기사에 카카오 AI TOP 100(기사 10건+)이 밀릴 수 있었다 (2026-11-23은 시각이 맞아 겨우 들어감)
    for feed, rs in capped.values():
        q = feed["id"].split(":", 2)[2] if (feed.get("id") or "").startswith("news:") else ""
        for rank, story in enumerate(stories.stories(rs, q)[:feed["cap"]]):
            top = {**story[0], "_rank": rank, "_n": len(story)}
            if len(story) > 1:  # 묶인 기사의 다른 제목도 보인다 — 잘못 묶여도 그 소식이 숨지 않게 (2차 검토 #69)
                top["title"] = f"{top['title']} (같은 소식 기사 {len(story)}건{stories.other_titles(story)})"
            groups.setdefault(feed.get("group") or top["grp"], []).append(top)
    for g in groups.values():
        # 묶음 상한에 잘릴 때: 검색마다 가장 큰 사건부터 돌아가며 (다른 출처 글은 0순위 그대로 최신순)
        g.sort(key=lambda r: (r.get("_rank", 0), -r.get("_n", 1)))
        for r in g:
            r.pop("_rank", None)
            r.pop("_n", None)
    order = list(caps) + sorted(g for g in groups if g not in caps)
    return [r for g in order for r in groups.get(g, [])[:caps.get(g, catalog.EXTRA_CAP)]]


def window_start(db):
    """브리핑에 넣을 글의 시작 시각 (UTC). 지난 브리핑 1시간 전부터, 18~72시간 범위로. 처음이면 36시간 전.
    수집도 이 시각보다 오래된 글까지 내려가면 스크롤을 멈춘다."""
    last = db.latest_briefing()
    now = datetime.now(timezone.utc)
    if not last:
        return now - timedelta(hours=36)
    return max(min(datetime.fromisoformat(last["created_at"]) - timedelta(hours=1), now - timedelta(hours=18)),
               now - timedelta(hours=72))


def briefing_start(db):
    """브리핑 재료의 시작 시각 (UTC). window_start와 같은 규칙이되 기준이 오늘 전 마지막 브리핑이다 —
    같은 날 다시 만들 때 오늘 앞 판을 기준으로 잡으면 어제 브리핑 뒤 ~ 지금 − 18시간 글이 빠졌다 (앞 판은 덮어써 남지 않는다)."""
    prev = prev_briefing_at(db)
    now = datetime.now(timezone.utc)
    if not prev:
        return now - timedelta(hours=36)
    return max(min(datetime.fromisoformat(prev) - timedelta(hours=1), now - timedelta(hours=18)), now - timedelta(hours=72))
