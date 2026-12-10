"""캐릭터 잡담 고르기: 날씨·미세먼지·공휴일·요일·월초·일정 장소 날씨·오늘 멘트·일정·헤드라인·발굴 후보를 보고
(대사 종류, 가중치, 값) 후보를 만든다. 하루 한 번 하는 대사는 했으면 빠진다."""
import random
from datetime import date, datetime
from types import SimpleNamespace

import pytest

from popme import app, briefing, discovery, event_weather, material, weather
from popme.app import Api

FRI_1ST = datetime(2026, 5, 1, 18, 30)  # 금요일·월초·저녁 (내일 일정도 말한다)


class FakeChar:
    advice = {"rain": "우산 챙겨"}

    def drowsy(self):
        return True

    def line(self, cat, **kw):
        return f"{cat}:{sorted(kw.items())}"

    def today_line(self, lines):
        return "오늘:" + lines[0]


@pytest.fixture
def world(monkeypatch):
    class FakeDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return FRI_1ST
    monkeypatch.setattr(app, "datetime", FakeDT)
    monkeypatch.setattr(briefing, "today_character_lines", lambda db: ["좋은 아침"])
    events = [{"day": "오늘 (금)", "holiday": False, "title": "회의"}, {"day": "오늘 (금)", "holiday": False, "title": "치과"},
              {"day": "내일 (토)", "holiday": False, "title": "등산"}, {"day": "내일 (토)", "holiday": True, "title": "어린이날"}]
    monkeypatch.setattr(material, "events_block", lambda db, cfg: (events, ""))
    w = {"code": 61, "rain": 70, "max": 15, "min": 8, "place": "서울", "air": "나쁨", "pm10": 90, "pm25": 40}
    monkeypatch.setattr(weather, "today", lambda cfg: w)
    ev = [{"id": "e1", "day": date(2026, 5, 2), "title": "등산", "weather": {"cat": "weather_rain", "place": "북한산",
                                                                           "min": 10, "max": 18, "rain": 70}}]
    monkeypatch.setattr(event_weather, "upcoming_with_weather", lambda db, n: (date(2026, 5, 1), ev))
    monkeypatch.setattr(discovery.view, "candidates", lambda db, limit=1: [{"handle": "x"}])
    picked = []
    monkeypatch.setattr(random, "choices", lambda options, weights: picked.append((options, weights)) or [options[0]])
    monkeypatch.setattr(random, "choice", lambda xs: xs[0])
    said = []
    me = SimpleNamespace(_jobs=SimpleNamespace(db=None, cfg={}), _char=FakeChar(), _said_today={},
                         _headlines=lambda: [{"html": "<b>새 모델</b> 나옴"}], _show_chat=said.append)
    return me, picked, said


def test_chatter_options_cover_everything(world):
    me, picked, said = world
    Api._chatter(me)
    options, weights = picked[0]
    assert [(c, wt) for c, wt, _ in options] == [
        ("cheer", 1), ("friday", 3), ("weather_rain", 3), ("air_bad", 4), ("holiday_tomorrow", 4), ("sleepy", 2),
        ("month_start", 4), ("event_weather", 5), ("today", 3), ("schedule_today", 2), ("schedule_tomorrow", 1),
        ("briefing_tease", 2), ("discovery", 1)]
    assert weights == [wt for _, wt, _ in options]
    kw = dict((c, k) for c, _, k in options)
    assert kw["event_weather"]["day"] == "내일" and kw["event_weather"]["advice"] == "우산 챙겨"
    assert kw["schedule_today"] == {"title": "회의", "n": 2} and kw["holiday_tomorrow"] == {"name": "어린이날"}
    assert kw["briefing_tease"]["headline"] == "새 모델 나옴" and kw["month_start"] == {"month": 5}
    assert said == ["cheer:[]"] and me._said_today == {"cheer": date(2026, 5, 1)}


def test_once_a_day_lines_drop_after_saying(world):
    me, picked, _ = world
    d = date(2026, 5, 1)
    me._said_today = {"friday": d, "weather": d, "air_bad": d, "holiday_tomorrow": d, "month_start": d, ("e1", d.replace(day=2)): d}
    Api._chatter(me)
    assert [c for c, _, _ in picked[0][0]] == ["cheer", "sleepy", "today", "schedule_today", "schedule_tomorrow",
                                              "briefing_tease", "discovery"]


def test_event_weather_key_is_remembered(world, monkeypatch):
    me, picked, said = world
    monkeypatch.setattr(random, "choices", lambda options, weights: [next(o for o in options if o[0] == "event_weather")])
    Api._chatter(me)
    assert me._said_today == {("e1", date(2026, 5, 2)): date(2026, 5, 1)} and said[0].startswith("event_weather:")
