"""일정 출처 하나를 골라 동기화한다: TimeTree(전용 Chrome) · ICS 주소 · CalDAV(iCloud) · 안 씀.
출처를 바꾸면 예전 출처의 일정은 지운다. 새 일정의 장소로 그날 날씨도 미리 찾아 둔다."""
import logging

from popme import event_weather
from popme.collectors import NeedLogin, caldav, ics, timetree

log = logging.getLogger(__name__)


def source(cfg):
    """일정을 어디서 읽나: "timetree"(기본) | "ics"(구글 등 ICS 주소) | "caldav"(iCloud 계정 + 앱 암호) | "none"."""
    return cfg.get("calendar", {}).get("source", "timetree")


def sync(ctx, cfg, db, progress, warnings, fail):
    """ctx: 전용 Chrome (TimeTree만 쓴다). 실패는 warnings에 한 줄 — 로그인 문제는 그 문구 그대로, 나머지는 fail(무엇, 오류)."""
    kind = source(cfg)
    try:
        cal = cfg.get("calendar", {})
        holidays = cal.get("holidays", True)
        if kind == "ics":
            events, synced = ics.collect(cfg, progress, warnings)
            db.upsert_events(events, synced)
            keep = {ics.calendar_id(c).split(":", 1)[0] for c in cal.get("ics", []) if (c.get("url") or "").strip()}
            # 예전 순서 id(ics0…) 일정은 설정된 캘린더가 모두 새 id로 받아졌을 때만 지운다
            # (하나라도 받기에 실패하면 그 캘린더의 예전 일정이 남아 있어야 위젯이 비지 않는다)
            done = {s.split(":", 1)[0] for s in synced}
            db.retire_calendars("ics", keep, holidays, keep_legacy=not keep <= done)
        elif kind == "caldav":
            db.upsert_events(*caldav.collect(cfg, progress, warnings))
            keep = {caldav.calendar_id(c).split(":", 1)[0]
                    for c in cfg.get("caldav", {}).get("calendars", []) if (c.get("url") or "").strip()}
            db.retire_calendars("caldav", keep, holidays)
        elif kind == "timetree":
            db.upsert_events(*timetree.collect(ctx, cfg, progress))
            db.retire_calendars("timetree")
        else:  # 안 씀: 예전 출처의 일정이 위젯에 남지 않게
            db.retire_calendars("none")
        if kind != "none":
            try:
                event_weather.refresh(cfg, db)  # 새 일정의 장소 → 그날 날씨
            except Exception:
                log.exception("일정 장소 확인 실패")
    except NeedLogin as e:
        warnings.append(str(e))
    except Exception as e:
        log.exception("일정 수집 실패")
        warnings.append(fail("일정", e))
