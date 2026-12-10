"""캐릭터 잡담 고르기: 지금 상황(요일·날씨·미세먼지·공휴일·월초·일정 장소 날씨·오늘 멘트·일정·헤드라인·발굴 후보)을 보고
말할 수 있는 대사 종류를 (종류, 가중치, 값) 목록으로 만든다. 하루 한 번 하는 대사는 said_today에 있으면 뺀다.
뽑아서 말하고 기억하는 일은 popme/app.py (Api._chatter)."""
import random

from popme import agenda, briefing, character, discovery, event_weather, material, weather


def options(db, cfg, char, said_today, now, headlines):
    """→ (후보 목록, 오늘 브리핑의 캐릭터 멘트). now: 지금 시각(datetime), headlines: 브리핑 머리 소식 [{html}]."""
    today_lines = briefing.today_character_lines(db)
    items, _ = material.events_block(db, cfg)
    today = [e for e in items if e["day"].startswith("오늘") and not e["holiday"]]
    tomorrow = [e for e in items if e["day"].startswith("내일") and not e["holiday"]]
    options = [("cheer", 1, {})]
    # 하루 한 번씩만 하는 특별 대사: 요일, 날씨, 공휴일, 월초 (가중치 높게 → 그날 앞쪽에 나옴)
    d = now
    fresh = lambda cat: said_today.get(cat) != d.date()
    wd = {0: "monday", 4: "friday", 5: "weekend", 6: "weekend"}.get(d.weekday())
    if wd and fresh(wd):
        options.append((wd, 3, {}))
    w = weather.today(cfg)
    wcat = weather.category(w)
    if wcat and fresh("weather"):
        options.append((wcat, 3, w))
    if weather.air_bad(w) and fresh("air_bad"):  # 미세먼지는 날씨와 따로 하루 한 번
        options.append(("air_bad", 4, {"grade": w["air"], "place": w["place"], "pm10": w["pm10"], "pm25": w["pm25"]}))
    for e in items:
        if e["holiday"] and e["day"][:2] in ("오늘", "내일"):
            cat = "holiday_today" if e["day"].startswith("오늘") else "holiday_tomorrow"
            if fresh(cat):
                options.append((cat, 4, {"name": e["title"]}))
    if char.drowsy():  # 졸린 시간대엔 하품 대사도 가끔
        options.append(("sleepy", 2, {}))
    if d.day == 1 and fresh("month_start"):
        options.append(("month_start", 4, {"month": d.month}))
    # 장소가 있는 앞으로 3일 일정 → 그날 그곳 날씨 (일정마다 하루 한 번, 비·눈이면 더 자주 뽑힘)
    try:
        today_d, ups = event_weather.upcoming_with_weather(db, 3)
    except Exception:
        ups = []
    for e in ups:
        w, key = e.get("weather"), (e["id"], e["day"])
        if not w or said_today.get(key) == d.date():
            continue
        icon, desc = weather.DESC[w["cat"]]
        advice = char.advice.get(w["cat"].removeprefix("weather_"), "")
        label = {0: "오늘", 1: "내일", 2: "모레"}.get((e["day"] - today_d).days) or agenda.day_label(e["day"], today_d)
        kw = {"day": label, "title": e["title"], "place": w["place"], "place_eun": character.eun(w["place"]),
              "desc": desc, "min": w["min"], "max": w["max"], "rain": w["rain"], "advice": advice, "_key": key}
        options.append(("event_weather", 5 if w["cat"] in ("weather_rain", "weather_snow") else 3, kw))
        break
    if today_lines:
        options.append(("today", 3, {}))
    if today:
        e = random.choice(today)
        options.append(("schedule_today", 2, {"title": e["title"], "n": len(today)}))
    if tomorrow and now.hour >= 17:
        options.append(("schedule_tomorrow", 1, {"title": tomorrow[0]["title"]}))
    if headlines:
        options.append(("briefing_tease", 2, {"headline": character.plain(random.choice(headlines)["html"])}))
    if discovery.view.candidates(db, limit=1):
        options.append(("discovery", 1, {}))
    return options, today_lines
