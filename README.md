<div align="center">

<img src="popme/defaults/characters/poppy/pet.png" width="88" alt="포피">&nbsp;&nbsp;
<img src="popme/defaults/characters/tori/pet.png" width="88" alt="토리">&nbsp;&nbsp;
<img src="popme/defaults/characters/muk/pet.png" width="88" alt="묵이">

# POPME

**Windows 화면 구석에 사는 데스크톱 브리핑 비서**

내 PC의 로그인된 브라우저로 X·Threads·캘린더를 읽고,<br>
매일 아침 **내가 고른 관심사**의 소식을 브리핑해 주는 캐릭터 위젯

[![Release](https://img.shields.io/github/v/release/Bluewak/popme?label=release)](https://github.com/Bluewak/popme/releases)
[![CI](https://github.com/Bluewak/popme/actions/workflows/ci.yml/badge.svg)](https://github.com/Bluewak/popme/actions/workflows/ci.yml)
![Windows 11](https://img.shields.io/badge/Windows-11-0078D4)
![Python 3.11–3.13](https://img.shields.io/badge/Python-3.11–3.13-3776AB)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[설치](#설치) · [할 수 있는 것](#할-수-있는-것) · [사용](#사용) · [기능 자세히](#기능-자세히) · [꼭 알아둘 점](#꼭-알아둘-점)

</div>

클라우드 에이전트는 로그인이 필요한 SNS를 못 본다는 문제에서 시작했습니다. POPME는 **내 PC에서, 내 세션으로** 읽습니다.
관심사는 AI 코딩·데이터·ML처럼 미리 만든 것을 고르거나, 축구·반도체처럼 직접 만들 수 있습니다.

## 할 수 있는 것

| 기능 | 한 줄 설명 |
|---|---|
| [관심사](#관심사) | 미리 만든 관심사를 고르거나, 아무 분야나 적으면 AI가 사람·기업·매체 묶음을 만들어 줌 |
| [아침 브리핑](#아침-브리핑) | 소식을 카드로. 확인됨·미확인·긴급, 나한테 해당하는지, 할 일까지 |
| [수집](#수집) | X·Threads·RSS·Google 뉴스·유튜브. 브라우저가 받는 JSON을 가로채서 **LLM 토큰 0** |
| [발굴](#발굴) | 볼 만한 새 계정을 추천하고, 안 쓰이는 계정은 정리 추천 |
| [일정](#일정) | 오늘~모레 일정, 30분 전 알림, 장소의 그날 날씨, 말로 일정 추가 |
| [날씨](#날씨) | 지금 있는 곳의 오늘·내일 날씨와 미세먼지 |
| [중요 메일 알림](#중요-메일-알림) | 중요한 메일만 말풍선으로 (보통 1~2분 안) |
| [질문](#질문) | 수집한 자료만 근거로 답변 |
| [캐릭터](#캐릭터) | 표정이 바뀌고, 말을 걸고, 졸고, 쓰다듬으면 반응 |

## 설치

[Releases](https://github.com/Bluewak/popme/releases)에서 `POPME-v*.zip`을 받아 풀고 **`install.bat`을 더블클릭**하세요.

```powershell
# 또는 저장소에서
git clone https://github.com/Bluewak/popme.git
cd popme
.\install.bat
```

> [!NOTE]
> `install.ps1`을 우클릭 → "PowerShell에서 실행"하면 PC의 스크립트 실행 정책에 막혀 창이 바로 닫힐 수 있습니다. `install.bat`은 이번 실행에만 정책을 풀어 줍니다.

> [!WARNING]
> X·Threads·TimeTree를 브라우저 자동화로 읽습니다. 계정 제재 가능성이 0은 아닙니다. 설치 전에 [꼭 알아둘 점](#꼭-알아둘-점)을 읽어 주세요.

### 필요한 것

- Windows 11 (둥근 창 테두리·위치 서비스. Windows 10에서도 대부분 동작)
- Python 3.11~3.13 (없으면 설치 스크립트가 winget으로 3.12를 설치)
- Google Chrome
- 요약·답변용 AI 구독 하나 (별도 API 키 불필요, 설치할 때 설정 창에서 고름 → `config.toml` `[llm] provider`)

| AI | `provider` | 쓰는 것 | 참고 |
|---|---|---|---|
| **Claude** (기본) | `"claude"` | Claude Code의 `claude -p` | PATH에 없으면 VS Code 확장의 claude.exe를 자동으로 찾음 |
| **ChatGPT** | `"codex"` | Codex CLI의 `codex exec` | 설정 창에서 설치(`winget install OpenAI.Codex`)와 `codex login`까지 |
| **Gemini** | `"gemini"` | Gemini CLI의 `gemini -p` | Google AI Pro 구독 또는 무료 한도. 설정 창에서 설치(Node.js + `npm i -g @google/gemini-cli`)와 Google 로그인까지 |

Claude의 추론 강도는 Claude Code 설정을 따르지 않고 `medium`으로 고정됩니다 (`[llm] effort`로 바꿈). 브리핑이 10분을 넘기면 `low`로 한 번 더 시도합니다.

<details>
<summary><b>설치 스크립트가 하는 일</b></summary>

1. Python 3.11~3.13을 찾고(3.12 우선), 없으면 winget으로 3.12 설치. WebView2가 없으면 설치
2. 켜져 있는 POPME를 끄고, 패키지를 `%LOCALAPPDATA%\POPME\venv`에 따로 설치 (PC의 다른 Python과 안 섞이고, 깊은 경로 제한에도 안 걸림)
3. 예전 버전이 앱 폴더에 뒀던 설정·캐릭터·이미지를 `%LOCALAPPDATA%\POPME`로 옮기고, 평문 비밀번호는 Windows 자격 증명 관리자로 옮김
4. **설정 창** → 시작프로그램·바탕화면 바로가기 → POPME 켜기
5. 과정은 `%LOCALAPPDATA%\POPME\install.log`에 남음 (설치가 멈추면 이 파일 확인)

</details>

### 설정 창

설치하면 설정 창이 열립니다. 순서대로 고르면 끝납니다.

준비물 확인 → 브리핑 AI(설치·로그인) → 캘린더 → 메일 알림 → 로그인(전용 Chrome) → **관심사** → 캐릭터 → 브리핑 시각·날씨 → 첫 브리핑 받아 보기

- 고른 값은 `%LOCALAPPDATA%\POPME\config.toml`에 저장됩니다 (주석·다른 설정은 그대로).
- 나중에 바꾸려면 트레이 아이콘(또는 캐릭터) 우클릭 → **설정**. 저장하면 POPME가 다시 켜집니다.
- **로그인** 단계는 사이트별 「로그인 열기」로 전용 Chrome에 직접 로그인하면 저절로 ✓가 켜집니다.

<details>
<summary><b>계정·주소 넣기와 막혔을 때</b></summary>

- 계정·주소는 **평소 브라우저에서 만들고 복사만** 하면 됩니다. 설정 창의 「Apple 페이지 열기」·「구글 캘린더 설정 열기」·「앱 비밀번호 만들기」 뒤 15분 동안, 클립보드가 앱 암호·캘린더 주소 모양일 때만 가져와 채우고 클립보드에서 지웁니다.
- 막히면 **AI한테 해결 요청하기**를 누릅니다. 자주 막히는 곳은 고르면 바로 정해진 답이 나옵니다. 목록에 없는 상황은 적어서 요청하면 고른 AI가 그 단계 안내 안에서만 답합니다 (`popme/setup_data.py` `HELP`).

</details>

### 업데이트

새 버전이 나오면 캐릭터가 알려 주고, 트레이 메뉴에 **새 버전 받기**가 생깁니다. zip을 받아 아무 폴더에나 풀고 `install.bat`을 실행하면 됩니다. 설정·캐릭터는 앱 폴더 밖에 있어서 그대로 이어지고, 예전 폴더는 지워도 됩니다.

### 지우기

`uninstall.bat` 더블클릭 → POPME를 끄고 바로가기·패키지 환경을 지움. 데이터(설정·브리핑 기록·전용 Chrome 로그인·저장한 앱 비밀번호)는 물어보고 지움. 그다음 폴더를 지우면 끝.

## 처음 한 번

설정 창의 **로그인** 단계에서 X, Threads(, TimeTree)에 로그인하고 마지막에 **첫 브리핑 받아 보기**를 누르면 끝입니다. 건너뛰었다면:

1. 트레이 아이콘 우클릭 → **전용 Chrome 열기 (로그인)** → X, Threads(, TimeTree)에 로그인 (평소 Chrome과 별개 프로필)
2. 트레이 우클릭 → **설정** → 관심사 단계에서 관심사 고르기 (나중에 브리핑 탭 태그 줄의 `+`로도 추가)
3. 캐릭터 우클릭 → **지금 수집**

## 사용

| 동작 | 결과 |
|---|---|
| 캐릭터 클릭 | 말풍선 → 한 번 더: 패널(브리핑·일정·발굴·메일·질문) → 한 번 더: 닫기 |
| 끌기 / 좌우로 문지르기 | 이동 / 쓰다듬기 |
| 캐릭터 우클릭 | 브리핑 열기 · 지금 수집 · 숨기기 · 설정 · 종료 |
| 트레이 우클릭 | 위에 더해 보이기 · 브리핑만 다시 만들기 · 전용 Chrome 열기 · 브리핑 폴더 열기 · 버전 |
| 일정 탭 입력 | "금요일 3시 치과" → 승인 카드 → [넣어줘] |

**자동 브리핑**: 설정한 시각(기본 09:00) 이후 앱이 켜져 있고 오늘 브리핑이 없으면 자동으로 수집·브리핑합니다 (`config.toml` `briefing_after`).

**문제가 생겼을 때 보이는 것**

| 상황 | 어떻게 되나 |
|---|---|
| 로그인이 풀림·Chrome이 닫힘·캘린더를 못 읽음 | 화면 위 경고로 뜸. 경고에는 **할 일이 있는 것만** 뜹니다 |
| 빠진 구간·평소와 다른 양 같은 진단 | 브리핑 맨 아래 「수집 상태」에 접혀 있음 |
| 인터넷이 끊겨 있음 | 모으지 않고 기다렸다가 연결되면 그때 모음 (묵은 자료로 브리핑을 만들지 않음) |
| 수집 중에 전용 Chrome 창을 닫음 | 모은 데까지로 브리핑을 만든 뒤 **다시 모으기**를 물어봄 |
| AI가 브리핑을 못 씀 | 이유를 알려 줌. 트레이의 **브리핑만 다시 만들기**로 수집 없이 다시 만들 수 있음 |

## 기능 자세히

### 관심사

- 미리 만든 관심사(AI 코딩·데이터 사이언스·ML 엔지니어링·엔터프라이즈 도입·LLM 앱 등)를 고릅니다.
- 아무 분야나 적으면 AI가 몇 가지를 묻고 그 분야의 사람·기업·매체·뉴스 검색 묶음을 만들어 줍니다.
- 여러 개를 함께 쓸 수 있고, 카드에 관심사 태그가 붙습니다.
- 브리핑은 관심사의 범위에 해당하는 소식을 넣고 **광고·홍보만** 뺍니다.

설계: [docs/INTERESTS-DESIGN.md](docs/INTERESTS-DESIGN.md)

### 아침 브리핑

- 소식을 **카드**로 보여 줍니다. 뉴스 제목처럼 한 줄이고, 누르면 설명·링크가 나옵니다.
- ✓확인됨 / ?미확인 / !긴급, "꼭 볼 것 / 알아두면 좋은 것 / 나머지"로 나누고, 관심사·분류별로 볼 수 있습니다.
- 카드마다 "나한테 해당? · 할 일 · 무료/기한"을 표시합니다. 해당 여부는 설정 창에서 적은 내 요금제·쓰는 도구로 판단합니다.
- 사람 말은 공식 변경내역·저장소와 맞춰 보고, 자료에 없는 링크는 코드가 버립니다.
- 같은 사건을 다룬 여러 기사는 하나로 묶어 넘깁니다.
- `config.toml` `[news] card_tags = true`면 펼친 카드에서 관심사 태그를 직접 고칠 수 있습니다.

### 수집

| 출처 | 어떻게 읽나 |
|---|---|
| X 계정 | 계정 페이지를 30개씩 돌아가며 봄 |
| X 리스트 | `config.toml` `[x] list_url`에 내 X 리스트(비공개 가능)를 넣으면 보는 계정을 하루 30개씩 그 리스트에 넣어 전체 새 글을 한 번에 읽음. 앱이 켜져 있으면 낮에도 4시간마다 리스트만 읽음 (`list_every_hours`) |
| X·Threads 검색과 태그, Threads 계정 | 전용 Chrome으로 읽음 |
| RSS | 공식 릴리스·블로그·전문 매체·GeekNews·HN |
| Google 뉴스 검색 | 관심사의 뉴스 검색 묶음 |
| 유튜브 채널 | 전용 Chrome으로 「동영상」 탭의 새 영상 |

- 수집은 브라우저가 받는 JSON을 가로채는 방식이라 **LLM 토큰 0**입니다.
- 늦게 받은 며칠 전 글도 놓치지 않게 넘깁니다.
- 수집하는 동안 전용 Chrome 창은 내려 둡니다 (`[chrome] minimize_while_collecting`).

### 발굴

관심사별 기준으로 세 가지 경로에서 볼 만한 계정을 추천합니다.

- 아직 안 보는 계정인데 그 글이 브리핑에 여러 날 쓰인 사람
- 직접 고른 계정(핵심·관심사)이 인용·답글하는 사람
- 여러 태그에 반복 등장하고 반응이 큰 한국어 작성자

후보에는 브리핑 AI가 대표글을 보고 내린 판단(추천·비추천·보류)과 이유를 함께 보여 줍니다. 발굴로 추가한 계정은 글만 받고 추천은 하지 않습니다.

추가한 계정은 **장부**(30일 글 수 · 브리핑에 쓰인 횟수)로 봅니다. 글은 많은데 브리핑에 한 번도 안 쓰이면 정리를 추천합니다 (「그대로 두기」 가능).

### 일정

- 오늘/내일/모레, 반복 일정, 공휴일, 바뀐 일정 표시, 30분 전 알림
- **일정 장소의 그날 날씨**
- "금요일 3시 치과" 부탁 → 승인 카드 → 캘린더에 추가

| 캘린더 | 연결 방법 | 읽기·쓰기 |
|---|---|---|
| **TimeTree** | 전용 Chrome 로그인 | 읽기·쓰기 |
| **아이폰 기본 캘린더(iCloud)** | Apple 계정 + 앱 암호 | 읽기 전용 |
| **구글·네이버·아웃룩 등** | ICS 주소 | 읽기 전용 |

설정법: [docs/CALENDAR.md](docs/CALENDAR.md)

### 날씨

- 말풍선과 브리핑 탭 위에 지금 있는 곳의 오늘·내일 날씨와 미세먼지를 보여 줍니다.
- 캐릭터가 비·눈·더위·추위·일교차·미세먼지를 하루 한 번 알려 줍니다.
- 위치는 Windows 위치 서비스로 찾고, 끄면 `[weather]`에 적은 지역을 씁니다.

### 중요 메일 알림

- 메일함(IMAP)을 읽기 전용으로 지켜보다가 중요한 메일만 말풍선으로 알립니다 (보통 1~2분 안).
- 아침 브리핑에 "밤사이 중요 메일"이 들어갑니다.
- 규칙(중요 발신자·키워드·무시)으로 먼저 가르고, 못 정한 것만 AI가 판단합니다.
- `quiet_hours`를 정하면 그 시간엔 말풍선 없이 배지만 뜹니다.
- Gmail·네이버·다음·카카오 주소는 서버를 알아서 채우고, 회사·학교 메일은 서버를 추측해 줍니다.
- 프로모션·소셜 탭 거르기와 '중요' 표시는 Gmail에서만 됩니다.

설정법: [docs/MAIL.md](docs/MAIL.md)

### 질문

- 수집한 자료만 근거로 답변합니다.
- 질문에서 검색어와 기간을 뽑아 지난 글·RSS·브리핑·일정 전체 기록에서 찾습니다.
- 근거 링크와 확인됨/미확인을 함께 보여 줍니다.

### 캐릭터

표정이 바뀌고, 말을 걸고, 졸고, 쓰다듬으면 반응합니다. 말투·대사·이미지는 [바꿀 수 있습니다](docs/CHARACTER.md).

기본 캐릭터(포피·토리·묵이)는 설정 창의 **캐릭터** 단계에서 고르기만 하면 됩니다 (그림도 각자 따로 있음). 내 캐릭터를 만들려면:

1. **이미지**: `%LOCALAPPDATA%\POPME\assets` 폴더에 `pet.png`를 넣습니다 (상황별 `pet_busy` `pet_happy` `pet_sleepy` `pet_alert`는 선택). 배경이 투명한 정사각형이 가장 예쁩니다
2. **이름·말투·대사**: 설정 창의 **캐릭터** 단계에서 **+ 새로 만들기**를 고르면 AI가 대사를 써 줍니다. 직접 고치려면 `popme\defaults\character.example.toml`을 `%LOCALAPPDATA%\POPME\character.toml`로 복사해 메모장으로 고칩니다. 앱 폴더의 기본 파일은 직접 고치지 마세요 (업데이트하면 원래대로 돌아감)
3. 캐릭터 우클릭 → 종료 → 다시 실행. 말투가 그대로면 트레이 우클릭 → **설정**에서 새 캐릭터를 고르고 저장

바탕화면·트레이 아이콘은 켜질 때 새 이미지로 바뀌고, AI가 만드는 '오늘의 멘트'는 다음 브리핑부터 새 말투를 따릅니다. 흰 배경 따기, 대사 칸 설명 등 자세한 방법은 [docs/CHARACTER.md](docs/CHARACTER.md).

## 설정 파일

| 파일 | 내용 | 저장소 |
|---|---|---|
| `%LOCALAPPDATA%\POPME\config.toml` | 고른 관심사, 직접 더한 계정·태그·RSS, 캘린더·메일·날씨·브리핑 시각 | 제외 (기본값: `popme/defaults/config.example.toml`) |
| `%LOCALAPPDATA%\POPME\profiles\custom-*.toml` | 직접 만든 관심사 (이름·범위 `about`·사람·기업·매체·뉴스 검색) | 제외 (미리 만든 관심사: `popme/profiles/`, 출처: `popme/feeds.toml`) |
| `%LOCALAPPDATA%\POPME\character*.toml` | 내 캐릭터 이름·말투·대사·행동 | 제외 (기본 캐릭터: `popme/defaults/`) |
| `%LOCALAPPDATA%\POPME\assets` | 내 캐릭터 이미지 | 제외 |
| `%LOCALAPPDATA%\POPME` | DB, 브리핑 Markdown, 로그, 전용 Chrome 프로필, 파서 디버깅용 원본 응답 | 제외 |
| Windows 자격 증명 관리자 `POPME/…` | 메일·캘린더 앱 비밀번호 | 제외 |

## 꼭 알아둘 점

### 계정 위험

X·Threads·TimeTree를 브라우저 자동화로 읽습니다. 사람 속도로 읽기만 하도록 만들었지만, 각 서비스 약관상 자동화는 제한될 수 있고 계정 제재 가능성이 0은 아닙니다. 본인 책임으로 쓰세요.

### 잘 깨지는 부분

서비스들이 내부 API를 자주 바꿉니다. 수집이 0개가 되면 `%LOCALAPPDATA%\POPME\raw\`의 원본 응답을 보고 `popme/collectors/*.py` 파서를 고치세요 (X는 이름이 아니라 내용으로 트윗을 찾게 해 둠).

### 보내는 데이터

| 무엇을 | 어디로 | 끄려면 |
|---|---|---|
| 요약·해석할 자료 | 고른 AI (Claude·ChatGPT·Gemini, 내 구독) | — |
| 현재 위치·일정 장소 (약 1km로 반올림한 좌표) | OpenStreetMap Nominatim(지명), Open-Meteo(날씨) | `config.toml` `[weather] use_windows_location = false` |
| 최신 버전 번호 확인 (하루 한 번) | GitHub | `[update] check = false` |

### 메일 (켰을 때만)

- 메일은 내 PC가 메일 서버에서 직접 받습니다.
- 규칙으로 못 정한 메일의 보낸사람·제목·본문 앞 300자만 고른 AI로 보냅니다 (`[mail] ai = false`면 안 보냄).
- 앱 비밀번호는 Windows 자격 증명 관리자에 저장됩니다 (`config.toml`에 넣어도 켤 때 옮기고 그 칸을 비웁니다).
- 자격 증명 관리자를 쓸 수 없는 PC에서는 `config.toml`에 평문으로 남습니다.

### 프롬프트 인젝션 대비

수집한 글을 요약하는 단계에는 도구 권한이 없습니다.

- Claude: `claude -p --tools ""`
- Codex: 셸·코드 실행·브라우저 등 도구를 전부 끄고 빈 폴더·읽기 전용으로 실행
- Gemini: 빈 폴더 설정으로 내장 도구·MCP·확장을 전부 끄고 실행

일정 추가처럼 쓰기 동작은 사용자가 승인 카드를 눌러야만 실행됩니다.

## 개발

**테스트**

```powershell
python -m pip install --require-hashes -r requirements.lock
python -m pip install pytest
python -m pytest -q tests
```

**패키지**

- `requirements.txt`는 받아 주는 범위, `requirements.lock`은 실제로 깔리는 버전·hash입니다.
- 범위를 바꾸면 `requirements.txt` 맨 위의 명령으로 잠금 파일을 다시 만듭니다.
- CI가 받아 주는 Python(3.11~3.13) 전부와 실제 설치(`.github/e2e/install_test.ps1`)를 시험하고, `Audit`이 잠금 파일 취약점을 매주 검사합니다.

**개인 정보 지킴이**

개인 파일은 앱 폴더 밖(`%LOCALAPPDATA%\POPME`)에 있고 그래도 실수로 섞이지 않게 두 단계로 검사합니다 (`tools/check_private.py`).

- 커밋 직전(pre-commit 훅): `python tools/check_private.py --install`로 한 번 설치
- 푸시마다(GitHub Actions `CI`): 같은 검사 + 테스트 + 문법 검사
- 막는 것: 개인 설정·캐릭터 파일, 이미지·DB·로그·zip, 개인 이메일, 개인 단어(목록은 공개하지 않음 — 로컬 `.private-words.txt` / Secret `PRIVATE_WORDS`)

**배포**

`popme/__init__.py`의 `__version__`을 올려 main에 머지 → `git tag vX.Y.Z` → `git push origin vX.Y.Z` 하면 Actions `Release`가 검사·테스트·취약점 검사·설치 시험을 통과했을 때만 zip과 SHA256을 Releases에 올립니다.

**디버깅**

- `python -m popme run-once`: 위젯 없이 수집+브리핑 1회
- 로그: `%LOCALAPPDATA%\POPME\popme.log`

## 라이선스·출처

- 폰트: [주아체](https://fonts.google.com/specimen/Jua) (SIL Open Font License, `popme/ui/fonts/Jua-OFL.txt`)
- 날씨: [Open-Meteo](https://open-meteo.com/) · 지명: [OpenStreetMap Nominatim](https://nominatim.org/) (© OpenStreetMap contributors)
- 코드: [MIT License](LICENSE)
