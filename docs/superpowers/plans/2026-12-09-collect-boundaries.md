# 수집 경계 정리 (PR1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `jobs.py`에서 실패 문구·일정 동기화·SNS 수집 절차를 떼어 내고, X·Threads 페이지 읽기 루프 세 벌을 한 벌로 합친다. 동작은 그대로.

**Architecture:** 새 모듈 `failures.py`, `calendars.py`, `social.py`로 옮기고 `collectors/__init__.py`에 `browse()`를 둔다. `jobs.py`에는 상태·자물쇠·실행 순서·스케줄·전용 Chrome 붙이기만 남긴다. 옮기기 전에 루프의 현재 동작을 테스트로 고정한다.

**Tech Stack:** Python 3.11, Playwright(동기 API), pytest

**Spec:** `docs/superpowers/specs/2026-12-09-boundaries-design.md` (PR1 절)

## Global Constraints

- 동작 변경 금지: 수집 순서·기다리는 시간 범위·스크롤 거리·사용자 문구·DB 구조·설정 키·화면 HTML 그대로.
- 옮긴 이름을 옛 자리에서 다시 내보내지 않는다. 테스트도 새 자리를 보게 같은 커밋에서 고친다. 테스트 단언(무엇을 확인하나)은 바꾸지 않는다.
- 기준선 `pytest` 476개 통과 (main `ccec883`). 모든 커밋에서 전부 통과.
- 커밋 전 `python tools/check_private.py` 통과. 코드·커밋에서 마스코트는 「캐릭터」로 부른다.
- Python으로 파일을 쓰면 `newline=""`; 커밋 전 `git diff --stat`으로 줄 수가 터무니없이 늘지 않았는지 (CRLF) 확인.
- 브랜치 `collect-boundaries` (main에서). PR 하나. 머지 전 PR 리뷰 댓글 확인.
- 커밋 메시지는 한국어, 끝에 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. 수집 도중 사용자가 전용 Chrome 창을 닫음 → 경고가 `CHROME_CLOSED`로 시작하고, 끝나면 「다시 모으기」 알림(`chrome_closed`)이 그대로 떠야 한다 (X·Threads 스레드가 같은 `_closed` 목록에 기록). → Task 3
2. X 로그인이 풀린 채 페이지를 엶 → `browse`가 `NeedLogin`을 올리고 경고 문구는 지금과 글자 하나 같지 않으면 안 된다. → Task 1
3. X 수집이 예외로 실패 → 일정·Threads·RSS·브리핑은 이어서 진행 (예외가 `collect_x` 밖으로 나가지 않음). → Task 5
4. 일정 출처를 "none"으로 바꿈 → 예전 일정이 지워지고(`retire_calendars("none")`) 장소 날씨 갱신은 안 함. → Task 4
5. 낮 리스트 읽기 중 로그인 풀림 → 경고 없이 넘어가고 자물쇠를 푼다 (기존 `test_run_list_*`가 새 자리를 patch해도 통과). → Task 5

---

### Task 1: 페이지 읽기 루프 동작 고정 테스트

옮기기 전에 main 동작을 기록한다. 기존 `tests/test_early_stop.py`가 「언제 멈추나」는 이미 확인하므로, 빠진 것만 더한다.

**Files:**
- Create: `tests/test_browse_characterization.py` (가짜 페이지는 `tests/test_early_stop.py`의 `FakePage`·`FakeResponse`·`x_batch`·`th_post`를 import해서 쓴다)
- Add: `docs/superpowers/specs/2026-12-09-boundaries-design.md`, 이 계획 파일

**Interfaces:**
- Produces: 이후 모든 Task에서 그대로 통과해야 하는 테스트 묶음.

- [ ] **Step 1: 브랜치 만들기** — `git switch -c collect-boundaries`

- [ ] **Step 2: 테스트 작성** — `random.uniform`은 `lambda a, b: a`, `random.randint`는 `lambda a, b: a`로 바꿔 끼우고 (`monkeypatch.setattr(random, ...)`, 모듈 전역이라 옮긴 뒤에도 그대로 듣는다), 가짜 페이지에 `wait_for_timeout` 값과 `mouse.wheel`의 dy, `evaluate` 호출을 기록하게 한다. `dump_raw`는 호출 인자를 기록하는 가짜로.

```python
def test_x_visit_wait_and_scroll_sequence(...):
    # 검색 페이지, scrolls=2: 열고 3000 기다림, 그다음 (wheel 1400, 2500)×2
    assert page.waits == [3000, 2500, 2500] and page.wheels == [1400, 1400]

def test_threads_visit_wait_and_scroll_sequence(...):
    # 검색 페이지, scrolls=2
    assert page.waits == [4000, 2500, 2500] and page.wheels == [1500, 1500]

def test_x_list_wait_and_scroll_sequence(...):
    # since=None이 아니라 멈추지 않는 since, LIST_SCROLLS만큼 evaluate("window.scrollBy(...)") 
    assert page.waits[0] == 3000 and set(page.waits[1:]) == {2500} and page.evaluates == x.LIST_SCROLLS

def test_x_visit_block_marker_raises_need_login(...):
    # goto 뒤 page.url에 x.BLOCK_MARKERS[0]이 들어 있으면
    with pytest.raises(NeedLogin, match=r"^X 로그인이 필요해요 \("): ...
    assert page.handlers == []   # 리스너는 떼어졌다

def test_threads_visit_login_url_raises_need_login(...):
    # goto 뒤 page.url = "https://www.threads.com/login?..."
    with pytest.raises(NeedLogin, match="^Threads 로그인이 필요해요. 트레이 메뉴 > 전용 Chrome 열기에서 로그인해 주세요.$"): ...
    assert page.handlers == []

def test_x_visit_tags_via_dumps_raw_and_reports_answered(...):
    # UserTweets 응답 하나(글 5개, data.user.result.timeline 있음), owner·since 없음, scrolls=0
    assert [t["via"] for t in out] == ["user:me"] * 5
    assert dumps == [("x", "user_me_UserTweets")]
    assert answered == [True] and ops_seen == {"UserTweets"}

def test_x_visit_skips_skip_ops(...):
    # SKIP_OPS 중 하나의 URL로 온 응답은 무시된다
    assert out == [] and ops_seen == set()

def test_threads_visit_dedupes_and_dumps(...):
    # 같은 code 글이 두 응답에 실려도 하나
    assert len(out) == 1 and out[0]["via"] == "th-search:a" and dumps[0][0] == "threads"
```

dump 이름은 지금 코드 그대로 계산되는 값(`f"{via}_{_op(url)}".replace(":", "_").replace("/", "_")[:60]`, Threads는 `via.replace(":", "_")[:40]`)을 기대값으로 적는다.

- [ ] **Step 3: 실행** — `pytest tests/test_browse_characterization.py -v` → 전부 PASS (지금 동작을 기록하는 테스트라 처음부터 통과해야 한다. 실패하면 테스트를 코드에 맞춘다).

- [ ] **Step 4: 전체** — `pytest -q` → 476 + 새 테스트 수 passed.

- [ ] **Step 5: 커밋** — 설계 문서·계획·새 테스트. 메시지 `수집 경계 정리 설계와 페이지 읽기 루프 동작 고정 테스트`.

---

### Task 2: `collectors.browse()`로 루프 세 벌 합치기

**Files:**
- Modify: `popme/collectors/__init__.py` (`browse` 추가, `SECTION`과 그 주석 삭제)
- Modify: `popme/collectors/x.py` (`_visit`, `_visit_list`), `popme/collectors/threads.py` (`_visit`)
- Modify: `popme/funnel.py` (`VIA_GROUP` 접두어를 `VIA_*` 상수로)

**Interfaces:**
- Produces:
```python
def browse(page, url, responses: list, *, keep, blocked, settle: tuple[int, int], scrolls: int,
           scroll, pause: tuple[int, int], stop=lambda: False) -> int
```
  `keep(r) -> bool`: 가로챌 응답인가 (맞으면 `responses`에 넣는다). `blocked(page) -> str | None`: 막혔으면 `NeedLogin`에 넣을 문구.
  `scroll(page)`: 스크롤 한 번. `stop() -> bool`: 스크롤 전에 부른다, 참이면 멈춤. 반환: 실제 스크롤 횟수.
  순서는 지금 세 루프와 같다: `on` → `goto(url, wait_until="domcontentloaded", timeout=45000)` → `wait_for_timeout(uniform(*settle))` → `blocked` → (`stop` 확인 → `scroll` → `wait_for_timeout(uniform(*pause))`)×scrolls → `finally: remove_listener`.

- [ ] **Step 1: `browse` 구현** (`collectors/__init__.py`, `random` import).
- [ ] **Step 2: 세 루프가 `browse`를 쓰게** — 응답 풀기(`drain`, `_page_posts`), 멈춤 판단, 결과 처리(dump_raw·via·로그·answered)는 각 모듈에 남긴다. 넘기는 값: X 계정 `settle=(3000, 5000)`, `pause=(2500, 5000)`, `scroll=lambda p: p.mouse.wheel(0, random.randint(1400, 2400))`; X 리스트 같은 settle·pause, `scroll=lambda p: p.evaluate("window.scrollBy(0, document.body.scrollHeight)")`, `stop`이 `drain()` 후 `_list_reached` 판단; Threads `settle=(4000, 6000)`, `pause=(2500, 4500)`, wheel `randint(1500, 2300)`, `blocked`는 `"/login" in page.url`.
- [ ] **Step 3: `SECTION` 삭제, `funnel.VIA_GROUP`을 `VIA_X_USER` 등으로** (값은 같다).
- [ ] **Step 4: 확인** — `pytest tests/test_browse_characterization.py tests/test_early_stop.py tests/test_collect_feedback.py -v` → PASS, 이어서 `pytest -q` 전부 PASS. `grep -rn "SECTION" popme/collectors` → 없음.
- [ ] **Step 5: 커밋** — `X·Threads 페이지 읽기 루프를 collectors.browse 하나로`.

---

### Task 3: `popme/failures.py` — 실패를 사람 말로

**Files:**
- Create: `popme/failures.py`
- Modify: `popme/jobs.py`, `popme/app.py:30`
- Modify tests: `tests/test_collect_feedback.py`, `tests/test_offline.py` (`jobs.why`·`jobs.missed`·`Jobs._fail`·`j._fail` → `failures.*`; `jobs.config` patch가 `why` 때문이면 `failures`가 보는 쪽으로)

**Interfaces:**
- Produces (`popme/failures.py`): `NET_HOSTS`, `OFFLINE`, `CHROME_CLOSED`, `online(timeout=4) -> bool`, `missed(names) -> str`, `chrome_closed(e) -> bool`, `why(e, cfg=None) -> str` (본문 그대로 옮김), 그리고
```python
def describe(what: str, e: Exception, cfg=None, closed: list | None = None) -> str
```
  지금 `Jobs._fail` 그대로: 오프라인이면 `OFFLINE` 문구, Chrome 닫힘이면 `closed`에 `what`을 넣고(`closed`가 None이 아니면) `CHROME_CLOSED` 문구, 아니면 `f"{what} 수집 실패: {why(e, cfg)}"`.
- `Jobs`에는 `self._fail = lambda what, e: failures.describe(what, e, self.cfg, self._closed)` 대신 메서드 `_fail(self, what, e)`를 한 줄로 남겨도 된다 (뒤 Task들이 `fail` 콜백으로 넘긴다).

- [ ] **Step 1: 실패 테스트 작성** (`tests/test_collect_feedback.py`)
```python
def test_describe_records_chrome_closed(monkeypatch):
    monkeypatch.setattr(failures, "online", lambda: True)
    closed = []
    msg = failures.describe("Threads", RuntimeError("Target closed"), closed=closed)
    assert msg.startswith(failures.CHROME_CLOSED) and closed == ["Threads"]

def test_describe_without_closed_list(monkeypatch):
    monkeypatch.setattr(failures, "online", lambda: True)
    assert failures.describe("X", RuntimeError("Target closed")).startswith(failures.CHROME_CLOSED)
```
- [ ] **Step 2: 실행** — `pytest tests/test_collect_feedback.py -k describe -v` → FAIL (`No module named popme.failures`).
- [ ] **Step 3: 옮기기** — 위 이름들을 `failures.py`로, `jobs.py`·`app.py`는 새 자리에서 가져온다. 기존 테스트의 참조를 새 자리로.
- [ ] **Step 4: 확인** — `pytest -q` 전부 PASS. `grep -rnE "jobs\.(why|missed|online|chrome_closed|OFFLINE|CHROME_CLOSED)|Jobs\._fail" popme tests` → 없음.
- [ ] **Step 5: 커밋** — `수집·브리핑 실패 문구를 failures.py로`.

---

### Task 4: `popme/calendars.py` — 일정 출처 하나 고르고 동기화

**Files:**
- Create: `popme/calendars.py`, `tests/test_calendars.py`
- Modify: `popme/jobs.py` (`calendar_source`, `_collect_calendar_x`의 일정 부분 제거), `popme/app.py:30,498,594`

**Interfaces:**
- Consumes: Task 3의 `fail(what, e) -> str` 콜백 모양.
- Produces:
```python
def source(cfg) -> str          # 지금 calendar_source 그대로
def sync(ctx, cfg, db, progress, warnings: list, fail) -> None
```
  `_collect_calendar_x`의 첫 `try` 블록을 그대로 옮긴다 (ics·caldav·timetree·none 분기, `retire_calendars`, `event_weather.refresh`, `NeedLogin` → `warnings.append(str(e))`, 그 밖의 예외 → `log.exception("일정 수집 실패")` + `warnings.append(fail("일정", e))`).

- [ ] **Step 1: 실패 테스트 작성** — 호출을 기록하는 가짜 db(`upsert_events`, `retire_calendars`).
```python
def test_none_retires_old_events_and_skips_weather(monkeypatch):
    monkeypatch.setattr(calendars.event_weather, "refresh", lambda *a: pytest.fail("안 씀이면 날씨 갱신 안 함"))
    calendars.sync(None, {"calendar": {"source": "none"}}, db, print, warnings, fail)
    assert db.calls == [("retire_calendars", ("none",))] and warnings == []

def test_default_source_is_timetree():
    assert calendars.source({}) == "timetree"

def test_failure_becomes_warning_not_exception(monkeypatch):
    monkeypatch.setattr(calendars.timetree, "collect", lambda *a: (_ for _ in ()).throw(RuntimeError("boom")))
    calendars.sync(None, {}, db, print, warnings, lambda what, e: f"{what} 수집 실패")
    assert warnings == ["일정 수집 실패"]

def test_need_login_is_shown_as_is(monkeypatch):
    monkeypatch.setattr(calendars.timetree, "collect", lambda *a: (_ for _ in ()).throw(NeedLogin("TimeTree 로그인이 필요해요")))
    calendars.sync(None, {}, db, print, warnings, fail)
    assert warnings == ["TimeTree 로그인이 필요해요"]
```
- [ ] **Step 2: 실행** — `pytest tests/test_calendars.py -v` → FAIL (모듈 없음).
- [ ] **Step 3: 옮기기** — `jobs`는 X 스레드에서 `calendars.sync(ctx, self.cfg, self.db, progress, warnings, self._fail)`를 먼저 부르고 X 부분을 이어서 부른다 (X 부분은 Task 5 전까지 `jobs`에 남는다). `app.py`는 `calendars.source`를 쓴다.
- [ ] **Step 4: 확인** — `pytest -q` 전부 PASS. `grep -rn "calendar_source" popme tests` → 없음.
- [ ] **Step 5: 커밋** — `일정 동기화를 calendars.py로`.

---

### Task 5: `popme/social.py` — X·Threads 수집 단계와 발굴

**Files:**
- Create: `popme/social.py`, `tests/test_social.py`
- Modify: `popme/jobs.py` (`Saver`, X 수집 부분, `_sync_x_list`, `_collect_threads`, `_calibrate`, `_saver`, `_check_candidates`, `_run_list`의 리스트 읽기 부분)
- Modify tests: `tests/test_collect_feedback.py:162` (`jobs.Saver` → `social.Saver`), `tests/test_offline.py:192-216` (`jobs.x`·`jobs.accounts`·`jobs.briefing` patch → `social.x`·`social.accounts`·`social.briefing`; `jobs.chrome.ensure_chrome` patch는 그대로)

**Interfaces:**
- Consumes: Task 3 `fail` 콜백, `failures`는 직접 쓰지 않는다.
- Produces (모두 `popme/social.py`):
```python
class Saver                                   # 그대로 옮김
def collect_x(ctx, cfg, db, notes: list, warnings: list, progress, fail) -> None
def sync_x_list(ctx, cfg, db, name, warnings: list, progress, fail) -> None
def collect_threads(ctx, cfg, db, notes: list, warnings: list, progress, fail) -> None
def check_candidates(platform: str, ctx, cfg, db, notes: list, warnings: list, progress) -> None
def calibrate(cfg, db) -> None
def read_x_list(ctx, cfg, db, since: str) -> list[str]   # 빠진 구간(gaps)을 돌려준다
COLLECTORS = {"x": x, "threads": threads}     # check_candidates가 check_profiles를 고르는 표
```
  `collect_x`는 `_collect_calendar_x`의 두 번째 `try` 블록 그대로 (`since = briefing.window_start(db).isoformat()`도 안에서, 끝에 `progress("X 완료")`). `notes`는 지금 `self._notes`. `read_x_list`는 `_run_list`의 `run(ctx)` 안 수집 부분 + `saver.flush()` (최소화는 `jobs`에 남긴다).
- 남는 `jobs._run_list`: `ensure_chrome` → `since` 계산 → `_with_browser`(최소화 + `gaps = social.read_x_list(...)`) → `self._pending_notes += gaps`, 예외 처리와 `finally`는 그대로.

- [ ] **Step 1: 실패 테스트 작성** (`tests/test_social.py`)
```python
def test_collect_x_failure_stays_inside(monkeypatch):
    # accounts.x_plan 등은 빈 값으로, x.collect가 RuntimeError("boom")
    social.collect_x(None, {}, db, notes, warnings, progress.append, lambda what, e: f"{what} 수집 실패: boom")
    assert warnings == ["X 수집 실패: boom"] and progress[-1] == "X 완료"

def test_check_candidates_uses_platform_collector(monkeypatch):
    # discovery.needs_check가 ["threads/a"]를 주면 threads.check_profiles(ctx, ["a"], ...)가 불린다
    assert called == [("threads", ["a"])]

def test_check_candidates_failure_goes_to_notes(monkeypatch):
    # discovery.evaluate가 RuntimeError("boom")
    assert notes == ["발굴 후보 확인 실패 (x): boom"] and warnings == []
```
- [ ] **Step 2: 실행** — `pytest tests/test_social.py -v` → FAIL (모듈 없음).
- [ ] **Step 3: 옮기기** — `jobs._browser_collect`의 X 스레드는 `calendars.sync(...)` 다음 `social.collect_x(ctx, self.cfg, self.db, self._notes, warnings, progress("x"), self._fail)`, Threads 스레드는 `social.collect_threads(...)`. `jobs`에서 `accounts`·`discovery`·`fieldscale`·`x`·`threads`·`timetree`·`ics`·`caldav` import가 더 필요 없으면 지운다 (`_run`이 쓰는 `discovery.remember_verdicts`는 남는다).
- [ ] **Step 4: 확인** — `pytest -q` 전부 PASS. `wc -l popme/jobs.py` → 300 이하. `grep -rnE "jobs\.(Saver|x|threads|accounts)\b|_collect_threads|_check_candidates|_sync_x_list|_calibrate" popme tests` → 없음.
- [ ] **Step 5: 커밋** — `X·Threads 수집 단계와 발굴을 social.py로`.

---

### Task 6: 마무리와 PR

- [ ] **Step 1: 옛 이름 전수 확인** — `grep -rnE "from popme.jobs import|jobs\.(why|missed|online|calendar_source|Saver|CHROME_CLOSED)" popme tests` → `app.py`의 `Jobs` import만 남아야 한다.
- [ ] **Step 2: 전체 테스트** — `pytest -q` → 전부 PASS, 수는 476 + 새 테스트.
- [ ] **Step 3: 개인 문구 검사** — `python tools/check_private.py` → `✓ … 통과`.
- [ ] **Step 4: 줄 수 기록** — `git diff --stat main` 과 `wc -l popme/jobs.py popme/failures.py popme/calendars.py popme/social.py popme/collectors/*.py` 를 PR 본문에 넣는다.
- [ ] **Step 5: 푸시·PR** — `git push -u origin collect-boundaries`, `gh pr create` (본문: 무엇을 어디로 옮겼나 표, 동작 고정 테스트, 머지 뒤 첫 아침 경로별 받은 글 수를 지난 7일과 견줄 것, 끝에 `🤖 Generated with [Claude Code](https://claude.com/claude-code)`).
