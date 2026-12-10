# 발굴 경계 정리 (PR2b) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `popme/discovery.py`(612줄)를 `popme/discovery/` 폴더의 common·ledger·pool·checks·view 다섯 파일로 나눈다. 동작은 그대로.

**Architecture:** 옮기기 전에 원래 파일을 `tests/legacy_discovery.py`로 복사하고, 같은 DB 두 벌에서 옛것과 새것을 같은 순서로 돌려 DB 상태와 반환값을 견준다. 옮기기는 한 Task에서 한 번에 (파일과 폴더가 같은 이름이라 함께 있을 수 없다).

**Tech Stack:** Python 3.11, pytest, sqlite

**Spec:** `docs/superpowers/specs/2026-12-09-boundaries-design.md` (「PR2b — 발굴 경계」 절)

## Global Constraints

- 동작 변경 금지: 점수·기준·단계·문구·DB 쓰기 그대로. 함수 본문은 모듈 이름 붙이기와 밑줄 뗀 이름(`now`·`ago`·`week`·`split`) 말고 그대로.
- `discovery/__init__.py`는 독스트링만. 다시 내보내기 금지. 테스트는 새 자리를 patch, 단언은 그대로.
- 같은 폴더 안에서도 모듈째 가져온다 (`from popme.discovery import common` → `common.now()`).
- 기준선 `pytest` 496 passed (main `c11ecbf`). ruff·check_private 통과. 브랜치 `discovery-boundaries`. 커밋 끝 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. 머지까지 내가 한다 (CI·Codex 리뷰 확인 뒤).

## Review Focus

1. 옛것과 새것 견주기에서 갈래 넷(company·global·ko·threads)·실적 후보·정리 추천·AI 판단(추천·비추천·보류)이 모두 한 번 이상 나와야 그 경로가 견줘진다 → Task 1이 먼저 단언.
2. 테스트가 `_now`·`_interest_of`를 바꿔 끼우던 곳이 새 모듈에서 헛돌지 않는가 → Task 2에서 patch 대상이 실제로 읽는 모듈인지 grep.
3. 함수 안 지연 import(`catalog`, `fieldscale`)가 그대로 동작 → 기존 `test_fieldscale.py` 통과.
4. 앱 화면 경로(`app.py` 발굴 탭·장부·정리 추천)는 견주기 테스트가 안 돈다 → 새 인터프리터에서 `import popme.app` 성공과 이름 존재를 grep으로.
5. 브리핑 재료의 발굴 후보 구획(`material`)·실적 후보용 `ledger` → 기존 `test_window_and_funnel.py` 통과.

---

### Task 1: 옛 `discovery.py`와 견주는 테스트

**Files:** Create `tests/legacy_discovery.py` (main `c11ecbf`의 `popme/discovery.py` 그대로, 첫 줄에 `# PR2b 검증용 복사본. 마지막 커밋에서 지운다.`), `tests/test_discovery_same_as_before.py`; Add 이 계획·설계 변경.

**Interfaces:**
- Produces: `NEW` — 새 함수들을 이름으로 담은 `SimpleNamespace` (Task 1에서는 `popme.discovery`의 함수, Task 2에서 새 모듈의 함수로 바꾼다). `run(api, db, cfg) -> dict` — 위 순서를 돌리고 `{"candidates": 표 전체 정렬, "to_review", "account_ledger", "idle", "ledger", "view"}`를 돌려준다.

- [ ] **Step 1:** 테스트 작성 (`tests/test_discovery_stages.py`의 `Maker`·`setup`·`post`·`brief`·`_added` 재사용). DB를 만든 뒤 파일을 복사해 두 벌로. 프로필 확인 흉내: `needs_check`가 준 후보마다 최근 글 몇 개를 넣고 `mark_checked`. `fieldscale`·`catalog`는 둘이 같은 모듈 객체라 한 번만 고정.
```python
def test_scenario_covers_every_path(...):
    out = run(legacy_api, db, cfg)
    kinds = {r["kind"] for r in out["candidates"]}
    assert {"company", "global", "ko", "threads"} <= kinds
    assert any(r["used"] for r in out["candidates"])               # 실적 후보
    assert out["to_review"]                                         # 정리 추천
    assert {r["ai_verdict"] for r in out["candidates"]} >= {"추천", "비추천", "보류"}   # 칸 이름은 db.py 스키마에서 그대로

def test_discovery_same_as_before(...):
    assert run(NEW, db_a, cfg) == run(legacy_api, db_b, cfg)
```
- [ ] **Step 2:** `python -m pytest tests/test_discovery_same_as_before.py -v` → PASS. 잡는지 확인: `popme/discovery.py`의 점수 식 계수 하나, 정리 추천 문구 한 글자를 바꿔 → FAIL, 되돌리기.
- [ ] **Step 3:** `pytest -q` 전부 PASS. **커밋** `발굴 경계 정리 계획과 옛 discovery.py와 견주는 테스트`.

### Task 2: `popme/discovery/` 폴더로 나누기

**Files:** Delete `popme/discovery.py`; Create `popme/discovery/{__init__,common,ledger,pool,checks,view}.py`; Modify `popme/social.py`, `popme/material.py`, `popme/app.py`, `popme/jobs.py`, `popme/accounts.py`, 주석 `popme/db.py`·`popme/fieldscale.py`; Modify tests (`tests/test_discovery_stages.py`, `test_fieldscale.py`, `test_window_and_funnel.py`, `test_briefing_interests.py`, `test_domains.py`, `test_interests.py`, `test_offline.py`, `test_social.py`, `test_taste.py` 중 `discovery.X`를 쓰는 곳), Task 1 테스트의 `NEW`.

**Interfaces:** 설계 표 그대로. 밑줄 뗀 이름: `common.now`, `common.ago`, `common.week`, `common.split`.

- [ ] **Step 1:** 테스트 참조를 새 자리로 → `pytest -q` → FAIL (`popme.discovery.pool` 없음).
- [ ] **Step 2:** 옮기기. 각 파일 import는 실제로 쓰는 것만 (ruff F401).
- [ ] **Step 3:** `pytest -q` 전부 PASS, `ruff check popme tests` 통과. 새 인터프리터에서 `popme.discovery.{common,ledger,pool,checks,view}`, `popme.app`, `popme.social`, `popme.material` 각각 import. `grep -rnE "discovery\.(update|evaluate|settings|ledger|candidates|for_view|_now|_interest_of)\b" popme tests` → 새 경로(`pool.update` 등)만.
- [ ] **Step 4: 커밋** `발굴을 discovery/ 폴더로: common·ledger·pool·checks·view`.

### Task 3: 복사본 지우기, 리뷰, PR, 머지

- [ ] **Step 1:** 견주기 테스트 마지막 실행 결과 기록 → 두 파일 삭제 → `pytest -q`·ruff·check_private → **커밋** `옛 discovery.py 견주기 테스트 지우기`.
- [ ] **Step 2:** 새 리뷰어 검토 → Critical/Important 고침 → 푸시·PR → CI·Codex 리뷰 확인 → 머지.
