# 모듈 경계 정리 설계 (2026-12-09)

## 왜
기능을 고칠 때 한 가지 지식이 여러 파일에 흩어져 있어서 같이 고칠 곳을 찾기 어렵다. 9월 이후 커밋 기록에서
`setup_window.py`(36), `briefing.py`(35), `jobs.py`(35), `app.py`(28)가 가장 자주 바뀌었고,
`jobs.py`는 `collectors/x.py`와 11번, `briefing.py`와 13번 같은 커밋에 바뀌었다.
목표는 「무엇이 어디 있는지」가 파일 이름만 보고 보이게 나누는 것이다.

## 목표
- 파일 하나가 한 가지 이유로만 바뀌게 나눈다.
- 같은 일을 하는 코드는 한 벌만 둔다 (X·Threads 페이지 읽기 루프 3벌 → 1벌).
- 옛 이름을 다시 내보내는 호환 import를 없앤다.

## 하지 않는 것
- 동작 변경. 수집 순서·시간 간격·문구·DB 구조·설정 키·화면 HTML은 그대로 둔다.
- 줄 수 줄이기를 목표로 삼는 것. 예상 변화는 −200~400줄(약 3~5%)이고, 결과일 뿐이다.
- 기능 삭제 (사용자가 B안을 고르지 않았다).

## 실패로 보는 것 (기술적으로 돌아가도)
- 억지 공통화: X와 Threads 발굴은 알고리즘이 다르다(X = 인용·답글 관계, Threads = 검색·태그 등장 + 좋아요).
  둘을 한 기반 클래스에 끼워 맞추지 않는다. 같은 것(후보 프로필 확인, 페이지 읽기 루프)만 합친다.
- 옮긴 뒤 옛 자리에 다시 내보내기를 남기는 것. 테스트도 새 자리를 보게 같은 PR에서 고친다.
- 옮기기와 동작 변경을 한 PR에 섞는 것.

## 제약
- 기준선: `pytest` 476개 통과 (2026-12-09 main `ccec883`). PR마다 전부 통과해야 한다.
- 테스트가 `monkeypatch.setattr(jobs.x, …)`, `jobs.briefing`, `j._run` 등 모듈 속성을 직접 바꿔 끼운다.
  옮기면 이 테스트를 새 자리로 고친다. 테스트가 확인하는 동작(단언)은 바꾸지 않는다.
- 공개 저장소: 커밋 전에 `tools/check_private.py`를 돌린다.
- Windows Python으로 파일을 쓰면 CRLF가 된다 — `newline=""`로 쓰고 diff 줄 수를 확인한다.
- PR은 차례로: 앞 PR이 머지된 뒤 다음 PR을 main에서 딴다. 머지 전에 리뷰 댓글(Codex 봇)을 확인한다.

## 접근 (사용자가 A를 골랐다)
- **A. 경계 정리 (선택)**: 동작을 그대로 두고 파일 경계만 다시 긋는다. 줄 수는 거의 같고 큰 파일이 400줄 안팎이 된다.
- B. 기능 덜어내기: 줄 수를 크게 줄이는 유일한 길이지만 무엇을 지울지는 사용자가 정해야 해서 이번엔 하지 않는다.
- C. A 다음 B: A가 끝난 뒤 다시 고를 수 있다.

## 단계
세 PR로 나눈다. PR1은 이 문서에서 자세히 정하고, PR2·PR3은 경계만 정해 두고 시작할 때 이 문서에 자세한 설계를 덧붙인다
(PR1을 하면서 배운 것이 반영되게).

### PR1 — 수집 경계 (jobs·collectors)
지금 `jobs.py`(504줄)가 스케줄, 실행 순서, 실패 문구 만들기, 캘린더 출처 고르기, X·Threads 수집 절차, 발굴 후보 확인을
모두 갖고 있다. 다음처럼 나눈다.

| 새 자리 | 옮겨 오는 것 | 출처 |
|---|---|---|
| `popme/failures.py` (수집·브리핑 실패를 사람 말로) | `online`, `NET_HOSTS`, `missed`, `chrome_closed`, `why`, `OFFLINE`, `CHROME_CLOSED`, `Jobs._fail`의 문구 만들기 → `describe(what, e, cfg, closed)` (`closed` 리스트에 Chrome 닫힘을 기록) | jobs |
| `popme/calendars.py` (일정 출처 하나 고르고 동기화) | `calendar_source`, `_collect_calendar_x`의 일정 부분 → `sync(cfg, db, ctx, progress, warnings, fail)`; 일정 장소 날씨 갱신(`event_weather.refresh`) 포함 | jobs |
| `popme/social.py` (SNS 수집 단계: 볼 계정 고르기 → 수집 → 발굴) | `Saver`, `_collect_calendar_x`의 X 부분 → `collect_x`, `_sync_x_list` → `sync_x_list`, `_collect_threads` → `collect_threads`, `_check_candidates` → `check_candidates` (`{"x": x, "threads": threads}` 표로 수집기 고르기), `_calibrate`, `_run_list`의 리스트 읽기 부분 → `read_x_list` | jobs |
| `popme/collectors/__init__.py` | 페이지 읽기 루프 `browse(...)`: 응답 가로채기 → 열기 → 로그인 막힘 확인 → 멈출 때까지 스크롤 → 리스너 떼기. `x._visit`, `x._visit_list`, `threads._visit`이 이걸 쓴다. 쓰이지 않는 `SECTION` 삭제 (주석이 말하는 `tests/test_via.py`는 없다) | x, threads |
| `popme/funnel.py` | `VIA_GROUP`의 문자열 접두어를 `collectors`의 `VIA_*` 상수로 | funnel |

남는 `jobs.py`: `Jobs`(상태·자물쇠·`_run` 실행 순서·`run_full`·`morning_tick`·`list_tick`·`morning_loop`),
전용 Chrome 붙이기(`_browser_collect`, `_with_browser`, `_minimizing`, `BANNER_JS`). 예상 250줄 안팎.

`_browser_collect`의 스레드 구성은 그대로다: X 스레드(일정 → X), Threads 스레드, 유튜브 스레드.
X 스레드는 `calendars.sync` 다음 `social.collect_x`를 부른다 (TimeTree가 같은 Chrome 연결을 쓰므로 순서도 그대로).

`browse`가 맡지 않는 것: 응답을 어떻게 푸는지(X는 GraphQL을 차례로 풀고 리스트는 타임라인 시각도 모은다,
Threads는 HTML 안 JSON도 읽는다), 스크롤 방법(X 리스트는 `scrollBy`, 나머지는 `mouse.wheel`), 기다리는 시간 범위.
이것들은 호출하는 쪽이 넘긴다. 기다리는 시간 범위와 스크롤 거리 숫자는 지금 값 그대로 넘긴다.

`app.py`는 `from popme.jobs import CHROME_CLOSED, Jobs, calendar_source`를
`failures.CHROME_CLOSED`, `calendars.source`로 바꿔 가져온다.

`_collect_youtube`는 `jobs.py`에 남긴다 (만든 사람 판단): 유튜브는 SNS가 아니라 출처 글(`items`)이고, 하는 일이
「Chrome 스레드 하나 붙여 `youtube.collect` 부르기」라서 스레드 구성을 가진 `_browser_collect` 옆이 맞다.

TimeTree는 `browse`에 넣지 않는다 (만든 사람 판단): 응답을 가로채지만 스크롤해서 멈추는 루프가 없어 모양이 다르고,
X보다 먼저 같은 Chrome 연결을 쓰는 단계라 이번 PR의 위험을 넓히지 않는다.

**PR1 확인 방법**
1. 옮기기 전에 main에서 `browse`가 대신할 세 루프(`x._visit`, `x._visit_list`, `threads._visit`)의 특성 테스트를 먼저 만든다:
   가짜 page 객체(응답 넣기·URL·스크롤 기록, `random`은 고정)로 「언제 멈추나, 로그인 막힘이면 NeedLogin, 받은 글과 via,
   dump_raw 호출, visited·answered」를 기록한다. 이 테스트가 옮긴 뒤에도 그대로 통과해야 한다.
   실제 수집으로 견주는 방법은 쓰지 않는다: 연달아 두 번 돌리면 `since`·중복 제거 때문에 양이 원래 다르고,
   실제 DB·X 리스트·돌아가며 볼 계정 순서를 바꾼다.
2. `pytest` 전부 통과 (옮긴 테스트는 같은 단언을 새 자리에서).
3. `grep`으로 옛 이름(`jobs.why`, `jobs.calendar_source`, `Jobs._fail` 등)이 남지 않았는지.
4. 머지 뒤 첫 아침 브리핑의 「수집 상태」와 경로별 받은 글 수(`funnel`)를 지난 7일과 견준다. 머지를 막는 조건은 아니다.

### PR2 — 브리핑과 글 조회 경계 (경계만, 시작할 때 자세히)
- `briefing.py`(800줄)를 셋으로: 재료 모으기(`build_data`, `rss_items`, `late_posts`, `talked_about`, `fit_added`, `window_start` 등),
  같은 사건 묶기·제목 다듬기(`stories`, `_same_story`, `clean_items`, `fix_titles`, `title_problems`),
  브리핑 만들기와 표시(`make_briefing`, `to_markdown`, `for_view`, `split_headlines` 등).
- `briefing`과 `discovery`가 `tweets`·`sightings` 표를 각자 SQL로 읽는 부분 중 같은 조회는 한곳으로 모은다.
  모든 SQL을 `db.py`로 옮기지는 않는다 (`DB`가 거대해진다). 시작할 때 겹치는 조회 목록부터 만든다.
- `ask.py`가 `briefing`을 통째로 가져오는 대신 필요한 쪽만 가져온다.

#### PR2 자세한 설계 (2026-12-09, PR1 머지 뒤)
`briefing.py`(800줄)는 네 가지 일을 한다. 함수가 서로 부르는 관계와 바깥 사용처를 따라 넷으로 나눈다.

| 새 자리 | 하는 일 | 옮겨 오는 것 | 바깥 사용처 |
|---|---|---|---|
| `popme/material.py` (약 360줄) | DB에서 브리핑·질문 답변 재료 모으기 | `events_block`, `prev_briefing_at`, `window_start`, `briefing_start`, `late_posts`, `late_lines`, `threads_late`, `quoted_original`, `talked_about`, `fit_added`, `build_data`, `feed_tags`, `rss_items`, 도우미(`_local`, `_tweet_line`, `_clip`, `_status`, `_post_lines`), 상수(`BADGE`, `SEARCH_*`, `TALKED_*`, `ADDED_BUDGET`, `TOTAL_BUDGET`) | app, ask, jobs, social |
| `popme/stories.py` (약 75줄) | 같은 소식 묶기 (RSS 글 제목으로) | `stories`, `_same_story`, `_title_words`, `_bare_title`, `_other_titles`, 상수(`_WORD`, `STORY_STOP`, `_JOSA`, `EN_STOP`, `_DATEISH`, `OTHER_TITLES`) | material |
| `popme/cards.py` (약 110줄) | 소식 카드 형식: 8칸, AI가 준 카드 검사·정리, 저장된 카드 보여 주기 | `CATS`, `OLD_CATS`, `VERSION_RE`, `title_problems`, `_short` → `short`, `clean_items`, `headlines_from`, `load_payload`, `for_view` | app, ask, briefing |
| `popme/briefing.py` (약 250줄로 줄어듦) | AI에게 브리핑 쓰게 하기와 마크다운 | 프롬프트(`SYSTEM`, `TITLE_RULES`, `BRIEFING_RULES`, `TITLE_FIX`), `interests_for_brief`, `rules_for`, `_fill`, `parse_json`, `fix_titles`, `make_briefing`, `to_markdown`, `GROUPS`, `split_headlines`, `pop_section`, `today_character_lines`, `strip_schedule`, `RETRY_EFFORT` | jobs, app, ask |

- `DATE_RE`는 `briefing`에서 쓰이지 않고 `ask`만 쓴다 → `ask.py`로.
- `ask.py` 첫 줄 독스트링의 「briefing 모듈 이름으로 부른다 — 테스트가 briefing.build_data를 바꿔 끼운다」는 `material`로 고친다.
- `make_briefing`은 `material.build_data`, `cards.clean_items` 등을 모듈 이름으로 부른다. 테스트가 `briefing.build_data` 등을
  바꿔 끼우던 곳은 `material.build_data` 등으로 고친다 (`build_data` 3곳, `rss_items` 5곳, `talked_about`·`clean_items`·`to_markdown`·`fix_titles`·`rules_for`·`_fill` 각 1곳).
- 의존 방향: `material` → `stories`, `briefing` → `material`·`cards`. `cards`와 `stories`는 다른 브리핑 모듈을 가져오지 않는다.

**SQL 모으기는 이번 PR에서 뺀다.** 겹치는 조회를 세어 보니 모듈 사이에 겹치는 것은 거의 없었다.
`briefing`과 `discovery` 사이에 같은 조회는 없다. 같은 모듈 안 중복(글 id로 찾기 2곳, 작성자 마지막 글 시각 2곳)과
`briefings.items` 읽기(`discovery` 2곳·`funnel` 2곳·`search` 1곳, 조건이 다 다름)뿐이라 `db.py`로 옮겨도 경계가 더 또렷해지지 않는다.

**PR2 확인 방법**
1. 옮기기 전에 main에서 `make_briefing`의 동작 고정 테스트를 만든다: 가짜 `llm.ask`가 받은 프롬프트 전문(재료 포함)과 저장된 마크다운·카드 JSON을
   기록해, 옮긴 뒤 글자 하나까지 같은지 본다. 재료는 임시 DB에 X·Threads·RSS·일정·늦은 글·발굴 후보를 조금씩 넣어 모든 구획이 나오게 한다.
2. `pytest` 전부 통과, 옛 이름(`briefing.build_data`, `briefing.rss_items`, `briefing.stories`, `briefing.clean_items`, `briefing.for_view`,
   `briefing._short`, `briefing.DATE_RE` 등)이 남지 않았는지 `grep`.
3. 머지 뒤 첫 아침 브리핑이 평소처럼 만들어졌는지 (카드 수·「수집 상태」) 본다.

### PR2b — 발굴 경계 (2026-12-10, 사용자가 A안 선택)
`discovery.py`(612줄)는 후보 모으기·단계 판정·브리핑 장부·탭 표시가 섞여 있다. `popme/discovery/` 폴더로 나눈다
(`discovery.py`와 `discovery/`는 함께 있을 수 없어 한 번에 옮긴다). 폴더의 `__init__.py`는 설명(지금 모듈 독스트링)과 하위 모듈 import만 둔다 — 부르는 쪽이 `discovery.pool.update`처럼 쓰려면 하위 모듈이 불려 있어야 해서 (구현 때 정함). 이름은 다시 내보내지 않는다.

| 파일 | 하는 일 | 옮겨 오는 것 |
|---|---|---|
| `discovery/common.py` | 설정·갈래·시간 도우미 | `DEFAULTS`, `KIND_LABEL`, `settings`, `kind_of`, `_now`→`now`, `_ago`→`ago`, `_week`→`week`, `_split`→`split` (다른 파일이 쓰므로 밑줄을 뗀다) |
| `discovery/ledger.py` | 브리핑 장부와 추천 이유 기억 | `X_POST`, `TH_POST`, `ledger`, `_posts30`, `account_ledger`, `idle`, `added`, `CARD_TITLE`, `VERDICTS`, `verdict_of`, `remember_verdicts`, `backfill_verdicts` |
| `discovery/pool.py` | 0단계 후보 모으기 (X·Threads·실적) | `BROAD_TAGS`, `growth`, `_drop_stale`, `_interest_of`, `_proof`, `_proof_reason`, `update`, `_recommended`, `update_threads` |
| `discovery/checks.py` | 1·2단계 판정과 승인 계정 점검 | `EXEMPT`, `TOPIC`, `consistency`, `_judge`, `evaluate`, `needs_check`, `review`, `to_review` |
| `discovery/view.py` | 발굴 탭·브리핑에 보일 후보 | `_count`, `tags`, `for_view`, `candidates` |

- 의존 방향: `common` ← `ledger` ← `pool`·`checks`. `view`는 다른 발굴 파일을 가져오지 않는다. 같은 폴더 안에서도 `from popme.discovery import common` 처럼 모듈째 가져와 `common.now()`로 부른다 (테스트가 모듈 속성을 바꿔 끼울 수 있게).
- 함수 안 지연 import(`catalog`, `fieldscale`)는 그대로 둔다.
- 부르는 쪽: `social`(pool·checks), `material`(common·ledger·view), `app`(common·checks·ledger·view), `jobs`·`accounts`(ledger). `db.py`·`fieldscale.py` 주석의 `discovery.X`도 새 이름으로.

**PR2b 확인 방법**: PR2와 같다. 원래 `discovery.py`를 `tests/legacy_discovery.py`로 복사하고, 같은 DB를 둘로 복사해 옛것과 새것으로 같은 순서(`update` → `update_threads` → `evaluate` → `needs_check` → 프로필 확인 흉내 → `evaluate` → `review` → `remember_verdicts` → `backfill_verdicts`)를 돌린 뒤 `candidates` 표 전체, `to_review`, `account_ledger`, `idle`, `ledger`, `for_view(candidates)` 결과가 같은지 본다. 갈래(company·global·ko·threads)·실적 후보·정리 추천·추천 이유가 모두 한 번 이상 나오게 데이터를 넣는다. 확인 뒤 복사본은 지운다.

### PR3 자세한 설계 (2026-12-10)
`setup_window.py`(807줄)는 확인 로직·설정 쓰기·창이 한 파일에 있고, `app.py`(839줄)는 캐릭터·창·알림·데이터 연결이 한 클래스(`Api`)에 있다.
둘은 사정이 달라 다르게 나눈다.

**설정 창: 파일 셋으로**

| 새 자리 | 하는 일 | 옮겨 오는 것 |
|---|---|---|
| `popme/setup_checks.py` | 연결 확인 (화면 없이 돌 수 있는 것) | 메일(`host_from_mx`, `guess_mail_host`, `saved_mail_password`, `_mail_login_error`, `check_mail`), 캘린더(`check_ics`, `check_caldav`), AI(`_llm_cfg`, `ai_status`, `ai_test`, `_console`, `open_ai_setup`, `ask_help`, `_plain`, `HELP_TURNS`), 로그인(`_chrome_port`, `login_status`, `open_login`, `chrome_found`), 지명(`geocode_place`) |
| `popme/setup_config.py` | 지금 값 읽기 · 고른 값 검사 · config.toml 쓰기 | `current`, `characters`, `image_uri`, `saved_password`, `charmaker_tones`, `mail_supported`, `_check_url`→`check_url` (값 검사가 쓰고 연결 확인도 쓴다 — setup_checks → setup_config 한 방향이 되게, 구현 때 옮김), `interest_choices`, `validate`, `validate_interests`, `taste_of`, `apply_interests`, `save_interest_choices`, `apply`, `write`, `request_first_briefing` |
| `popme/setup_window.py` | 창과 명령줄 | `Api`(JS 연결), `main`, `UI`, `python -m popme.setup_window check-ics …` 등 명령 (AI 안내가 이 명령을 쓰므로 자리 그대로) |

- 옛 이름 다시 내보내기(`base_text`, `set_value`, `setup_data`의 표들, `_clipboard`, `take_clipboard` — `# noqa: F401 (예전 이름)`)를 없앤다. 테스트는 `tomledit`·`setup_data`·`winclip`을 직접 본다.

**캐릭터 위젯: 순수한 판단만 뺀다**
`Api`의 메서드 대부분은 창·트레이·캐릭터 창·스레드 상태(`self._pet`, `self._mode`, `self._tray` 등)를 함께 만진다. 이것을 클래스 여럿으로
나누면 서로의 상태를 `self.app._x`로 다시 부르게 되어 결합은 그대로이고 코드만 늘어난다. 그래서 상태 없이 계산만 하는 부분을 빼낸다.
- `popme/chatter.py`: 잡담 고르기 — 지금 `_chatter`가 DB·날씨·일정·헤드라인을 보고 만드는 (대사 종류, 가중치, 값) 목록을 순수 함수
  `options(db, cfg, char, said_today, now, headlines) -> (후보 목록, 오늘 멘트)` 로. `Api._chatter`는 이 목록에서 하나 뽑아 말하는 것만 남는다.
- 표정 고르기는 빼지 않았다 (구현 때 정함): 행동 루프 안 지역 상태 여덟 개와 얽힌 15줄이라 고정 테스트 없이 빼면 오히려 위험하다.
- 나머지(창 위치·모드, 알림, 시작 배선)는 `app.py`에 둔다. 창·트레이 없이는 시험할 수 없는 코드라 옮겨도 검증이 안 되고, 얻는 것도 없다.

**PR3 확인 방법**
1. 설정 창: 옮긴 함수의 본문이 원래와 같은지 AST로 대조하는 스크립트를 PR에 남기지 않고 돌려 결과를 PR 본문에 적는다 (기존 `tests/test_setup_window.py` 등 설정 창 테스트 334줄도 통과).
2. 캐릭터: 빼내기 전에 지금 `Api._chatter`·행동 루프의 고르기를 고정하는 테스트를 먼저 만든다 — 가짜 DB·날씨·시각으로 `random.choices`에 넘어간
   목록과 고른 표정을 기록해, 빼낸 뒤에도 같은지 본다.

### PR3 — 화면 경계 (처음 정한 경계)
- `app.py`의 `Api`(약 600줄)에서 캐릭터 행동·말풍선 루프(`_behavior_loop`, `_chatter`, `_say` 등)와
  알림(`_alert`, `_alert_loop`, `_update_loop`)을 떼어 낸다. `Api`는 화면 JS와 이어 주는 얇은 층으로 남긴다.
- `setup_window.py`의 확인 로직(`check_mail`, `check_ics`, `check_caldav`, `ai_status`, `ai_test`, `login_status`,
  `guess_mail_host` 등)을 화면 밖 모듈로 옮기고, 옛 이름 다시 내보내기(`# noqa: F401 (예전 이름)`)를 없앤다.

## 만드는 사람에게 맡기는 것
- 새 모듈 안 함수 순서, 독스트링 문구, 작은 도우미 함수 이름.
- `browse`의 정확한 인자 모양 (위 「맡지 않는 것」을 호출하는 쪽이 넘길 수만 있으면 된다).
- PR1을 커밋 몇 개로 나눌지 (모듈 하나 옮기기 = 커밋 하나를 권한다).
