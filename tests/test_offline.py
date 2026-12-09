"""인터넷이 없을 때 (popme/jobs.py): 모으지 않고 기다렸다가, 연결되면 그때. 끊기면 묵은 자료로 브리핑을 만들지 않는다.
2026-10-20 아침: 09:00에 끊겨 있었는데 그대로 모아서 경고 179개 + 「X 응답 구조가 바뀐 것 같아요」(오진) + 묵은 브리핑."""
import threading
from datetime import datetime

import pytest

from popme import failures, jobs


class FakeDB:
    def __init__(self):
        self.saved = []

    def briefing_for(self, date):
        return None

    def upsert_items(self, items):
        pass

    def save_briefing(self, *a):
        self.saved.append(a)


def make(monkeypatch, net):
    j = jobs.Jobs.__new__(jobs.Jobs)
    j.cfg, j.db, j.lock = {"schedule": {"briefing_after": "09:00"}}, FakeDB(), threading.Lock()
    j.state = {"running": False, "status": "대기 중", "warnings": [], "last_run": None}
    j._tried, j.offline_retry, j._retries, j._closed = None, False, 0, []
    j._notes, j._pending_notes = [], []
    j.notes = []
    j.notify = lambda kind, msg: j.notes.append((kind, msg))
    monkeypatch.setattr(failures, "online", lambda timeout=4: net["up"])
    return j


def test_no_collect_and_no_stale_briefing_when_offline(monkeypatch):
    net = {"up": False}
    j = make(monkeypatch, net)
    monkeypatch.setattr(j, "_browser_collect", lambda w: pytest.fail("끊겨 있으면 모으지 않는다"))
    monkeypatch.setattr(jobs.briefing, "make_briefing", lambda *a: pytest.fail("묵은 자료로 브리핑을 만들지 않는다"))
    j.lock.acquire()
    j._run(make_brief=True)
    assert j.state["warnings"] == ["인터넷이 연결돼 있지 않아서 모으지 않았어요. 연결되면 다시 모을게요"]
    assert j.offline_retry and j.notes[0][0] == "offline" and j.state["status"] == "인터넷 연결을 기다리는 중"
    assert not j.lock.locked()


def test_dropped_midway_is_one_warning(monkeypatch):
    net = {"up": True}
    j = make(monkeypatch, net)

    def browser(w):
        net["up"] = False  # X·Threads를 모으는 동안 끊김
    monkeypatch.setattr(j, "_browser_collect", browser)
    monkeypatch.setattr(jobs.catalog, "active", lambda cfg: [{"name": f"f{i}"} for i in range(20)])
    monkeypatch.setattr(jobs.sources, "collect", lambda feeds, progress: ([], [f"f{i}: getaddrinfo failed" for i in range(20)]))
    monkeypatch.setattr(jobs.briefing, "make_briefing", lambda *a: pytest.fail("거의 못 모았으면 브리핑을 만들지 않는다"))
    j.lock.acquire()
    j._run(make_brief=True)
    assert j.state["warnings"] == ["인터넷이 끊겨서 이번엔 거의 못 모았어요. 연결되면 다시 모을게요"]  # 경고 179개 대신 한 줄
    assert j.offline_retry


def test_fail_says_offline_not_x_changed(monkeypatch):
    j = make(monkeypatch, {"up": False})
    msg = j._fail("X", RuntimeError("X에서 연속으로 글을 못 찾았어요. X 응답 구조가 바뀐 것 같아요"))
    assert msg == "인터넷이 끊겨서 X는 이번에 못 모았어요"


def test_fail_says_page_interrupted_not_unknown(monkeypatch):
    j = make(monkeypatch, {"up": True})
    msg = j._fail("Threads", RuntimeError("Page.goto: net::ERR_ABORTED; maybe frame was detached?"))
    assert msg == "Threads 수집 실패: 페이지를 여는 도중에 끊겼어요"


def test_morning_waits_for_internet_then_runs_and_retries(monkeypatch):
    net = {"up": False}
    j = make(monkeypatch, net)
    runs = []
    monkeypatch.setattr(j, "run_full", lambda **k: runs.append(1) or True)
    nine = datetime(2026, 10, 20, 9, 0, 45)
    assert j.morning_tick(nine) is False and j.state["status"] == "인터넷 연결을 기다리는 중" and not runs
    assert j.morning_tick(datetime(2026, 10, 20, 9, 5)) is False  # 아직 끊김 — 하루 한 번 기회를 쓰지 않는다
    net["up"] = True
    assert j.morning_tick(datetime(2026, 10, 20, 9, 10)) is True and len(runs) == 1  # 연결되자마자
    assert j.morning_tick(datetime(2026, 10, 20, 9, 11)) is False  # 그 뒤로는 하루 한 번
    j.offline_retry = True  # 모으다 끊겼으면 연결되면 다시 (하루 몇 번까지)
    for minute in range(12, 12 + jobs.RETRY_OFFLINE + 2):
        j.morning_tick(datetime(2026, 10, 20, 9, minute))
        j.offline_retry = True
    assert len(runs) == 1 + jobs.RETRY_OFFLINE
    assert j.morning_tick(datetime(2026, 10, 20, 8, 59)) is False  # 시각 전엔 안 함


def test_chrome_failure_still_makes_rss_briefing(monkeypatch, tmp_path):
    """전용 Chrome이 20초 안에 안 떠도 RSS·브리핑은 이어서 (예전엔 그날 브리핑이 통째로 없었다)."""
    net = {"up": True}
    j = make(monkeypatch, net)
    monkeypatch.setattr(j, "_browser_collect", lambda w: (_ for _ in ()).throw(RuntimeError("전용 Chrome에 붙지 못했어요")))
    monkeypatch.setattr(jobs.catalog, "active", lambda cfg: [{"name": "f"}])
    monkeypatch.setattr(jobs.sources, "collect", lambda feeds, progress: ([{"url": "u"}], []))
    monkeypatch.setattr(jobs.briefing, "make_briefing", lambda cfg, db: ("2026-11-18", "# b", {"items": []}))
    monkeypatch.setattr(jobs.discovery, "remember_verdicts", lambda *a: None)
    monkeypatch.setattr(jobs.config, "BRIEFING_DIR", tmp_path)
    j.lock.acquire()
    j._run(make_brief=True)
    assert len(j.db.saved) == 1 and any("전용 Chrome" in w for w in j.state["warnings"])


def _brief_run(monkeypatch, tmp_path, j, stats_warn):
    monkeypatch.setattr(j, "_browser_collect", lambda w: j._notes.append("X 리스트를 12/01 19:10까지만 내려가서"))
    monkeypatch.setattr(jobs.catalog, "active", lambda cfg: [])
    monkeypatch.setattr(jobs.sources, "collect", lambda feeds, progress: ([], []))
    monkeypatch.setattr(jobs.briefing, "make_briefing", lambda cfg, db: ("2026-12-02", "# b", {"items": [], "stats": {}}))
    monkeypatch.setattr(jobs.funnel, "warnings", lambda db, stats, date: [stats_warn])
    monkeypatch.setattr(jobs.discovery, "remember_verdicts", lambda *a: None)
    monkeypatch.setattr(jobs.config, "BRIEFING_DIR", tmp_path)
    j.lock.acquire()
    j._run(make_brief=True)


def test_diagnostics_go_to_notes_not_warnings(monkeypatch, tmp_path):
    """빠진 구간·평소와 다른 양은 할 일이 없어 「수집 상태」로 접어 둔다 — 화면 위 경고·캐릭터 말은 할 일 있는 것만 (2026-12-02)."""
    j = make(monkeypatch, {"up": True})
    j._pending_notes = ["낮에 리스트 읽다 빠진 구간"]
    _brief_run(monkeypatch, tmp_path, j, "Threads 검색·태그 글이 평소보다 많이 들어왔어요")
    assert j.state["warnings"] == []
    assert j.state["notes"] == ["낮에 리스트 읽다 빠진 구간", "X 리스트를 12/01 19:10까지만 내려가서",
                                "Threads 검색·태그 글이 평소보다 많이 들어왔어요"]
    md = j.db.saved[0][1]
    assert "수집 상태" in md and "수집 경고" not in md
    assert j._pending_notes == []  # 한 번 붙였으면 다음 브리핑엔 안 붙는다


class ListDB(FakeDB):
    def __init__(self, today):
        super().__init__()
        self.today = today

    def briefing_for(self, date):
        return {"date": date} if self.today else None


def _list_job(monkeypatch, today=True, seen_hours=None, every=None):
    j = make(monkeypatch, {"up": True})
    j.db = ListDB(today)
    j.cfg = {"schedule": {"briefing_after": "09:00"},
             "x": {"list_url": "https://x.com/i/lists/123456789", **({"list_every_hours": every} if every is not None else {})}}
    j._list_tried = 0.0
    from datetime import timedelta, timezone
    seen = None if seen_hours is None else datetime.now(timezone.utc) - timedelta(hours=seen_hours)
    monkeypatch.setattr(jobs.accounts, "list_seen", lambda cfg: seen)
    runs = []
    monkeypatch.setattr(j, "_run_list", lambda: (runs.append(1), j.state.update(running=False), j.lock.release()))
    fake = type("T", (), {"__init__": lambda self, target, daemon: setattr(self, "t", target), "start": lambda self: self.t()})
    monkeypatch.setattr(jobs, "threading", type("M", (), {"Thread": fake, "Lock": threading.Lock}))
    return j, runs


def test_list_tick_reads_the_list_between_briefings(monkeypatch):
    """낮에도 리스트만 읽는다: 4시간 넘게 안 봤으면 시작, 한 번 시작하면 4시간 동안은 다시 시도하지 않는다."""
    j, runs = _list_job(monkeypatch, seen_hours=5)
    assert j.list_tick(datetime(2026, 12, 2, 14, 0)) is True and runs == [1]
    assert j.list_tick(datetime(2026, 12, 2, 14, 1)) is False and runs == [1]
    j, runs = _list_job(monkeypatch, seen_hours=2)
    assert j.list_tick(datetime(2026, 12, 2, 14, 0)) is False and not runs  # 2시간 전에 봤음


def test_list_tick_steps_aside(monkeypatch):
    """아침 수집 직전(지정 시각이 지났는데 오늘 브리핑이 없음)·다른 수집 중·끔(0)·리스트 없음이면 읽지 않는다."""
    j, runs = _list_job(monkeypatch, today=False, seen_hours=20)
    assert j.list_tick(datetime(2026, 12, 2, 9, 5)) is False
    assert j.list_tick(datetime(2026, 12, 2, 7, 0)) is True  # 지정 시각 전이면 읽어 둔다
    j, runs = _list_job(monkeypatch, seen_hours=20)
    j.state["running"] = True
    assert j.list_tick(datetime(2026, 12, 2, 14, 0)) is False
    j, runs = _list_job(monkeypatch, seen_hours=20, every=0)
    assert j.list_tick(datetime(2026, 12, 2, 14, 0)) is False
    j, runs = _list_job(monkeypatch, seen_hours=20)
    j.cfg["x"]["list_url"] = ""
    assert j.list_tick(datetime(2026, 12, 2, 14, 0)) is False and not runs


def test_morning_waits_while_the_list_is_read(monkeypatch):
    """리스트를 읽는 동안(running) 아침 수집은 기회를 쓰지 않고 기다린다."""
    j, _ = _list_job(monkeypatch, today=False)
    j.state["running"] = True
    assert j.morning_tick(datetime(2026, 12, 2, 9, 1)) is False and j._tried is None


def test_run_list_keeps_gaps_for_the_next_briefing_and_frees_the_lock(monkeypatch):
    j = make(monkeypatch, {"up": True})
    j.cfg = {"x": {"list_url": "https://x.com/i/lists/123456789"}, "chrome": {"minimize_while_collecting": False}}
    j.state["status"] = "완료"
    monkeypatch.setattr(jobs.chrome, "ensure_chrome", lambda port: None)
    monkeypatch.setattr(jobs.briefing, "window_start", lambda db: datetime(2026, 12, 1))
    monkeypatch.setattr(jobs.accounts, "list_since", lambda cfg, since: since)
    marked = []
    monkeypatch.setattr(jobs.accounts, "mark_x_visited", lambda v: marked.extend(v))
    monkeypatch.setattr(j, "_with_browser", lambda port, fn: fn(None))
    monkeypatch.setattr(j, "_saver", lambda users: type("S", (), {"flush": lambda self: None})())

    def fake_list(ctx, cfg, since, users, on_batch, visited, meta, gaps, progress):
        visited.append("list:123456789")
        gaps.append("X 리스트를 …까지만")
    monkeypatch.setattr(jobs.x, "collect_list", fake_list)
    j.lock.acquire()
    j.state["running"] = True
    j._run_list()
    assert marked == ["list:123456789"] and j._pending_notes == ["X 리스트를 …까지만"]
    assert not j.lock.locked() and j.state["running"] is False and j.state["status"] == "완료"

    monkeypatch.setattr(jobs.x, "collect_list", lambda *a: (_ for _ in ()).throw(jobs.NeedLogin("X 로그인이 필요해요")))
    j.lock.acquire()
    j._run_list()  # 로그인 경고는 아침 수집 몫 — 조용히 넘어가고 자물쇠는 푼다
    assert not j.lock.locked() and j.state["warnings"] == []


def test_pending_notes_survive_a_failed_briefing(monkeypatch, tmp_path):
    """낮 리스트 읽기의 빠진 구간은 브리핑이 저장될 때까지 들고 있는다 (AI 실패로 저장 못 하면 다음 시도에 다시)."""
    j = make(monkeypatch, {"up": True})
    j._pending_notes = ["낮에 리스트 읽다 빠진 구간"]
    monkeypatch.setattr(j, "_browser_collect", lambda w: None)
    monkeypatch.setattr(jobs.catalog, "active", lambda cfg: [])
    monkeypatch.setattr(jobs.sources, "collect", lambda feeds, progress: ([], []))
    monkeypatch.setattr(jobs.briefing, "make_briefing", lambda cfg, db: (_ for _ in ()).throw(RuntimeError("한도")))
    monkeypatch.setattr(failures, "why", lambda e, cfg: str(e))
    j.lock.acquire()
    j._run(make_brief=True)
    assert not j.db.saved and j._pending_notes == ["낮에 리스트 읽다 빠진 구간"]
    _brief_run(monkeypatch, tmp_path, j, "평소와 다름")
    assert "낮에 리스트 읽다 빠진 구간" in j.db.saved[0][1] and j._pending_notes == []


def test_list_keeps_going_after_the_morning_attempt_failed(monkeypatch):
    """아침 브리핑이 AI 실패로 저장되지 않았어도, 그날 아침 시도를 이미 썼으면 낮 리스트 읽기는 계속한다."""
    j, runs = _list_job(monkeypatch, today=False, seen_hours=20)
    j._tried = datetime(2026, 12, 2).date()
    assert j.list_tick(datetime(2026, 12, 2, 14, 0)) is True and runs == [1]
    j, runs = _list_job(monkeypatch, today=False, seen_hours=20)
    j._tried, j.offline_retry = datetime(2026, 12, 2).date(), True  # 끊겨서 다시 돌 차례면 비켜 준다
    assert j.list_tick(datetime(2026, 12, 2, 14, 0)) is False
