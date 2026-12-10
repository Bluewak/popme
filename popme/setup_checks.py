"""설정 창의 연결 확인: 메일 서버·계정, ICS·iCloud 캘린더 주소, 브리핑 AI 설치·로그인·시험, 전용 Chrome 로그인, 지명 찾기.
화면 없이 돌 수 있다 (popme/setup_window.py의 Api와 명령줄이 부른다)."""
import json
import logging
import os
import re
import subprocess
import tempfile
import tomllib
from pathlib import Path

from popme import config, setup_config, tomledit
from popme.collectors import caldav
from popme.setup_data import AIS, AI_SETUP, HELP, HELP_SYSTEM, LOGIN_SITES, MAIL_DOMAINS, MS_NOTE, MX_HOSTS

log = logging.getLogger(__name__)


def geocode_place(name):
    from popme import location
    res = location._nominatim("search", {"q": name, "countrycodes": "kr", "limit": 1})
    if not res:
        raise ValueError(f"「{name}」 지역을 못 찾았어요. 「서울」「부산 해운대구」처럼 넣어 주세요.")
    return {"name": name, "lat": round(float(res[0]["lat"]), 2), "lon": round(float(res[0]["lon"]), 2)}


def host_from_mx(domain, mx_names):
    """MX 서버 이름들 → {host, note}. 아는 곳이 없으면 imap.<도메인>."""
    for mx in mx_names:
        mx = mx.lower().rstrip(".")
        for end, host in MX_HOSTS.items():
            if mx == end or mx.endswith("." + end):
                return {"host": host, "note": ""}
        if mx.endswith(".outlook.com") or mx.endswith(".office365.com"):
            return {"host": "outlook.office365.com", "note": MS_NOTE}
    return {"host": f"imap.{domain}", "note": ""}


def guess_mail_host(domain):
    """메일 주소 도메인 → {host, note}. 목록에 없으면 nslookup으로 MX를 보고 추측한다."""
    domain = (domain or "").strip().lower()
    if domain in MAIL_DOMAINS:
        return {"host": MAIL_DOMAINS[domain], "note": ""}
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", domain):
        return {"host": "", "note": ""}
    try:
        r = subprocess.run(["nslookup", "-type=mx", domain], capture_output=True, text=True, errors="replace",
                           timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
        mxs = re.findall(r"mail exchanger = (\S+)", r.stdout)
    except (OSError, subprocess.TimeoutExpired):
        mxs = []
    return host_from_mx(domain, mxs)


def saved_mail_password(host, user):
    """저장된 메일 비밀번호 — 저장된 것과 같은 계정(서버·주소)일 때만. 계정을 바꿨으면 "" (예전 계정 비밀번호를 쓰지 않게)."""
    cfg = tomllib.loads(tomledit.base_text())
    m = cfg.get("mail", {})
    same = (m.get("user") or "").strip().lower() == (user or "").strip().lower() and m.get("host") == (host or "").strip()
    return setup_config.saved_password("mail", cfg) if same else ""


def _mail_login_error(host, raw):
    low = raw.lower()
    if "application-specific password required" in low:  # 2단계 인증 켠 구글 계정에 구글 비밀번호를 넣은 경우
        return "구글 계정 비밀번호를 넣으셨어요. 구글 비밀번호 말고 「앱 비밀번호」 16자리를 넣어 주세요."
    if host == "imap.gmail.com":
        return ("구글이 로그인을 거절했어요. 구글 비밀번호 말고 「앱 비밀번호」 16자리를 넣었는지, "
                "위 메일 주소와 같은 구글 계정에서 만들었는지 봐 주세요.")
    return "로그인하지 못했어요. 메일 설정에서 「IMAP 사용」을 켰는지, 2단계 인증을 쓰면 앱 비밀번호를 넣었는지 봐 주세요."


def check_mail(host, user, password):
    """IMAP 로그인 → 받은편지함을 읽기 전용으로 열어 보기만 한다. 실패하면 ValueError(사람이 읽는 문장, 원문은 로그에)."""
    import imaplib
    import socket
    host, user = (host or "").strip(), (user or "").strip()
    gmail = host == "imap.gmail.com"
    if "@" not in user:
        raise ValueError("메일 주소를 먼저 넣어 주세요.")
    password = (password or "").replace(" ", "")
    if not password:  # 비밀번호 칸을 비웠으면 저장된 것으로 — 같은 계정일 때만
        password = saved_mail_password(host, user)
        if not password and setup_config.saved_password("mail", tomllib.loads(tomledit.base_text())):
            raise ValueError(f"메일 주소가 바뀌었어요. 새 계정의 {'앱 비밀번호' if gmail else '비밀번호'}를 넣어 주세요.")
        if not password:
            raise ValueError("앱 비밀번호 칸이 비어 있어요. ②의 「앱 비밀번호 만들기」를 눌러 주세요." if gmail
                             else "비밀번호 칸이 비어 있어요.")
    try:
        M = imaplib.IMAP4_SSL(host, 993, timeout=20)
        try:
            M.login(user.strip(), password)
            M.select("INBOX", readonly=True)
        finally:
            try:
                M.logout()
            except Exception:
                pass
    except imaplib.IMAP4.error as e:
        log.warning("메일 로그인 실패 (%s): %s", host, e)
        raise ValueError(_mail_login_error(host, str(e))) from None
    except socket.gaierror as e:
        log.warning("메일 서버 이름 실패 (%s): %s", host, e)
        raise ValueError(f"메일 서버({host})를 찾지 못했어요. 인터넷이 연결돼 있는지, @ 뒤 주소가 맞는지 봐 주세요.") from None
    except TimeoutError:
        raise ValueError("메일 서버가 답하지 않아요. 잠시 뒤 다시 눌러 주세요.") from None
    except OSError as e:
        log.warning("메일 서버 연결 실패 (%s): %s", host, e)
        raise ValueError("메일 서버에 연결하지 못했어요. 인터넷 연결을 확인하고 다시 눌러 주세요.") from None
    return True


def check_ics(url):
    """주소를 받아 일정 수·캘린더 이름을 돌려준다. 실패하면 ValueError."""
    import icalendar
    from popme.collectors import ics
    url = setup_config.check_url(url)
    try:
        cal = icalendar.Calendar.from_ical(ics.fetch(url, timeout=20))
    except Exception as e:
        raise ValueError(f"주소를 열지 못했어요 ({type(e).__name__}: {str(e)[:120]}). 주소 전체를 다시 복사해 주세요.")
    return {"events": len(cal.walk("VEVENT")), "name": str(cal.get("X-WR-CALNAME", "") or "")}


def _chrome_port():
    return int(tomllib.loads(tomledit.base_text()).get("chrome", {}).get("port", 9333))


def login_status(sites):
    """{"chrome": 전용 Chrome이 켜져 있나, site: True/False}. 꺼져 있으면 site는 None (알 수 없음)."""
    from popme import chrome
    port = _chrome_port()
    if not chrome.is_running(port):
        return {"chrome": False, **{s: None for s in sites}}
    out = {"chrome": True}
    with chrome.attached(port) as ctx:
        for s in sites:
            site = LOGIN_SITES[s]
            try:
                if "cookie" in site:
                    url, name = site["cookie"]
                    out[s] = any(c["name"] == name and c["value"] for c in ctx.cookies([url]))
                else:  # 쿠키 이름으로는 알 수 없는 곳: 로그인 페이지로 넘기는지 본다 (화면은 안 연다)
                    out[s] = ctx.request.get(site["page"], max_redirects=0, timeout=15000).status == 200
            except Exception:
                log.warning("%s 로그인 확인 실패", s, exc_info=True)
                out[s] = None
    return out


def open_login(site):
    """전용 Chrome에 그 사이트 로그인 화면을 연다 (꺼져 있으면 켠다)."""
    from popme import chrome
    port, url = _chrome_port(), LOGIN_SITES[site]["url"]
    if not chrome.is_running(port):
        chrome.ensure_chrome(port, [url])
        return
    with chrome.attached(port) as ctx:
        page = ctx.new_page()
        page.goto(url)
        page.bring_to_front()


def _plain(html):
    return re.sub(r"<[^>]+>", "", html)


HELP_TURNS = 4  # 이어 묻기 맥락으로 함께 보낼 앞 대화 수


def ask_help(provider, key, question, history=()):
    """「AI한테 해결 요청하기」 — 사용자가 적은 상황에 HELP[key] 안내 안에서만 짧게 답한다 (도구 끈 AI).
    history = 이 단계의 앞 대화 [{q, a}] — 「그래도 안 돼요」 같은 이어 묻기에 맥락을 준다. 실패하면 ValueError."""
    from popme import llm
    h = HELP[key]
    guide = "\n".join(f"{i}. {_plain(t)}" for i, t in enumerate(h["steps"], 1))
    faq = "\n".join(f"- {q}: {_plain(a)}" for q, a in h.get("faq", []))
    past = "\n".join(f"사용자: {str(t.get('q', ''))[:300]}\n도우미: {_plain(str(t.get('a', '')))[:400]}"
                     for t in list(history or [])[-HELP_TURNS:])
    prompt = (f"[안내]\n{guide}\n\n[자주 막히는 곳]\n{faq}\n\n"
              + (f"[지금까지 대화]\n{past}\n\n" if past else "")
              + f"[사용자가 막힌 상황]\n{question.strip()[:300]}")
    try:
        return llm.ask(_llm_cfg(provider), HELP_SYSTEM, prompt, timeout=90).strip()[:400]
    except Exception as e:
        raise ValueError(f"AI가 지금 답하지 못했어요. 「브리핑 AI」 단계에서 준비됐는지 봐 주세요. ({str(e)[:80]})")


def check_caldav(user, password):
    """Apple 계정 + 앱 암호로 로그인해 일정 캘린더 목록. 앱 암호를 비우면 저장된 것으로. 실패하면 ValueError."""
    password = (password or "").strip()
    if not password:
        password = setup_config.saved_password("caldav", tomllib.loads(tomledit.base_text()))
    if not (user or "").strip() or not password:
        raise ValueError("Apple 계정 이메일과 앱 암호를 넣어 주세요.")
    cals = caldav.discover(user, password)
    if not cals:
        raise ValueError("로그인은 됐는데 일정 캘린더가 없어요. 아이폰 설정에서 iCloud 캘린더가 켜져 있는지 봐 주세요.")
    return cals


def _llm_cfg(provider):
    """저장된 [llm] 설정(claude_path 등)에 고른 AI만 바꿔 끼운 cfg."""
    return {"llm": {**tomllib.loads(tomledit.base_text()).get("llm", {}), "provider": provider}}


def ai_status(provider):
    """{installed, logged_in(True/False/None=알 수 없음), path, plan(알아낸 요금제, 없으면 "")}"""
    from popme import llm
    finder = {"claude": llm.find_claude, "codex": llm.find_codex, "gemini": llm.find_gemini}[provider]
    try:
        exe = finder(_llm_cfg(provider))
    except RuntimeError:
        return {"installed": False, "logged_in": False, "plan": ""}
    home, plan = Path.home(), ""

    def run(*args):
        return llm._run([exe, *args], "", 20, None)  # npm .cmd면 시간이 넘을 때 node까지 끝낸다
    if provider == "codex":
        try:
            r = run("login", "status")
            logged = "logged in" in (r.stdout + r.stderr).lower()
        except Exception:
            logged = None
    elif provider == "claude":
        logged = None
        try:  # claude auth status: {"loggedIn": true, "subscriptionType": "pro", ...} (옛 버전엔 없음)
            st = json.loads(run("auth", "status", "--json").stdout)
            logged = bool(st.get("loggedIn"))
            plan = {"pro": "Claude Pro", "max": "Claude Max"}.get(str(st.get("subscriptionType", "")).lower(), "")
        except Exception:
            logged = (home / ".claude" / ".credentials.json").exists() or None  # 다른 방식 로그인이면 알 수 없음
    else:
        logged = (home / ".gemini" / "oauth_creds.json").exists() or None
    return {"installed": True, "logged_in": logged, "path": exe, "plan": plan}


def ai_test(provider):
    """고른 AI를 실제로 한 번 불러 본다 (도구 끈 상태, 짧은 답). 실패하면 ValueError(사용자에게 보일 문장)."""
    from popme import llm
    name = AIS[provider]["name"]
    try:
        answer = llm.ask(_llm_cfg(provider), "짧게 한 문장으로만 답한다.", "「준비됐어요」라고만 답해 주세요.", timeout=120)
    except subprocess.TimeoutExpired:
        raise ValueError(f"{name}이(가) 2분 안에 답하지 않았어요. 잠시 뒤 「다시 불러 보기」를 눌러 주세요.")
    except (RuntimeError, OSError) as e:
        err = str(e).lower()
        if llm.is_login(err):
            raise ValueError(f"{name} 로그인이 필요해요. 「로그인 하기」를 눌러 주세요.")
        if llm.is_limit(err):
            raise ValueError(f"{name} 사용 한도에 걸렸어요. 한도가 풀리면 브리핑도 써져요. 그대로 다음으로 가도 돼요.")
        raise ValueError(f"{name}을(를) 불러 보지 못했어요: {str(e)[:200]}")
    if not answer.strip():
        raise ValueError(f"{name}이(가) 빈 답을 줬어요. 「다시 불러 보기」를 눌러 주세요.")
    return answer.strip()[:60]


def _console(lines, title):
    """새 PowerShell 창에서 명령 실행 (창은 열어 둔다)."""
    script = "\n".join([f"$Host.UI.RawUI.WindowTitle = '{title}'",
                        "[Console]::OutputEncoding = [Text.Encoding]::UTF8", *lines])
    fd, path = tempfile.mkstemp(prefix="popme-", suffix=".ps1", dir=config.DATA_DIR)
    with os.fdopen(fd, "w", encoding="utf-8-sig") as f:  # PowerShell 5.1은 BOM이 있어야 UTF-8로 읽음
        f.write(script)
    subprocess.Popen(["powershell", "-NoExit", "-ExecutionPolicy", "Bypass", "-File", path], cwd=config.ROOT,
                     creationflags=subprocess.CREATE_NEW_CONSOLE)


def open_ai_setup(provider):
    _console(AI_SETUP[provider], f"POPME - {AIS[provider]['name']} 설치·로그인")


def chrome_found():
    from popme import chrome
    try:
        chrome.chrome_exe()
        return True
    except RuntimeError:
        return False
