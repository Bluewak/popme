"""설정 창이 config.toml을 고치는 부분 (popme/setup_window.py) — 주석·다른 설정은 그대로, 고른 값만 바뀐다."""
import tomllib
from pathlib import Path

import pytest

from popme import setup_checks, setup_config, setup_data, tomledit, winclip

EXAMPLE = (Path(__file__).resolve().parent.parent / "popme/defaults/config.example.toml").read_text(encoding="utf-8")


def choices(**kw):
    base = {"provider": "claude", "plan": "Claude Pro", "tools": "Claude Code", "briefing_after": "09:00",
            "source": "timetree", "ics": [], "holidays": True, "use_windows_location": True,
            "character": "character.toml", "mail": None}
    return setup_config.validate({**base, **kw})


def test_same_choices_change_nothing():
    assert setup_config.apply(EXAMPLE, choices()) == EXAMPLE


def test_gemini_and_ics():
    rows = [{"name": "내 캘린더", "url": "https://calendar.google.com/calendar/ical/a%40b/private-x/basic.ics"},
            {"name": "", "url": "webcal://p01-caldav.icloud.com/published/2/abc#frag"}]
    out = setup_config.apply(EXAMPLE, choices(provider="gemini", plan="Google AI Pro", tools="Gemini", source="ics", ics=rows,
                                    holidays=False, briefing_after="08:30"))
    cfg = tomllib.loads(out)
    assert cfg["llm"]["provider"] == "gemini"
    assert cfg["user"] == {"plan": "Google AI Pro", "tools": "Gemini"}
    assert cfg["schedule"]["briefing_after"] == "08:30"
    assert cfg["calendar"]["source"] == "ics" and cfg["calendar"]["holidays"] is False
    assert cfg["calendar"]["ics"][1] == {"name": "캘린더 2", "url": rows[1]["url"]}  # 이름 없으면 번호, URL 속 #은 주석이 아님
    # 다른 설정·주석은 그대로
    assert cfg["x"]["accounts"] == tomllib.loads(EXAMPLE)["x"]["accounts"]
    assert "# 소식 출처 — 고른 관심사" in out
    assert 'provider = "gemini"   # 브리핑 쓸 AI' in out  # 오른쪽 주석 칸 유지
    # 다시 열어 같은 값으로 저장하면 그대로
    assert setup_config.apply(out, choices(provider="gemini", plan="Google AI Pro", tools="Gemini", source="ics", ics=rows,
                                 holidays=False, briefing_after="08:30")) == out


def test_replaces_existing_ics_array():
    text = '[calendar]\nsource = "ics"\nics = [\n  { name = "옛것", url = "https://a/x.ics" },  # 주석 ]\n]\nholidays = true\n'
    out = setup_config.apply(text, choices(source="ics", ics=[{"name": "새것", "url": "https://b/y.ics"}]))
    cfg = tomllib.loads(out)
    assert cfg["calendar"]["ics"] == [{"name": "새것", "url": "https://b/y.ics"}]
    assert "옛것" not in out


def test_missing_sections_are_created():
    text = '[user]\nplan = "x"\n\n[timetree]\nurl = "https://timetreeapp.com/calendars"\n\n[weather]\nname = "서울"\nlat = 37.57\nlon = 126.98\n'
    out = setup_config.apply(text, choices(provider="codex", weather={"name": "부산", "lat": 35.18, "lon": 129.08}))
    cfg = tomllib.loads(out)
    assert cfg["calendar"]["source"] == "timetree"
    assert out.index("[calendar]") < out.index("[timetree]")  # 새 표는 관련 표 앞에
    assert cfg["llm"]["provider"] == "codex"
    assert cfg["weather"] == {"name": "부산", "lat": 35.18, "lon": 129.08, "use_windows_location": True}


def test_mail_password_kept_when_blank(monkeypatch):
    monkeypatch.setattr(setup_config, "mail_supported", lambda: True)
    monkeypatch.setattr(setup_config, "current", lambda: {"mail": {"has_password": True, "user": "me@example.com", "host": "imap.gmail.com"}})
    text = tomledit.set_value(EXAMPLE, "mail", "password", "oldsecret")
    mail = {"enabled": True, "host": "imap.gmail.com", "user": "me@example.com", "password": "", "quiet_hours": "23:00-07:00"}
    cfg = tomllib.loads(setup_config.apply(text, choices(mail=mail)))
    assert {k: cfg["mail"][k] for k in mail} == {**mail, "password": "oldsecret"}
    assert cfg["mail"]["vip"] == []  # 설정 창에 없는 메일 설정은 그대로
    cfg = tomllib.loads(setup_config.apply(text, choices(mail={**mail, "password": "abcd efgh ijkl mnop"})))
    assert cfg["mail"]["password"] == "abcdefghijklmnop"  # 앱 비밀번호 띄어쓰기는 뺀다


def test_mail_off_does_not_add_section(monkeypatch):
    monkeypatch.setattr(setup_config, "mail_supported", lambda: True)
    mail = {"enabled": False, "host": "imap.gmail.com", "user": "", "password": "", "quiet_hours": ""}
    text = EXAMPLE[:EXAMPLE.index("[mail]")]
    assert "[mail]" not in setup_config.apply(text, choices(mail=mail))


def test_default_character_is_not_pinned(tmp_path, monkeypatch):
    """기본 캐릭터(예시)를 골라도 config에는 character.toml — 나중에 만들면 바로 쓰이게."""
    assert choices(character="character.example.toml")["character"] == "character.toml"
    (setup_config.config.DATA_DIR / "character.toml").write_text('[persona]\nname = "나만의"\n', encoding="utf-8")
    assert choices(character="character.example.toml")["character"] == "character.example.toml"  # 있으면 고른 대로
    assert choices(character="other.toml")["character"] == "other.toml"


@pytest.mark.parametrize("kw, msg", [
    ({"provider": "grok"}, "AI"),
    ({"briefing_after": "9시"}, "시각"),
    ({"source": "ics", "ics": []}, "주소"),
    ({"source": "ics", "ics": [{"name": "a", "url": "calendar.google.com/x"}]}, "주소 모양"),
])
def test_validate_rejects(kw, msg):
    with pytest.raises(ValueError, match=msg):
        choices(**kw)


def test_mail_custom_host(monkeypatch):
    """직접 입력한 도메인은 서버 이름만 모양을 본다 (목록에 없어도 됨)."""
    monkeypatch.setattr(setup_config, "mail_supported", lambda: True)
    mail = {"enabled": True, "host": " IMAP.Example.co.kr ", "user": "me@example.com", "password": "pw", "quiet_hours": ""}
    assert choices(mail=mail)["mail"]["host"] == "imap.example.co.kr"
    with pytest.raises(ValueError, match="메일 서버"):
        choices(mail={**mail, "host": "imap example"})
    assert choices(mail={**mail, "enabled": False, "host": ""})["mail"]["host"] == ""  # 끈 상태면 비어도 됨


@pytest.mark.parametrize("mx, host, note", [
    (["aspmx.l.google.com."], "imap.gmail.com", False),          # 회사 도메인 + Google Workspace
    (["mx1.worksmobile.com"], "imap.worksmobile.com", False),    # 네이버웍스
    (["corp-com.mail.protection.outlook.com"], "outlook.office365.com", True),
    (["mx.example.co.kr"], "imap.example.co.kr", False),
    ([], "imap.example.co.kr", False),
])
def test_host_from_mx(mx, host, note):
    g = setup_checks.host_from_mx("example.co.kr", mx)
    assert g["host"] == host and bool(g["note"]) is note


def test_guess_mail_host_known_domain_needs_no_lookup(monkeypatch):
    monkeypatch.setattr(setup_checks.subprocess, "run", lambda *a, **k: pytest.fail("nslookup 안 해야 함"))
    assert setup_checks.guess_mail_host("Hanmail.net")["host"] == "imap.daum.net"
    assert setup_checks.guess_mail_host("not a domain")["host"] == ""


@pytest.mark.parametrize("err, msg", [
    ("claude 호출 실패: Invalid API key · Please run /login", "로그인"),
    ("claude 호출 실패: 5-hour limit reached", "한도"),
    ("claude 호출 실패: 무언가 이상함", "불러 보지 못했어요"),
])
def test_ai_test_errors_are_friendly(monkeypatch, err, msg):
    from popme import llm

    def boom(*a, **k):
        raise RuntimeError(err)
    monkeypatch.setattr(llm, "ask", boom)
    with pytest.raises(ValueError, match=msg):
        setup_checks.ai_test("claude")


def test_caldav_saved(monkeypatch):
    monkeypatch.setattr(setup_config, "current", lambda: {"caldav": {"has_password": False}})
    cals = [{"name": "집", "url": "https://p1-caldav.icloud.com/1/calendars/home/"}]
    dav = {"user": " me@example.com ", "password": "abcd-efgh-ijkl-mnop", "calendars": cals}
    out = setup_config.apply(EXAMPLE, choices(source="caldav", caldav=dav, holidays=False))
    cfg = tomllib.loads(out)
    assert cfg["calendar"]["source"] == "caldav" and cfg["calendar"]["holidays"] is False
    assert cfg["caldav"] == {"server": "https://caldav.icloud.com", "user": "me@example.com",
                             "password": "abcd-efgh-ijkl-mnop", "calendars": cals}
    # 앱 암호를 비워 두면 저장된 것을 그대로 둔다
    monkeypatch.setattr(setup_config, "current", lambda: {"caldav": {"has_password": True}})
    again = tomllib.loads(setup_config.apply(out, choices(source="caldav", caldav={**dav, "password": ""})))
    assert again["caldav"]["password"] == "abcd-efgh-ijkl-mnop"


@pytest.mark.parametrize("dav, msg", [
    ({"user": "나", "password": "x", "calendars": [{"name": "a", "url": "https://a/"}]}, "이메일"),
    ({"user": "me@example.com", "password": "", "calendars": [{"name": "a", "url": "https://a/"}]}, "앱 암호"),
    ({"user": "me@example.com", "password": "x", "calendars": []}, "연결 확인"),
])
def test_caldav_rejects(monkeypatch, dav, msg):
    monkeypatch.setattr(setup_config, "current", lambda: {"caldav": {"has_password": False}})
    with pytest.raises(ValueError, match=msg):
        choices(source="caldav", caldav=dav)


def test_take_clipboard_only_returns_wanted_shape():
    """클립보드에서 그 모양(앱 암호·캘린더 주소)만 꺼내고, 꺼낸 뒤엔 클립보드를 비운다. 다른 내용은 돌려주지 않는다."""
    board = {}

    def read(clear=False):
        if clear:
            board["text"] = ""
        return board["text"]
    for kind, text, want in [
        ("apple", " abcd-efgh-ijkl-mnop\n", "abcd-efgh-ijkl-mnop"),
        ("google", "abcd efgh ijkl mnop", "abcdefghijklmnop"),  # 구글은 띄어 써서 보여 준다
        ("ics", "https://calendar.google.com/calendar/ical/me%40gmail.com/private-0123abcd/basic.ics",
         "https://calendar.google.com/calendar/ical/me%40gmail.com/private-0123abcd/basic.ics"),
        ("ics", "webcal://p42-caldav.icloud.com/published/2/MTIz", "webcal://p42-caldav.icloud.com/published/2/MTIz"),
    ]:
        board["text"] = text
        assert winclip.take_clipboard(kind, read) == want
        assert board["text"] == ""
    for kind, other in [("apple", "내 비밀 메모"), ("apple", "abcd-efgh-ijkl-mnop 그리고 더"), ("apple", "abcdefghijklmnop"),
                        ("google", "abcd-efgh-ijkl-mnop"), ("ics", "https://example.com/page"), ("ics", "내 메모 https://a.ics")]:
        board["text"] = other
        assert winclip.take_clipboard(kind, read) == ""
        assert board["text"] == other  # 그 모양이 아니면 건드리지 않는다


def test_help_data_is_complete():
    """화면이 쓰는 안내 키가 다 있고, 열기 버튼은 (이름, https 주소), 자주 묻는 질문은 [질문, 답]."""
    for key in ["google", "icloud", "icloud_ics", "naver", "outlook", "minical", "gmail", "mail_other", "login", "ai"]:
        h = setup_data.HELP[key]
        assert h["steps"] and all(isinstance(t, str) for t in h["steps"])
        assert all(len(f) == 2 and f[0] and f[1] for f in h.get("faq", []))
        if "open" in h:
            assert h["open"][1].startswith("https://")


def test_ask_help_stays_in_scope(monkeypatch):
    """「AI한테 해결 요청하기」는 그 단계 안내·자주 묻는 질문만 받고, 범위 밖이면 답하지 말라는 지시를 받는다."""
    from popme import llm
    seen = {}

    def fake(cfg, system, prompt, timeout=600):
        seen.update(system=system, prompt=prompt, provider=cfg["llm"]["provider"])
        return " 왼쪽 「내 캘린더의 설정」에서 캘린더 이름을 눌러요. "
    monkeypatch.setattr(llm, "ask", fake)
    monkeypatch.setattr(tomledit, "base_text", lambda: "")
    assert setup_checks.ask_help("codex", "google", "어디서 주소를 찾아요?") == "왼쪽 「내 캘린더의 설정」에서 캘린더 이름을 눌러요."
    assert seen["provider"] == "codex" and "이 단계와 관련된 것만 도와드릴 수 있어요" in seen["system"]
    assert "iCal 형식의 비공개 주소" in seen["prompt"] and "<b>" not in seen["prompt"]  # HTML은 빼고 넘긴다
    assert "앱 암호" not in seen["prompt"]  # 다른 단계(iCloud) 안내는 섞지 않는다

    def boom(*a, **k):
        raise RuntimeError("login")
    monkeypatch.setattr(llm, "ask", boom)
    with pytest.raises(ValueError, match="AI가 지금 답하지 못했어요"):
        setup_checks.ask_help("claude", "google", "?")


def test_login_status_without_chrome(monkeypatch):
    from popme import chrome
    monkeypatch.setattr(tomledit, "base_text", lambda: "[chrome]\nport = 9555\n")
    ports = []
    monkeypatch.setattr(chrome, "is_running", lambda port: ports.append(port) or False)
    assert setup_checks.login_status(["x", "timetree"]) == {"chrome": False, "x": None, "timetree": None}
    assert ports == [9555]  # 설정의 전용 Chrome 포트를 본다


def test_first_briefing_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(setup_config.config, "FIRST_BRIEFING", tmp_path / "first-briefing")
    setup_config.request_first_briefing()
    assert (tmp_path / "first-briefing").exists()


class FakeIMAP:
    """imaplib.IMAP4_SSL 흉내: login에서 behavior대로 실패하거나 통과."""
    behavior = None
    logins = []

    def __init__(self, host, port, timeout=None):
        if isinstance(FakeIMAP.behavior, OSError):
            raise FakeIMAP.behavior

    def login(self, user, password):
        FakeIMAP.logins.append((user, password))
        if isinstance(FakeIMAP.behavior, str):
            import imaplib
            raise imaplib.IMAP4.error(FakeIMAP.behavior)

    def select(self, *a, **k):
        pass

    def logout(self):
        pass


@pytest.mark.parametrize("host, behavior, msg", [
    ("imap.gmail.com", "b'[ALERT] Application-specific password required: https://support.google.com (Failure)'", "구글 계정 비밀번호를 넣으셨어요"),
    ("imap.gmail.com", "b'[AUTHENTICATIONFAILED] Invalid credentials (Failure)'", "구글이 로그인을 거절했어요"),
    ("imap.naver.com", "b'login failed'", "IMAP 사용"),
])
def test_check_mail_login_errors_are_plain(monkeypatch, host, behavior, msg):
    import imaplib
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeIMAP)
    monkeypatch.setattr(tomledit, "base_text", lambda: "")
    FakeIMAP.behavior = behavior
    with pytest.raises(ValueError, match=msg) as e:
        setup_checks.check_mail(host, "me@example.com", "abcd efgh ijkl mnop")
    assert "AUTHENTICATIONFAILED" not in str(e.value) and "b'" not in str(e.value)  # 원문은 로그에만


def test_check_mail_network_errors_are_plain(monkeypatch):
    import imaplib
    import socket
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeIMAP)
    monkeypatch.setattr(tomledit, "base_text", lambda: "")
    FakeIMAP.behavior = socket.gaierror(11001, "getaddrinfo failed")
    with pytest.raises(ValueError, match=r"메일 서버\(imap.nowhere.kr\)를 찾지 못했어요") as e:
        setup_checks.check_mail("imap.nowhere.kr", "me@example.com", "pw")
    assert "Errno" not in str(e.value)
    FakeIMAP.behavior = TimeoutError()
    with pytest.raises(ValueError, match="답하지 않아요"):
        setup_checks.check_mail("imap.gmail.com", "me@example.com", "pw")


def test_check_mail_uses_saved_password_only_for_same_account(monkeypatch):
    import imaplib
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeIMAP)
    monkeypatch.setattr(tomledit, "base_text", lambda: '[mail]\nhost = "imap.gmail.com"\nuser = "Me@Example.com"\npassword = "savedpw"\n')
    FakeIMAP.behavior, FakeIMAP.logins = None, []
    assert setup_checks.check_mail("imap.gmail.com", "me@example.com", "") is True
    assert FakeIMAP.logins == [("me@example.com", "savedpw")]
    with pytest.raises(ValueError, match="메일 주소가 바뀌었어요"):  # 다른 계정이면 예전 비밀번호를 쓰지 않는다
        setup_checks.check_mail("imap.gmail.com", "other@example.com", "")
    with pytest.raises(ValueError, match="메일 주소를 먼저"):
        setup_checks.check_mail("imap.gmail.com", "", "pw")


def test_save_refuses_old_password_for_new_account(monkeypatch):
    monkeypatch.setattr(setup_config, "mail_supported", lambda: True)
    monkeypatch.setattr(setup_config, "current", lambda: {"mail": {"has_password": True, "user": "me@example.com", "host": "imap.gmail.com"}})
    mail = {"enabled": True, "host": "imap.gmail.com", "user": "other@example.com", "password": "", "quiet_hours": ""}
    with pytest.raises(ValueError, match="메일 주소가 바뀌었어요"):
        choices(mail=mail)
    assert choices(mail={**mail, "user": "ME@example.com"})["mail"]["password"] == ""  # 같은 계정이면 저장된 것 그대로


def test_ask_help_sends_recent_conversation(monkeypatch):
    """이어 묻기: 앞 대화(최근 HELP_TURNS개, HTML 뺌)를 함께 보내 「그래도 안 돼요」에도 맥락이 있다."""
    from popme import llm
    seen = {}
    monkeypatch.setattr(llm, "ask", lambda cfg, system, prompt, timeout=600: seen.update(prompt=prompt) or "답")
    monkeypatch.setattr(tomledit, "base_text", lambda: "")
    history = [{"q": f"질문{i}", "a": f"<b>답{i}</b>"} for i in range(6)]
    setup_checks.ask_help("claude", "google", "그래도 안 돼요", history)
    p = seen["prompt"]
    assert "[지금까지 대화]" in p and "사용자: 질문5" in p and "도우미: 답5" in p and "<b>" not in p
    assert "질문1" not in p  # 오래된 대화는 뺀다
    assert p.index("[지금까지 대화]") < p.index("그래도 안 돼요")
    setup_checks.ask_help("claude", "google", "처음 질문")
    assert "[지금까지 대화]" not in seen["prompt"]


def test_set_value_appends_after_multiline_array():
    """여러 줄 배열 뒤에 새 키를 붙여도 배열 안에 끼워 넣지 않는다 (관심사 설정 [news.picks.*])."""
    text = '[a]\nx = "1"\nitems = [\n  "p",\n  "q",\n]\n\n[b]\ny = 2\n'
    out = tomledit.set_value(text, "a", "z", ["r"], before=("b",))
    out = tomledit.set_value(out, "a", "w", 3, before=("b",))
    assert tomllib.loads(out)["a"] == {"x": "1", "items": ["p", "q"], "z": ["r"], "w": 3}
