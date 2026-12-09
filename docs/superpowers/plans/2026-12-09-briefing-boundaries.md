# 브리핑 경계 정리 (PR2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `briefing.py`(800줄)를 재료(`material`)·같은 소식 묶기(`stories`)·카드 형식(`cards`)·브리핑 만들기(`briefing`) 넷으로 나눈다. 동작은 그대로.

**Architecture:** 옮기기 전에 원래 `briefing.py`를 `tests/legacy_briefing.py`로 복사해 두고, 같은 임시 DB·같은 가짜 AI로 옛것과 새것의 `make_briefing`·`ask` 재료를 나란히 돌려 프롬프트와 결과가 글자 하나까지 같은지 본다 (시각이 재료에 들어가 고정 파일과 견줄 수 없어서). 마지막 Task에서 복사본과 그 테스트를 지운다.

**Tech Stack:** Python 3.11, pytest, sqlite

**Spec:** `docs/superpowers/specs/2026-12-09-boundaries-design.md` (「PR2 자세한 설계」 절)

## Global Constraints

- 동작 변경 금지: 프롬프트 글자, 재료 구획·순서·한도, 카드 정리 규칙, 마크다운, 로그 문구 그대로.
- 옛 자리에서 다시 내보내기 금지. 테스트의 `monkeypatch.setattr(briefing, "…")`은 새 자리로, 단언은 그대로.
- 의존 방향: `material` → `stories`; `briefing` → `material`·`cards`; `ask` → `material`·`cards`·`briefing`. `cards`·`stories`는 다른 브리핑 모듈을 가져오지 않는다.
- 기준선 `pytest` 496 passed (main `6d4b73d`). 모든 커밋에서 전부 통과. `python -m ruff check popme tests` 통과.
- 커밋 전 `python tools/check_private.py`. Python으로 파일을 쓰면 `newline=""`.
- 브랜치 `briefing-boundaries`. PR 하나. 커밋 메시지 한국어, 끝에 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. 재료 구획이 하나라도 비면 옛것·새것이 같아도 그 구획 경로는 검증되지 않는다 → Task 1 테스트가 구획 머리줄이 모두 프롬프트에 있는지 먼저 단언한다.
2. AI가 데이터에 없는 링크를 준 카드 → 링크를 버리는 동작(`clean_items`)이 그대로. → Task 1 가짜 AI 답에 지어낸 링크 하나를 넣는다.
3. 같은 소식 RSS 글 여러 개 → 한 줄로 묶이고 「다른 제목」이 붙는 동작 그대로. → Task 1 데이터에 같은 사건 제목 둘.
4. 질문 답변(`ask`)이 쓰는 재료·일정 → 옛것과 같다. → Task 1에 `build_data(... with_events=True)` 비교 포함.
5. 저장된 예전 카드(옛 분류명) 보여 주기 → `cards.for_view`가 새 칸으로. 기존 `tests/test_briefing_interests.py`가 새 자리로 통과.

---

### Task 1: 옛 `briefing.py`와 나란히 견주는 테스트

**Files:**
- Create: `tests/legacy_briefing.py` (`git show 6d4b73d:popme/briefing.py` 그대로 — 첫 줄 독스트링 앞에 `# PR2 검증용 복사본. Task 5에서 지운다.` 한 줄만)
- Create: `tests/test_briefing_same_as_before.py`
- Add: 이 계획, 설계 문서 변경

**Interfaces:**
- Produces: `def run(mod, cfg, db) -> tuple[list[str], tuple]` — `mod.make_briefing(cfg, db)`를 가짜 `llm.ask`로 돌려 (AI가 받은 프롬프트들, 반환값)을 준다. 이후 Task마다 그대로 통과해야 한다.

- [ ] **Step 1:** `git switch briefing-boundaries` (이미 있음), 복사본 만들기.
- [ ] **Step 2: 테스트 작성** — 임시 DB(`tests/test_window_and_funnel.py`의 `_db`·`_tw`·`_post`·`_item`·`_brief` 재사용)에 넣는 것: 지난 브리핑 1개(어제), 내 X 계정 글·발굴 추가 계정 글, 인용 글과 원문, 보는 사람 둘이 반응한 글(여러 사람이 반응한 글), 한국어 X 검색 글, Threads 계정 글·태그 글, 지난 브리핑 뒤 늦게 받은 글, 같은 사건 RSS 제목 둘과 다른 RSS 하나, 일정 하나. `accounts.core_accounts`·`threads_accounts`·`discovery.candidates`는 고정값으로 바꿔 끼운다 (둘 다 같은 모듈 객체를 보므로 한 번만). 가짜 `llm.ask`: 받은 `(system, prompt)`를 기록하고, 데이터 안 URL 하나와 지어낸 URL 하나를 단 카드 2장 JSON을 돌려준다.
```python
def test_prompt_has_every_section(...):
    prompts, _ = run(legacy_briefing, cfg, db)
    for head in ("# X 핵심 계정", "# 여러 사람이 반응한 글", "# 한국어 X 반응 큰 글", "# Threads 계정",
                 "# 한국어 Threads 반응 큰 글", "# RSS", "# 발굴 후보"):   # 실제 머리줄은 legacy의 build_data에서 그대로 옮겨 적는다
        assert head in prompts[0]

def test_make_briefing_same_as_before(...):
    assert run(briefing, cfg, db) == run(legacy_briefing, cfg, db)

def test_question_material_same_as_before(...):
    since = ...
    assert material_build_data(cfg, db, since, with_events=True) == legacy_briefing.build_data(cfg, db, since, with_events=True)
```
  `material_build_data`는 이 Task에서는 `briefing.build_data`, Task 4에서 `material.build_data`로 바꾼다. 분 단위 시각이 두 실행 사이에 넘어가지 않게 `clock.tz`를 UTC로 고정하고 두 실행을 바로 잇는다.
- [ ] **Step 3: 실행** — `python -m pytest tests/test_briefing_same_as_before.py -v` → PASS (옛것과 새것이 아직 같은 코드).
- [ ] **Step 4: 잡는지 확인** — `popme/briefing.py`의 재료 머리줄 글자 하나, `clean_items`의 링크 라벨 길이 14 → 15를 바꿔 실행 → FAIL, 되돌리기.
- [ ] **Step 5: 전체** `python -m pytest -q` → 496 + 새 테스트 passed. **커밋** `브리핑 경계 정리 계획과 옛 briefing.py와 견주는 테스트`.

---

### Task 2: `popme/stories.py` — 같은 소식 묶기

**Files:** Create `popme/stories.py`; Modify `popme/briefing.py`; Modify tests `tests/test_window_and_funnel.py` (`briefing.stories`·`briefing._title_words` → `stories.…`).

**Interfaces:**
- Produces: `stories(rows, query="") -> list`, `other_titles(story) -> str` (예전 `_other_titles`, `rss_items`가 바깥에서 부르므로 밑줄을 뗀다), `_same_story`, `_title_words`, `_bare_title`, 상수 `_WORD`, `STORY_STOP`, `_JOSA`, `EN_STOP`, `_DATEISH`, `OTHER_TITLES`. `import re`만.

- [ ] **Step 1:** 기존 테스트가 새 자리를 보게 고친다 → `python -m pytest tests/test_window_and_funnel.py -q` → FAIL (`popme.stories` 없음).
- [ ] **Step 2:** 옮기기. `briefing.rss_items`는 `stories.stories`, `stories.other_titles`를 부른다.
- [ ] **Step 3:** `python -m pytest -q` 전부 PASS (Task 1 포함). `grep -nE "def (stories|_same_story|_title_words|_bare_title|_other_titles)" popme/briefing.py` → 없음.
- [ ] **Step 4: 커밋** `같은 소식 묶기를 stories.py로`.

---

### Task 3: `popme/cards.py` — 카드 형식

**Files:** Create `popme/cards.py`; Modify `popme/briefing.py`, `popme/app.py` (`briefing.CATS`·`headlines_from`·`load_payload`·`for_view` → `cards.…`), `popme/ask.py` (`briefing._short` → `cards.short`, `DATE_RE`는 `ask.py`로 옮김); Modify tests `tests/test_briefing_cards.py`, `tests/test_briefing_interests.py` 등 해당 이름을 쓰는 곳.

**Interfaces:**
- Produces: `CATS`, `OLD_CATS`, `VERSION_RE`, `title_problems(title) -> list[str]`, `short(s, n) -> str`, `clean_items(raw, data, tags=()) -> dict`, `headlines_from(items, n=8) -> list`, `load_payload(b) -> dict | None`, `for_view(payload) -> list`. `import json, logging, re`만 (로그 이름이 `popme.cards`가 된다 — 「데이터에 없는 링크 %d개 버림」 경고의 로거 이름만 바뀌고 문구는 같다).
- `briefing`에 남는 것: `fix_titles`(AI 호출) — `cards.title_problems`, `cards.short`를 쓴다. `parse_json`은 `briefing`에 남는다. `today_character_lines`는 `cards.load_payload`를 쓴다.

- [ ] **Step 1:** 테스트를 새 자리로 → `python -m pytest tests/test_briefing_cards.py tests/test_briefing_interests.py -q` → FAIL (`popme.cards` 없음).
- [ ] **Step 2:** 옮기기.
- [ ] **Step 3:** `python -m pytest -q` 전부 PASS. `grep -rnE "briefing\.(CATS|OLD_CATS|_short|clean_items|title_problems|headlines_from|load_payload|for_view|DATE_RE)" popme tests` → 없음.
- [ ] **Step 4: 커밋** `소식 카드 형식을 cards.py로`.

---

### Task 4: `popme/material.py` — 재료 모으기

**Files:** Create `popme/material.py`; Modify `popme/briefing.py`, `popme/app.py`(`events_block`), `popme/ask.py`(`build_data`, `events_block`, 첫 줄 독스트링), `popme/jobs.py`·`popme/social.py`(`window_start`), `popme/accounts.py`(독스트링의 `briefing.build_data` → `material.build_data`); Modify tests (`briefing.build_data` 3곳, `rss_items` 5곳, `talked_about` 1곳, `briefing.discovery` 5곳, `briefing.window_start`·`briefing_start`·`prev_briefing_at`·`_tweet_line`·`fit_added`·`feed_tags`, `jobs.briefing.window_start` → `jobs.material.window_start`), Task 1 테스트의 `material_build_data`를 `material.build_data`로.

**Interfaces:**
- Produces: `events_block(db, cfg) -> tuple[list, str]`, `prev_briefing_at(db) -> str | None`, `window_start(db) -> datetime`, `briefing_start(db) -> datetime`, `late_posts`, `late_lines`, `threads_late`, `quoted_original`, `talked_about`, `fit_added`, `build_data(cfg, db, since_iso, with_events=False, late_since=None) -> str`, `feed_tags(cfg)`, `rss_items(cfg, db, since_iso, new_after=None)`, 도우미 `_local`, `_tweet_line`, `_clip`, `_status`, `_post_lines`, 상수 `BADGE`, `SEARCH_LINES`, `SEARCH_LATE_LINES`, `TALKED_DAYS`, `TALKED_MIN`, `TALKED_LINES`, `ADDED_BUDGET`, `TOTAL_BUDGET` — 모두 이름 그대로.
- `briefing.make_briefing`은 `material.prev_briefing_at`, `material.build_data`, `material.briefing_start`를 부른다. `briefing`에 남는 상수: `RETRY_EFFORT`.

- [ ] **Step 1:** 테스트를 새 자리로 → `python -m pytest tests/test_window_and_funnel.py tests/test_interests.py -q` → FAIL (`popme.material` 없음).
- [ ] **Step 2:** 옮기기. `wc -l popme/briefing.py` → 300 이하.
- [ ] **Step 3:** `python -m pytest -q` 전부 PASS. `grep -rnE "briefing\.(build_data|rss_items|events_block|window_start|briefing_start|prev_briefing_at|talked_about|fit_added|feed_tags|late_|_tweet_line|discovery)" popme tests` → 없음 (legacy 테스트 파일 제외).
- [ ] **Step 4: 커밋** `브리핑·질문 답변 재료 모으기를 material.py로`.

---

### Task 5: 복사본 지우기와 PR

- [ ] **Step 1:** `tests/legacy_briefing.py`와 `tests/test_briefing_same_as_before.py`를 지우기 전에 마지막으로 `python -m pytest tests/test_briefing_same_as_before.py -v` → PASS를 PR 본문용으로 기록.
- [ ] **Step 2:** 두 파일 삭제, `python -m pytest -q` → 496 + (Task 2~4에서 더한 테스트) passed, ruff·check_private 통과. **커밋** `옛 briefing.py 견주기 테스트 지우기 (나눈 뒤 같음 확인 끝)`.
- [ ] **Step 3:** 줄 수(`wc -l popme/briefing.py popme/material.py popme/stories.py popme/cards.py`)와 함께 푸시·PR. 본문 끝 `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
