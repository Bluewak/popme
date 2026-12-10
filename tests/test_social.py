"""SNS 수집 단계 (popme/social.py): 한 플랫폼이 실패해도 수집은 이어 가고, 후보 확인은 그 플랫폼 수집기로."""
from datetime import datetime

from popme import social


class FakeDB:
    def __init__(self):
        self.tweets, self.profiles, self.checked = [], [], []

    def upsert_tweets(self, batch):
        self.tweets += batch

    def upsert_profiles(self, ps):
        self.profiles += list(ps)

    def mark_checked(self, handles):
        self.checked += handles


def boom(*a, **k):
    raise RuntimeError("boom")


def test_collect_x_failure_stays_inside(monkeypatch):
    monkeypatch.setattr(social.material, "window_start", lambda db: datetime(2026, 12, 1))
    monkeypatch.setattr(social.accounts, "x_plan", lambda cfg, db, since, gaps=None: ([], {}))
    monkeypatch.setattr(social.accounts, "list_since", lambda cfg, since: since)
    monkeypatch.setattr(social.accounts, "mark_x_visited", lambda v: None)
    monkeypatch.setattr(social.x, "collect", boom)
    warnings, progress = [], []
    social.collect_x(None, {}, FakeDB(), [], warnings, progress.append, lambda what, e: f"{what} 수집 실패: {e}")
    assert warnings == ["X 수집 실패: boom"] and progress[-1] == "X 완료"


def test_collect_threads_failure_stays_inside(monkeypatch):
    monkeypatch.setattr(social.accounts, "threads_accounts", boom)
    warnings, progress = [], []
    social.collect_threads(None, {}, FakeDB(), [], warnings, progress.append, lambda what, e: f"{what} 수집 실패: {e}")
    assert warnings == ["Threads 수집 실패: boom"] and progress[-1] == "Threads 완료"


def test_check_candidates_uses_platform_collector(monkeypatch):
    called = []
    monkeypatch.setattr(social.discovery.checks, "evaluate", lambda db, cfg, platform: None)
    monkeypatch.setattr(social.discovery.checks, "review", lambda db, cfg, platform: None)
    monkeypatch.setattr(social.discovery.checks, "needs_check", lambda db, cfg, platform: ["threads/a"])
    monkeypatch.setattr(social.threads, "check_profiles", lambda ctx, names, progress, users: called.append(names) or [])
    monkeypatch.setattr(social.x, "check_profiles", lambda *a: called.append("x"))
    db = FakeDB()
    social.check_candidates("threads", None, {}, db, [], [], print)
    assert called == [["a"]] and db.checked == ["threads/a"]


def test_check_candidates_failure_goes_to_notes(monkeypatch):
    monkeypatch.setattr(social.discovery.checks, "evaluate", boom)
    notes, warnings = [], []
    social.check_candidates("x", None, {}, FakeDB(), notes, warnings, print)
    assert notes == ["발굴 후보 확인 실패 (x): boom"] and warnings == []
