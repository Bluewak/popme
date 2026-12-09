"""페이지 읽기 루프(X 계정·X 리스트·Threads)의 지금 동작을 고정한다 — 기다리는 시간, 스크롤 거리, 로그인 막힘,
경로(via) 붙이기, 원본 남기기. 세 루프를 한 벌로 합쳐도 이 테스트는 그대로 통과해야 한다 (2026-12-09 수집 경계 정리)."""
import json
import random

import pytest

from popme.collectors import NeedLogin, threads, x
from tests.test_early_stop import GQL, LIST_GQL, OLD, SINCE, FakePage, list_batch, th_post, x_batch


class RecPage(FakePage):
    """기다린 시간·휠 거리·페이지 안 스크롤을 기록한다."""

    def __init__(self, batches, scripts=(), after_goto=None):
        super().__init__(batches, scripts)
        self.waits, self.wheels, self.evaluates = [], [], []
        self.after_goto = after_goto
        page = self

        class Mouse:
            def wheel(self, dx, dy):
                page.wheels.append(dy)
                page.scrolls += 1
                page.emit()
        self.mouse = Mouse()

    def goto(self, url, **_):
        self.url = self.after_goto or url
        self.emit()

    def wait_for_timeout(self, ms):
        self.waits.append(ms)

    def evaluate(self, js):
        self.evaluates.append(js)
        self.scrolls += 1
        self.emit()


@pytest.fixture
def low(monkeypatch):
    """난수는 늘 아래 끝 — 기다리는 시간·스크롤 거리 범위의 아래 값이 그대로 보인다."""
    monkeypatch.setattr(random, "uniform", lambda a, b: a)
    monkeypatch.setattr(random, "randint", lambda a, b: a)


@pytest.fixture
def dumps(monkeypatch):
    got = []
    monkeypatch.setattr(x, "dump_raw", lambda kind, name, data, *a, **k: got.append((kind, name)))
    monkeypatch.setattr(threads, "dump_raw", lambda kind, name, data, *a, **k: got.append((kind, name)))
    return got


def test_x_visit_wait_and_scroll_sequence(low, dumps):
    page = RecPage([x_batch(0, OLD)] * 3, after_goto=GQL)
    x._visit(page, "https://x.com/search?q=a", "search:0", 2, [], set())
    assert page.waits == [3000, 2500, 2500] and page.wheels == [1400, 1400]


def test_threads_visit_wait_and_scroll_sequence(low, dumps):
    page = RecPage([])
    threads._visit(page, "https://www.threads.com/search?q=a", "th-search:a", 2, [])
    assert page.waits == [4000, 2500, 2500] and page.wheels == [1500, 1500]


def test_x_list_wait_and_scroll_sequence(low, dumps, monkeypatch):
    monkeypatch.setattr(x, "LIST_SCROLLS", 3)
    never = "2000-01-01T00:00:00+00:00"  # 여기까지는 못 내려간다 — 스크롤을 다 쓴다
    page = RecPage([list_batch([])] * 4, after_goto=LIST_GQL)
    x._visit_list(page, "https://x.com/i/lists/1", "list:1", never, [], set())
    assert page.waits == [3000, 2500, 2500, 2500] and page.wheels == []
    assert page.evaluates == ["window.scrollBy(0, document.body.scrollHeight)"] * 3


def test_x_visit_block_marker_raises_need_login(low, dumps):
    page = RecPage([], after_goto="https://x.com/i/flow/login?redirect=1")
    with pytest.raises(NeedLogin, match=r"^X 로그인이 필요해요 \(https://x.com/i/flow/login\?redirect=1\)$"):
        x._visit(page, "https://x.com/me", "user:me", 3, [], set(), "me", SINCE)
    assert page.handlers == [] and page.wheels == []


def test_x_list_block_marker_raises_need_login(low, dumps):
    page = RecPage([], after_goto="https://x.com/account/access")
    with pytest.raises(NeedLogin, match=r"^X 로그인이 필요해요 \(https://x.com/account/access\)$"):
        x._visit_list(page, "https://x.com/i/lists/1", "list:1", SINCE, [], set())
    assert page.handlers == [] and page.evaluates == []


def test_threads_visit_login_url_raises_need_login(low, dumps):
    page = RecPage([], after_goto="https://www.threads.com/login?next=/")
    with pytest.raises(NeedLogin, match=r"^Threads 로그인이 필요해요\. 트레이 메뉴 > 전용 Chrome 열기에서 로그인해 주세요\.$"):
        threads._visit(page, "https://www.threads.com/@me", "th-user:me", 3, [], "me", SINCE)
    assert page.handlers == [] and page.wheels == []


def test_x_visit_tags_via_dumps_raw_and_reports_answered(low, dumps):
    data = {**x_batch(0, OLD), "data": {"user": {"result": {"timeline_v2": x_batch(0, OLD)["data"]}}}}
    page = RecPage([data], after_goto="https://x.com/i/api/graphql/abc/UserTweets?variables=1")
    out, ops, answered = [], set(), []
    got = x._visit(page, "https://x.com/me", "user:me", 0, out, ops, answered=answered)
    assert got == 5 and [t["via"] for t in out] == ["user:me"] * 5
    assert dumps == [("x", "user_me_UserTweets")]
    assert answered == [True] and ops == {"UserTweets"}


def test_x_visit_skips_skip_ops(low, dumps):
    page = RecPage([x_batch(0, OLD)], after_goto="https://x.com/i/api/graphql/abc/ExploreSidebar")
    out, ops = [], set()
    assert x._visit(page, "https://x.com/me", "user:me", 0, out, ops) == 0
    assert out == [] and ops == set() and dumps == []


def test_threads_visit_dedupes_and_dumps(low, dumps):
    same = json.dumps({"posts": [th_post("c1", OLD)]})
    page = RecPage([], scripts=[same, same])
    out = []
    assert threads._visit(page, "https://www.threads.com/search?q=a", "th-search:a", 0, out) == 1
    assert out[0]["via"] == "th-search:a" and dumps == [("threads", "th-search_a")]
