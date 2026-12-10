"""설정 창의 값: 지금 config.toml·캐릭터 파일에서 읽기, 고른 값 검사, config.toml에 쓰기 (주석·다른 설정은 그대로)."""
import base64
import logging
import re
import sys
import tomllib

from popme import config, tomledit, vault
from popme.collectors import caldav
from popme.setup_data import AIS, CALENDAR_APPS, HELP, LOGIN_SITES, MAIL_DOMAINS, SOURCES
from popme.tomledit import set_value

log = logging.getLogger(__name__)


def characters():
    """기본 캐릭터와 내가 만든 캐릭터 파일들 [{file, name, intro, image}] ([persona]가 있는 *.toml). 이름이 같으면 내 것."""
    out = []
    files = {p.name: p for folder in (config.DEFAULTS_DIR, config.DATA_DIR) for p in folder.glob("*.toml")}
    for _, p in sorted(files.items()):
        try:
            persona = tomllib.loads(p.read_text(encoding="utf-8")).get("persona")
        except (tomllib.TOMLDecodeError, OSError):
            continue
        if persona is not None:
            image = config.image_dir(persona.get("images", "")) / "pet.png"
            out.append({"file": p.name, "name": persona.get("name") or p.stem, "intro": persona.get("intro", ""),
                        "image": image_uri(image) if image.exists() else ""})
    return out


def image_uri(path):
    """설정 창이 앱 폴더 밖의 이미지도 보이게 data URI로."""
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def saved_password(section, cfg):
    """저장해 둔 비밀번호: 자격 증명 관리자, 못 옮겼으면 config.toml의 평문."""
    return cfg.get(section, {}).get("password") or vault.get(section)


def charmaker_tones():
    from popme import charmaker
    return charmaker.TONES


def mail_supported():
    """메일 알림 기능(popme/mail.py)이 들어 있는 버전에서만 메일 단계를 보인다."""
    return (config.ROOT / "popme" / "mail.py").exists()


def current():
    cfg = tomllib.loads(tomledit.base_text())
    cal, w, llm_, mail = cfg.get("calendar", {}), cfg.get("weather", {}), cfg.get("llm", {}), cfg.get("mail", {})
    dav = cfg.get("caldav", {})
    chars = characters()
    char = cfg.get("character", {}).get("file", "character.toml")
    if char not in {c["file"] for c in chars}:
        char = "character.example.toml"
    return {
        "exists": config.CONFIG_PATH.exists(),
        "provider": llm_.get("provider", "claude"),
        "plan": cfg.get("user", {}).get("plan", ""),
        "tools": cfg.get("user", {}).get("tools", ""),
        "briefing_after": cfg.get("schedule", {}).get("briefing_after", "09:00"),
        "source": cal.get("source", "timetree"),
        "ics": [{"name": c.get("name", ""), "url": c.get("url", "")} for c in cal.get("ics", [])],
        "holidays": cal.get("holidays", True),
        "caldav": {"user": dav.get("user", ""), "has_password": bool(saved_password("caldav", cfg)),
                   "calendars": [{"name": c.get("name", ""), "url": c.get("url", "")} for c in dav.get("calendars", [])]},
        "use_windows_location": w.get("use_windows_location", True),
        "place": w.get("name", ""),
        "mail": {"supported": mail_supported(), "enabled": mail.get("enabled", False),
                 "host": mail.get("host", "imap.gmail.com"), "user": mail.get("user", ""),
                 "has_password": bool(saved_password("mail", cfg)), "quiet_hours": mail.get("quiet_hours", "")},
        "mail_domains": MAIL_DOMAINS,
        "character": char,
        "characters": chars,
        "tones": {k: v[0] for k, v in charmaker_tones().items()},
        "ais": AIS,
        "calendar_apps": CALENDAR_APPS,
        "help": HELP,
        "login_sites": {k: {"name": v["name"], "why": v["why"], "optional": v.get("optional", False)}
                        for k, v in LOGIN_SITES.items()},
        "python": sys.version.split()[0],
        # 「생각 중」 화면의 캐릭터 그림 (개인 이미지가 있을 때만 — 없으면 화면이 기본 방울 모양을 그린다)
        "pet_image": next((image_uri(p) for n in ("pet_busy.png", "pet.png") if (p := config.ASSETS_DIR / n).exists()), ""),
        **interest_choices(cfg),
    }


def interest_choices(cfg):
    """관심사 단계 ①의 카드: 미리 만든 것 + 내가 만든 것, 지금 고른 것."""
    from popme import catalog
    feeds = catalog.feeds()
    out = []
    for p in catalog.profiles():
        on = [e["id"] for e in p.get("feeds", []) if e.get("default", True) is not False and e["id"] in feeds]
        n_ent = len(p.get("people", [])) + len(p.get("companies", []))
        out.append({"id": p["id"], "name": p["name"], "tag": p["tag"], "summary": p.get("summary", ""),
                    "custom": bool(p.get("custom")), "count": len(on) or n_ent,
                    "examples": [feeds[i]["name"] for i in on[:3]] or [e["name"] for e in p.get("people", [])[:3]]})
    return {"interests": out, "interests_on": [p["id"] for p in catalog.chosen(cfg)], "taxonomy": catalog.taxonomy()}


def check_url(url):
    if not re.match(r"^(https?|webcal)://\S+$", url.strip()):
        raise ValueError(f"주소 모양이 이상해요: {url[:60]} (https:// 또는 webcal://로 시작해야 해요)")
    return url.strip()


def validate(ch):
    """화면에서 받은 값 → 쓸 값. 잘못되면 ValueError(사용자에게 보일 문장)."""
    if ch.get("provider") not in AIS:
        raise ValueError("브리핑 쓸 AI를 골라 주세요.")
    t = (ch.get("briefing_after") or "").strip()
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
        raise ValueError("브리핑 시각은 09:00처럼 넣어 주세요.")
    if ch.get("source") not in SOURCES:
        raise ValueError("캘린더를 골라 주세요.")
    rows = []
    for r in ch.get("ics") or []:
        url = (r.get("url") or "").strip()
        if url:
            rows.append({"name": (r.get("name") or "").strip() or f"캘린더 {len(rows) + 1}", "url": check_url(url)})
    if ch["source"] == "ics" and not rows:
        raise ValueError("캘린더 주소를 하나 이상 넣어 주세요. 나중에 넣으려면 「안 씀」으로 두고 설정을 다시 열면 돼요.")
    dav = None
    if ch["source"] == "caldav":
        d = ch.get("caldav") or {}
        dav = {"user": (d.get("user") or "").strip(), "password": (d.get("password") or "").strip(),
               "calendars": [{"name": (c.get("name") or "").strip() or "캘린더", "url": c["url"].strip()}
                             for c in d.get("calendars") or [] if re.match(r"^https?://\S+$", (c.get("url") or "").strip())]}
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", dav["user"]):
            raise ValueError("Apple 계정 이메일을 확인해 주세요.")
        if not dav["password"] and not current()["caldav"]["has_password"]:
            raise ValueError("앱 암호를 넣어 주세요.")
        if not dav["calendars"]:
            raise ValueError("「연결 확인」을 눌러 읽을 캘린더를 하나 이상 골라 주세요.")
    mail = ch.get("mail")
    if mail and mail_supported():
        mail = {**mail, "enabled": bool(mail.get("enabled")), "user": (mail.get("user") or "").strip(),
                "password": (mail.get("password") or "").replace(" ", ""),  # 앱 비밀번호는 띄어 써서 보여줌
                "quiet_hours": (mail.get("quiet_hours") or "").strip()}
        mail["host"] = (mail.get("host") or "").strip().lower()
        if mail["enabled"] and not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", mail["host"]):
            raise ValueError("메일 서버 주소를 확인해 주세요 (예: imap.gmail.com).")
        if mail["enabled"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", mail["user"]):
            raise ValueError("메일 주소를 확인해 주세요.")
        saved = current()["mail"]
        if mail["enabled"] and not mail["password"]:
            if not saved["has_password"]:
                raise ValueError("메일 앱 비밀번호를 넣어 주세요.")
            if saved["user"].lower() != mail["user"].lower() or saved["host"] != mail["host"]:
                raise ValueError("메일 주소가 바뀌었어요. 새 계정의 비밀번호를 넣어 주세요.")
        hm = r"([01]\d|2[0-3]):[0-5]\d"
        if mail["quiet_hours"] and not re.fullmatch(f"{hm}-{hm}", mail["quiet_hours"]):
            raise ValueError("방해 금지 시간은 23:00-07:00처럼 넣어 주세요.")
    else:
        mail = None
    char = ch.get("character")
    if char == "character.example.toml" and not (config.DATA_DIR / "character.toml").exists():
        # 기본 캐릭터는 이름을 박지 않는다: character.toml을 나중에 만들면 그대로 쓰이고, 없으면 예시로 넘어간다
        char = "character.toml"
    if ch.get("new_character"):
        from popme import charmaker
        ch = {**ch, "new_character": charmaker.clean(ch["new_character"])}
    return {**ch, "briefing_after": t, "ics": rows, "caldav": dav, "mail": mail, "character": char,
            "plan": (ch.get("plan") or "").strip(), "tools": (ch.get("tools") or "").strip(),
            **validate_interests(ch.get("interests"))}


def validate_interests(it):
    """관심사 단계 값 → {interests: …}. 단계를 안 거쳤으면(예전 화면) 건드리지 않는다."""
    if not it:
        return {}
    from popme import catalog
    known = {p["id"] for p in catalog.profiles()}
    chosen = [i for i in it.get("chosen") or [] if i in known]
    if not chosen and not it.get("customs"):
        raise ValueError("관심사를 하나 이상 골라 주세요.")
    clean = lambda xs, n: [str(x)[:n] for x in xs or [] if str(x).strip()][:20]
    picks = {}
    for pid, pk in (it.get("picks") or {}).items():
        if pid not in known:
            continue
        out = {}
        if pk.get("scope") in ("kr", "world"):
            out["scope"] = pk["scope"]
        for k in ("subs", "uses", "people", "companies", "topics"):
            if k in pk:
                out[k] = clean(pk[k], 40)
        if "extra" in pk:
            out["extra"] = [{k: str(e[k])[:40] for k in ("kind", "name", "why", "x", "region", "news", "news_en") if e.get(k)}
                            for e in pk["extra"][:10] if e.get("name")]
        if isinstance(pk.get("taste"), dict):  # ④ 취향 문답 결과 → taste(한두 문장)·likes·less
            t = taste_of(pk["taste"])
            out.update(taste=t["summary"], likes=t["likes"], less=t["less"])
        picks[pid] = out
    customs = []
    for c in (it.get("customs") or [])[:5]:
        f = c.get("final") or {}
        if not str(c.get("field") or "").strip() or not f:
            continue
        ans = c.get("answers") if isinstance(c.get("answers"), dict) else {}
        customs.append({"domain": c.get("domain") if isinstance(c.get("domain"), dict) else None,
                        "taste": taste_of(c["taste"]) if isinstance(c.get("taste"), dict) else None,
                        "field": str(c["field"]).strip()[:40], "scope": "kr" if c.get("scope") == "kr" else "world",
                        "lens": c.get("lens") if c.get("lens") in ("overview", "target", "both") else "target",
                        "type": str(c.get("type") or "기타")[:10],
                        "answers": {str(k)[:6]: clean(v, 20)[:10] for k, v in list(ans.items())[:3]},
                        "verified": [e for e in c.get("verified") or [] if isinstance(e, dict) and e.get("name")][:20],
                        "topics": clean(c.get("topics"), 10),
                        "final": {"name": str(f.get("name") or c["field"])[:12], "tag": str(f.get("tag") or c["field"])[:6],
                                  "summary": str(f.get("summary") or "")[:30], "about": str(f.get("about") or "")[:120],
                                  "discovery": str(f.get("discovery") or "")[:80]}})
    return {"interests": {"chosen": chosen, "picks": picks, "customs": customs}}


def taste_of(t):
    """④ 취향 문답 결과 정리: {summary(80자), likes·less(소식 종류 6개까지)}."""
    names = lambda xs: [str(x)[:16] for x in (xs if isinstance(xs, list) else []) if str(x).strip()][:6]
    return {"summary": str(t.get("summary") or "")[:80], "likes": names(t.get("likes")), "less": names(t.get("less"))}


def apply_interests(text, ids, picks):
    """고른 관심사 + 미리 만든 관심사에서 고친 것(고친 칸만)을 config 텍스트에."""
    text = set_value(text, "news", "interests", ids, before=("llm",))
    for pid, pk in (picks or {}).items():
        for k in ("subs", "uses", "scope", "people", "companies", "topics", "extra", "taste", "likes", "less"):
            if k in pk:
                text = set_value(text, f"news.picks.{pid}", k, pk[k], before=("llm",))
    return text


def save_interest_choices(it):
    """관심사 단계 값(validate_interests 거친 것) 저장: 새 관심사 파일 → 고른 관심사·고친 칸. 반환: 고른 관심사 id."""
    from popme import fieldcard, interests
    # 분야 카드가 화면에 없으면(사람 추천이 기다리다 넘어감) 뒤에서 끝난 것을 그때 받는다
    made = []
    for c in it["customs"]:
        if not (c.get("field") and c.get("final")):
            continue
        pid = interests.save_custom(c["field"], c.get("scope", "world"), c.get("verified", []), c.get("topics", []),
                                    c["final"], c.get("lens"), c.get("type"), c.get("answers"),
                                    c.get("domain") or fieldcard.verified(c["field"], wait=0), c.get("taste"))
        fieldcard.attach(c["field"], pid)  # 발굴 기준(대표 계정 팔로워)은 재는 대로 카드에
        made.append(pid)
    return list(dict.fromkeys(it["chosen"] + made))


def apply(text, ch):
    """고른 값(validate 거친 것)을 config 텍스트에 반영. 결과는 TOML로 다시 읽어 검사한다."""
    if ch.get("interest_ids") is not None:  # 관심사 단계
        text = apply_interests(text, ch["interest_ids"], ch.get("picks"))
    if ch.get("character"):
        text = set_value(text, "character", "file", ch["character"], before=("user",))
    text = set_value(text, "user", "plan", ch["plan"], before=("schedule",))
    text = set_value(text, "user", "tools", ch["tools"], before=("schedule",))
    text = set_value(text, "schedule", "briefing_after", ch["briefing_after"], before=("chrome",))
    text = set_value(text, "llm", "provider", ch["provider"])
    text = set_value(text, "calendar", "source", ch["source"], before=("timetree", "weather"))
    if ch["source"] == "ics":
        text = set_value(text, "calendar", "ics", ch["ics"])
    if ch["source"] in ("ics", "caldav"):
        text = set_value(text, "calendar", "holidays", bool(ch.get("holidays", True)))
    if ch["source"] == "caldav":
        d = ch["caldav"]
        text = set_value(text, "caldav", "server", caldav.ICLOUD, before=("timetree", "weather"))
        text = set_value(text, "caldav", "user", d["user"])
        if d["password"]:  # 비워 두면 저장된 앱 암호를 그대로 둔다
            text = set_value(text, "caldav", "password", d["password"])
        text = set_value(text, "caldav", "calendars", d["calendars"])
    if "use_windows_location" in ch:
        text = set_value(text, "weather", "use_windows_location", bool(ch["use_windows_location"]))
    if ch.get("mail"):
        m = ch["mail"]
        if m["enabled"] or "[mail]" in text:  # 안 켤 거면 [mail] 표를 새로 만들지 않는다
            for k in ("enabled", "host", "user", "password", "quiet_hours"):
                if k != "password" or m[k]:  # 비밀번호 칸을 비워 두면 저장된 비밀번호를 그대로 둔다
                    text = set_value(text, "mail", k, m[k])
    if ch.get("weather"):  # 고정 지역을 바꿨을 때만 {name, lat, lon}
        for k in ("name", "lat", "lon"):
            text = set_value(text, "weather", k, ch["weather"][k])
    tomllib.loads(text)
    return text


def write(text):
    """설정 저장: 검사 → 통째로 바꿔 쓰기 → 비밀번호 숨기기 (tomledit.save_config)."""
    tomledit.save_config(text)


def request_first_briefing():
    """저장 뒤 POPME가 켜지면 바로 수집·브리핑을 시작하라는 표시 (app.py가 보고 지운다)."""
    config.FIRST_BRIEFING.write_text("1", encoding="utf-8")
