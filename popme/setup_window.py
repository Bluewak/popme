"""설정 창: 준비물 → 브리핑 AI → 캘린더 → (메일) → 로그인 → 관심사 → 캐릭터 → 날씨·시각을 차례로 고르면 config.toml에 써 준다.

install.ps1이 설치할 때 띄우고, 나중엔 트레이(또는 캐릭터 우클릭) > "설정"로 다시 연다.
config.toml의 주석·다른 설정은 그대로 두고 고른 값의 줄만 바꾼다 (파일이 없으면 config.example.toml에서 시작).

연결 방법은 HELP(단계별 안내 + 자주 막히는 질문)에 데이터로 둔다. 화면 안내도, 「AI한테 해결 요청하기」의 답도 이것만 쓴다
(AI는 이 안내 범위 밖이면 답하지 않는다 — ask_help).
  python -m popme.setup_window check-ics '<주소>'          주소가 열리는지, 일정 몇 개인지
  python -m popme.setup_window check-caldav '<Apple 계정 이메일>'   앱 암호를 물어 iCloud 캘린더·일정 수만 보여 줌 (저장 안 함)
"""
import logging
import sys
import tomllib

from popme import config, setup_checks, setup_config, tomledit
from popme.setup_data import AIS
from popme.winclip import take_clipboard
from popme.collectors import caldav

log = logging.getLogger(__name__)
UI = config.ROOT / "popme" / "ui" / "setup.html"


# ---------------------------------------------------------------- 현재 값 읽기 · 고른 값 쓰기


# ---------------------------------------------------------------- 로그인 단계 (전용 Chrome)


# ---------------------------------------------------------------- AI CLI 설치·로그인·캘린더 연결 (새 터미널)


# ---------------------------------------------------------------- 창

class Api:
    def __init__(self, mode=None):
        self._window = None
        self._saved = False
        self._mode = mode  # {"start": pick|custom|edit, "pid"} — 브리핑 탭에서 「관심사」만 열 때
        self._char_image = None  # 새 캐릭터로 고른 이미지 (저장할 때 assets로)

    def get(self):
        return {**setup_config.current(), "chrome": setup_checks.chrome_found(), "mode": self._mode}

    def save_interests(self, it):
        """「관심사」만 연 창의 저장: 다른 설정(AI·캘린더·메일)은 건드리지 않는다."""
        try:
            v = setup_config.validate_interests(it)["interests"]
            setup_config.write(setup_config.apply_interests(tomledit.base_text(), setup_config.save_interest_choices(v), v["picks"]))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:
            log.exception("관심사 저장 실패")
            return {"ok": False, "error": f"저장하지 못했어요: {e}"}
        self._saved = True
        return {"ok": True}

    def ai_status(self, provider):
        return setup_checks.ai_status(provider)

    def ai_setup(self, provider):
        setup_checks.open_ai_setup(provider)

    def ai_test(self, provider):
        try:
            return {"ok": True, "answer": setup_checks.ai_test(provider)}
        except ValueError as e:
            return {"ok": False, "error": str(e)}

    def guess_mail_host(self, domain):
        return setup_checks.guess_mail_host(domain)

    def open_url(self, url):
        import webbrowser
        webbrowser.open(url)

    def check_ics(self, url):
        try:
            return {"ok": True, **setup_checks.check_ics(url)}
        except ValueError as e:
            return {"ok": False, "error": str(e)}

    def check_caldav(self, user, password):
        try:
            return {"ok": True, "calendars": setup_checks.check_caldav(user, password)}
        except ValueError as e:
            return {"ok": False, "error": str(e)}

    def take_clipboard(self, kind):
        try:
            return take_clipboard(kind)
        except Exception:
            log.exception("클립보드 읽기 실패")
            return ""

    def login_status(self, sites):
        try:
            return setup_checks.login_status(sites)
        except Exception as e:
            log.exception("로그인 확인 실패")
            return {"chrome": False, "error": str(e)[:200]}

    def open_login(self, site):
        try:
            setup_checks.open_login(site)
            return {"ok": True}
        except Exception as e:
            log.exception("로그인 창 열기 실패")
            return {"ok": False, "error": f"전용 Chrome을 열지 못했어요: {str(e)[:150]}"}

    def ask_help(self, provider, key, question, history=None):
        try:
            return {"ok": True, "answer": setup_checks.ask_help(provider, key, question, history or [])}
        except ValueError as e:
            return {"ok": False, "error": str(e)}

    def request_first_briefing(self):
        setup_config.request_first_briefing()

    def check_mail(self, host, user, password):
        try:
            return {"ok": setup_checks.check_mail(host, user, password)}
        except ValueError as e:
            return {"ok": False, "error": str(e)}

    def save(self, ch):
        try:
            ch = setup_config.validate(ch)
            place = (ch.get("place") or "").strip()
            if place and place != setup_config.current()["place"]:
                ch["weather"] = setup_checks.geocode_place(place)
            if ch.get("interests"):  # 새 관심사 파일을 먼저 만들고, 고른 관심사 목록에 그 id를 넣는다
                ch["interest_ids"] = setup_config.save_interest_choices(ch["interests"])
                ch["picks"] = ch["interests"]["picks"]
            if ch.get("new_character"):  # 다른 값을 다 확인한 뒤에: 저장을 다시 눌러도 파일이 늘지 않게
                from popme import charmaker
                ch["character"] = charmaker.save(ch["new_character"], self._char_image)
                self._char_image = None
            setup_config.write(setup_config.apply(tomledit.base_text(), ch))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:
            log.exception("설정 저장 실패")
            return {"ok": False, "error": f"저장하지 못했어요: {e}"}
        self._saved = True
        return {"ok": True}

    # --- 캐릭터 단계 (popme/charmaker.py) ---
    def character_draft(self, info, provider):
        from popme import charmaker
        try:
            return {"ok": True, **charmaker.draft(self._cfg(provider), info)}
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:
            log.exception("캐릭터 대사 만들기 실패")
            return {"ok": False, "error": f"대사를 만들지 못했어요: {str(e)[:120]}"}

    def character_image(self):
        """이미지 고르기 창 → 배경을 딴 미리 보기. 고르지 않고 닫으면 {"ok": False} (error 없음)."""
        import base64
        import webview
        from popme import charmaker
        picked = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=("이미지 (*.png;*.jpg;*.jpeg;*.webp;*.gif)",))
        if not picked:
            return {"ok": False}
        try:
            self._char_image = charmaker.prepare_image(picked[0])
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, "preview": "data:image/png;base64," + base64.b64encode(self._char_image.read_bytes()).decode()}

    # --- 관심사 단계 (popme/interests.py) ---
    def _cfg(self, provider):
        cfg = tomllib.loads(tomledit.base_text())
        if provider in AIS:  # 이번 마법사에서 고른 AI (아직 저장 전일 수 있다)
            cfg.setdefault("llm", {})["provider"] = provider
        return cfg

    def interest_preset(self, pid):
        from popme import interests
        return interests.preset_view(pid, tomllib.loads(tomledit.base_text()))

    def interest_research(self, field):
        from popme import interests
        return interests.research(field)

    def interest_questions(self, field, lens, provider, headlines=None, context=""):
        from popme import interests
        return interests.questions(self._cfg(provider), field, lens, headlines, context)

    def interest_taste_heads(self, field, provider, domain=None, scope="world", subs=None, targets=None, extra=None, exclude=None, names=None):
        """④ 취향 문답: 고른 세부·대상의 최근 소식에서 편집자가 고른 서로 다른 종류의 헤드라인 [{title, category, group}].
        subs·targets: [{label, news, en, region}] 또는 이름."""
        from popme import taste
        return taste.headlines(self._cfg(provider), field, domain, scope, subs or [], targets or [], extra or [], exclude or [],
                               names=names if isinstance(names, dict) else None)

    def interest_taste(self, field, provider, domain=None, shown=None, liked=None, answers=None):
        """④ 누른 헤드라인 → {likes, less, summary}. answers: ③까지 고른 것 (줄이지 않는다)."""
        from popme import taste
        return taste.analyze(self._cfg(provider), field, domain, shown or [], liked or [], answers or [])

    def interest_suggest(self, field, scope, provider, lens=None, answers=None, headlines=None, context="", domain=None):
        from popme import interests
        return interests.suggest(self._cfg(provider), field, scope, lens, answers, headlines, context, domain)

    def interest_verify(self, entities, scope):
        from popme import interests
        try:
            return interests.verify(entities, scope)
        except Exception:
            log.exception("관심사 확인 실패")
            return [{**e, "x_status": "unknown", "feed": None, "news_count": 0} for e in entities]

    def interest_finalize(self, field, scope, people, companies, topics, provider, lens=None, answers=None):
        from popme import interests
        return interests.finalize(self._cfg(provider), field, scope, people, companies, topics, lens, answers)

    def close(self):
        self._window.destroy()


def main(mode=None):
    import webview
    api = Api(mode)
    api._window = webview.create_window("POPME 관심사" if mode else "POPME 설정", url=str(UI), js_api=api,
                                        width=520, height=760, min_size=(420, 560))
    webview.start()
    return 0 if api._saved else 1


if __name__ == "__main__":
    if sys.stdout:  # 트레이에서 pythonw로 띄우면 콘솔이 없어 None — 여기서 죽으면 설정 창이 아예 안 뜬다
        sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    try:
        if args[:1] == ["check-ics"] and len(args) == 2:
            info = setup_checks.check_ics(args[1])
            print(f"확인됨: 일정 {info['events']}개" + (f", 캘린더 이름 「{info['name']}」" if info["name"] else ""))
        elif args[:1] == ["check-caldav"] and len(args) == 2:  # 설정은 그대로 두고 iCloud 연결만 시험
            import getpass
            pw = getpass.getpass("앱 암호 (입력해도 화면에 안 보여요): ")
            for c in setup_checks.check_caldav(args[1], pw):
                n = len(caldav.fetch_events(c, args[1], pw))
                print(f"  {c['name']}: 일정 {n}개")
        elif not args:
            sys.exit(main())
        elif args[:1] == ["interests"]:  # 브리핑 탭에서: 「관심사」 단계만 (start: pick | custom | edit, edit이면 관심사 id)
            sys.exit(main({"start": (args[1:2] or ["pick"])[0], "pid": (args[2:3] or [""])[0]}))
        else:
            print(__doc__)
            sys.exit(2)
    except ValueError as e:
        print("실패:", e)
        sys.exit(1)
