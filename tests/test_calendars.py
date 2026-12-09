"""일정 출처 하나 고르고 동기화 (popme/calendars.py): 출처를 바꾸면 예전 일정을 지우고, 실패는 경고 한 줄로."""
import pytest

from popme import calendars
from popme.collectors import NeedLogin


class FakeDB:
    def __init__(self):
        self.calls = []

    def upsert_events(self, events, synced=()):
        self.calls.append(("upsert_events", (events, synced)))

    def retire_calendars(self, *a, **k):
        self.calls.append(("retire_calendars", a))


def boom(e):
    def f(*a, **k):
        raise e
    return f


def test_default_source_is_timetree():
    assert calendars.source({}) == "timetree"


def test_none_retires_old_events_and_skips_weather(monkeypatch):
    monkeypatch.setattr(calendars.event_weather, "refresh", lambda *a: pytest.fail("안 씀이면 날씨 갱신 안 함"))
    db, warnings = FakeDB(), []
    calendars.sync(None, {"calendar": {"source": "none"}}, db, print, warnings, lambda what, e: "x")
    assert db.calls == [("retire_calendars", ("none",))] and warnings == []


def test_timetree_syncs_then_refreshes_weather(monkeypatch):
    refreshed = []
    monkeypatch.setattr(calendars.timetree, "collect", lambda ctx, cfg, progress: ([{"id": 1}], ["tt:1"]))
    monkeypatch.setattr(calendars.event_weather, "refresh", lambda cfg, db: refreshed.append(1))
    db = FakeDB()
    calendars.sync("ctx", {}, db, print, [], lambda what, e: "x")
    assert db.calls == [("upsert_events", ([{"id": 1}], ["tt:1"])), ("retire_calendars", ("timetree",))]
    assert refreshed == [1]


def test_failure_becomes_warning_not_exception(monkeypatch):
    monkeypatch.setattr(calendars.timetree, "collect", boom(RuntimeError("boom")))
    warnings = []
    calendars.sync(None, {}, FakeDB(), print, warnings, lambda what, e: f"{what} 수집 실패")
    assert warnings == ["일정 수집 실패"]


def test_need_login_is_shown_as_is(monkeypatch):
    monkeypatch.setattr(calendars.timetree, "collect", boom(NeedLogin("TimeTree 로그인이 필요해요")))
    warnings = []
    calendars.sync(None, {}, FakeDB(), print, warnings, lambda what, e: pytest.fail("로그인은 문구 그대로"))
    assert warnings == ["TimeTree 로그인이 필요해요"]
