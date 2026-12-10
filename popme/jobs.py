"""수집 → 브리핑 파이프라인과 아침 스케줄."""
import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from popme.fileio import atomic_write_text
from popme import accounts, briefing, calendars, catalog, chrome, config, discovery, failures, funnel, llm, material, social, sources
from popme.collectors import NeedLogin, x, youtube
from popme.db import DB

log = logging.getLogger(__name__)

# 수집하는 동안 전용 Chrome의 모든 페이지 아래에 띄우는 띠 — 무슨 창인지, 닫으면 안 된다는 걸 알 수 있게.
# CDP로 붙어 있는 동안만 들어간다 (연결을 끊으면 새 페이지엔 안 붙음). 클릭은 그대로 통과
BANNER_JS = """(() => {
  if (window.top !== window) return;
  const add = () => {
    if (document.getElementById("popme-collecting")) return;
    const d = document.createElement("div");
    d.id = "popme-collecting";
    d.textContent = "POPME가 소식을 모으는 중이에요 · 끝나면 저절로 멈춰요 · 이 창은 닫지 말아 주세요";
    d.style.cssText = "position:fixed;left:0;right:0;bottom:0;z-index:2147483647;background:#e8865a;color:#fff;"
      + "font:13px/1.7 'Malgun Gothic',sans-serif;text-align:center;pointer-events:none;opacity:.93";
    document.documentElement.appendChild(d);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", add); else add();
})()"""


RETRY_OFFLINE = 3  # 하루에 「연결되면 다시 모으기」를 몇 번까지
LIST_EVERY_HOURS = 4  # 낮에 X 리스트만 읽는 간격 (스크롤 40번 ≈ 멤버 250명의 14시간치라 넉넉히)


class Jobs:
    def __init__(self, notify=lambda kind, msg: None):
        """notify(kind, msg): kind = 'briefing' | 'error'"""
        self.cfg = config.load()
        self.db = DB(config.DB_PATH)
        self.notify = notify
        self.lock = threading.Lock()
        # 설정 파일이 깨져 대신 쓴 설정으로 켜졌으면 캐릭터가 경고로 알린다 (config.load)
        self.state = {"running": False, "status": "대기 중", "warnings": [config.LOAD_ERROR] if config.LOAD_ERROR else [],
                      "notes": [], "last_run": None}
        # warnings: 사용자가 할 일이 있는 것(로그인·Chrome 닫힘·수집 실패·캘린더) — 화면 위, 캐릭터가 말한다.
        # notes: 수집 상태(진단) — 빠진 구간·평소와 다른 양 등. 사용자가 할 일이 없어 브리핑 아래에 접어 둔다 (2026-12-02)
        self._notes = []
        self._pending_notes = []  # 낮에 리스트만 읽다 생긴 수집 상태 — 다음 브리핑에 붙인다
        self._list_tried = 0.0    # 낮 리스트 읽기를 마지막으로 시도한 때 (time.time)
        self._tried = None
        self.offline_retry = False  # 인터넷이 끊겨 멈춤 → 연결되면 아침 자동 수집을 다시
        self._retries = 0

    def _progress(self, s):
        self.state["status"] = s
        log.info(s)

    # --- 브라우저가 필요한 수집 (TimeTree, X, Threads) ---
    def _browser_collect(self, warnings):
        port = int(self.cfg.get("chrome", {}).get("port", 9333))
        chrome.ensure_chrome(port)
        if self._minimizing():
            # 수집 중 창은 내려 둔다 (기본). Threads·X 스레드가 탭을 열기 전에 내려야 새 탭이 뒤에서 열린다 (chrome.new_page)
            self._with_browser(port, lambda ctx: chrome.set_minimized(
                ctx.pages[0] if ctx.pages else ctx.new_page(), True))
        # X와 Threads는 서로 다른 사이트라 동시에 돌린다. 각 사이트에서 보면 여전히 탭 하나가 사람 속도로 움직인다.
        # (같은 사이트를 탭 여러 개로 동시에 돌리면 요청이 몰려 봇으로 보이니 그렇게 하지 않는다)
        parts = {}

        def progress(key):
            def report(s):  # 상태 표시: "X 수집 중 3/33 · Threads 수집 중 5/47"
                parts[key] = s
                self.state["status"] = " · ".join(parts.values())
                log.info(s)
            return report

        def threads_job():
            try:
                self._with_browser(port, lambda ctx: social.collect_threads(ctx, self.cfg, self.db, self._notes, warnings,
                                                                            progress("threads"), self._fail))
            except Exception as e:
                log.exception("Threads 실패")
                warnings.append(self._fail("Threads", e))

        th = threading.Thread(target=threads_job, daemon=True)
        th.start()
        videos = [f for f in catalog.active(self.cfg) if f.get("type") == "youtube"]
        yt = threading.Thread(target=self._collect_youtube, args=(port, videos, warnings, progress("youtube")), daemon=True)
        if videos:  # 유튜브도 사이트가 달라 동시에 (탭 하나)
            yt.start()
        try:
            self._with_browser(port, lambda ctx: self._collect_calendar_x(ctx, warnings, progress("x")))
        except Exception as e:  # 붙기 전에 Chrome이 닫혔을 때 등 — 나머지(RSS·브리핑)는 이어서
            log.exception("X 실패")
            warnings.append(self._fail("X", e))
        th.join()
        if videos:
            yt.join()

    def _minimizing(self):
        """수집 중 전용 Chrome 창을 내려 둘까 (기본 켜짐 — config [chrome] minimize_while_collecting). 로그인 창은 해당 없음."""
        return self.cfg.get("chrome", {}).get("minimize_while_collecting", True)

    def _with_browser(self, port, fn):
        """Playwright 동기 API는 스레드끼리 나눠 쓸 수 없어서 스레드마다 따로 붙는다."""
        with chrome.attached(port) as ctx:
            try:
                ctx.add_init_script(BANNER_JS)
            except Exception:
                log.warning("수집 중 안내 띠를 못 붙였어요", exc_info=True)
            if self is not None and self._minimizing():
                # 예비: 새 탭은 뒤에서 열리지만(chrome.new_page), 그래도 창이 다시 커지면 새 탭마다 다시 내린다
                # (X·Threads가 따로 붙으니 양쪽 다)
                ctx.on("page", lambda page: chrome.set_minimized(page, True))
            fn(ctx)

    def _collect_calendar_x(self, ctx, warnings, progress):
        """같은 Chrome 연결로 일정(TimeTree) 먼저, 그다음 X."""
        calendars.sync(ctx, self.cfg, self.db, progress, warnings, self._fail)
        social.collect_x(ctx, self.cfg, self.db, self._notes, warnings, progress, self._fail)
    def _collect_youtube(self, port, feeds, warnings, progress):
        """유튜브 채널 새 영상 (popme/collectors/youtube.py) → RSS 글과 같은 표에."""
        try:
            since = material.window_start(self.db)
            items = []

            def run(ctx):
                got, errs = youtube.collect(ctx, feeds, progress, since)
                items.extend(got)
                warnings.extend(f"유튜브 실패 — {e}" for e in errs)
            self._with_browser(port, run)
            self.db.upsert_items(items)
        except Exception as e:
            log.exception("유튜브 실패")
            warnings.append(self._fail("유튜브", e))

    def _fail(self, what, e):
        """수집 경고 한 줄 (failures.describe). Chrome이 닫혀 못 모은 것은 self._closed에 남는다 — 끝나고 「다시 모으기」."""
        return failures.describe(what, e, self.cfg, self._closed)

    def _run(self, make_brief, collect=True):
        warnings, self._closed = [], []  # _closed: Chrome이 닫혀 못 모은 것 (X·Threads·일정)
        notes = self._notes = list(self._pending_notes)  # 낮에 리스트를 읽다 생긴 것부터 (브리핑을 저장해야 비운다)
        try:
            self.state.update(running=True, warnings=[], notes=[])
            if collect and not failures.online():  # 처음부터 끊겨 있으면 모으지도, 묵은 자료로 브리핑을 만들지도 않는다
                return self._offline(warnings, "인터넷이 연결돼 있지 않아서 모으지 않았어요. 연결되면 다시 모을게요")
            if collect:
                try:  # 전용 Chrome이 늦게 뜨거나 안 떠도 RSS·브리핑은 이어서 (예전엔 그날 브리핑이 통째로 없었다)
                    self._browser_collect(warnings)
                except Exception as e:
                    log.exception("전용 Chrome 수집 실패")
                    warnings.append(self._fail("전용 Chrome", e))
                self._progress("RSS 수집 중")
                feeds = catalog.active(self.cfg)
                items, errs = sources.collect(feeds, self._progress)
                self.db.upsert_items(items)
                warnings += [f"RSS 실패 — {e}" for e in errs]
                if len(errs) >= max(5, len(feeds) // 2) and not failures.online():  # 모으는 도중에 끊김
                    return self._offline(warnings, "인터넷이 끊겨서 이번엔 거의 못 모았어요. 연결되면 다시 모을게요")
            if make_brief:
                self._progress(f"브리핑 작성 중 ({llm.provider_name(self.cfg)})")
                date, md, payload = briefing.make_briefing(self.cfg, self.db)
                try:
                    notes += funnel.warnings(self.db, payload.get("stats") or {}, date)
                except Exception:
                    log.exception("평소와 견주기 실패")
                if warnings:
                    md += "\n\n---\n수집 경고\n" + "\n".join(f"- {w}" for w in warnings)
                if notes:
                    md += "\n\n---\n수집 상태\n" + "\n".join(f"- {w}" for w in notes)
                self.db.save_briefing(date, md, json.dumps(payload, ensure_ascii=False))
                self._pending_notes = []  # 브리핑에 실렸다 — 실패하면 다음 시도에 다시 붙인다
                discovery.ledger.remember_verdicts(self.db, payload["items"], date)  # 발굴 탭에도 같은 추천 이유
                atomic_write_text(config.BRIEFING_DIR / f"{date}.md", md)
                self.notify("briefing", "브리핑이 준비됐어요")
            self._progress("완료" + (f" (경고 {len(warnings)}개)" if warnings else ""))
            if self._closed:  # 사용자가 창을 닫은 것 — 몰래 다시 켜지 않고, 다시 모을지 묻는다
                self.notify("chrome_closed", f"{failures.missed(list(dict.fromkeys(self._closed)))} 이번에 못 모았어요")
        except Exception as e:
            log.exception("실행 실패")
            reason = failures.why(e, self.cfg)
            warnings.append(reason)
            self._progress(f"실패: {reason}")
            self.notify("error", f"브리핑을 못 만들었어요: {reason}")
        finally:
            for n in notes:
                log.info("수집 상태: %s", n)
            self.state.update(running=False, warnings=warnings, notes=list(notes),
                              last_run=datetime.now().strftime("%H:%M"))
            self.lock.release()

    def _offline(self, warnings, text):
        """인터넷이 없어서 멈춤: 경고는 한 줄로, 브리핑은 만들지 않고, 아침 자동 수집이면 연결되면 다시 (morning_loop)."""
        log.warning(text)
        warnings[:] = [text]
        self.offline_retry = True
        self._progress("인터넷 연결을 기다리는 중")
        self.notify("offline", text)

    def run_full(self, force=False, blocking=False, make_brief=True, collect=True):
        """collect=False면 수집 없이 저장된 데이터로 브리핑만 다시 만든다."""
        if not self.lock.acquire(blocking=False):
            return False
        if blocking:
            self._run(make_brief, collect)
        else:
            threading.Thread(target=self._run, args=(make_brief, collect), daemon=True).start()
        return True

    def morning_tick(self, now):
        """지정 시각이 지났는데 오늘 브리핑이 없으면 실행. 인터넷이 없으면 연결될 때까지 기다렸다가 (몇 분이 걸려도) 그때 모은다.
        모으다 끊겼으면 연결되면 다시 (하루 RETRY_OFFLINE번까지). 반환: 실행했나."""
        after = self.cfg.get("schedule", {}).get("briefing_after", "09:00")
        if now.strftime("%H:%M") < after or self.db.briefing_for(now.strftime("%Y-%m-%d")) or self.state["running"]:
            return False
        retry = self.offline_retry and self._retries < RETRY_OFFLINE
        if self._tried == now.date() and not retry:
            return False  # 실패해도 자동 실행은 하루 한 번만 (인터넷이 끊겨 멈춘 건 빼고)
        if not failures.online():
            if self.state["status"] != "인터넷 연결을 기다리는 중":
                self._progress("인터넷 연결을 기다리는 중")
            return False
        self._retries = self._retries + 1 if self._tried == now.date() else 0
        self._tried = now.date()
        self.offline_retry = False
        return self.run_full()

    def list_tick(self, now):
        """앱이 켜져 있으면 낮에도 X 리스트만 가볍게 읽는다 ([x] list_every_hours마다, 0이면 끔). 반환: 시작했나.
        리스트 멤버 250명이면 하루 글이 5천 개가 넘어, 아침 한 번으로는 스크롤 상한에 막혀 앞 시간이 빠졌다
        (2026-12-02: 12/01 09:58~19:10). Claude는 쓰지 않는다. 아침 수집이 곧 돌 때는 비켜 준다."""
        xcfg = self.cfg.get("x", {})
        every = float(xcfg.get("list_every_hours", LIST_EVERY_HOURS) or 0)
        if every <= 0 or not x.list_id(xcfg.get("list_url")) or self.state["running"]:
            return False
        after = self.cfg.get("schedule", {}).get("briefing_after", "09:00")
        morning_due = self._tried != now.date() or (self.offline_retry and self._retries < RETRY_OFFLINE)
        if now.strftime("%H:%M") >= after and not self.db.briefing_for(now.strftime("%Y-%m-%d")) and morning_due:
            return False  # 오늘 아침 수집이 아직 돌 차례 — 그게 리스트까지 읽는다 (AI 실패로 멈췄으면 리스트는 계속)
        if time.time() - self._list_tried < every * 3600:
            return False  # 실패했어도 every마다 한 번만 시도
        seen = accounts.list_seen(self.cfg)
        if seen and datetime.now(timezone.utc) - seen < timedelta(hours=every):
            return False
        if not failures.online() or not self.lock.acquire(blocking=False):
            return False
        self._list_tried = time.time()
        self.state["running"] = True  # 아침 수집(morning_tick)은 끝날 때까지 기다린다
        threading.Thread(target=self._run_list, daemon=True).start()
        return True

    def _run_list(self):
        status = self.state["status"]
        try:
            port = int(self.cfg.get("chrome", {}).get("port", 9333))
            chrome.ensure_chrome(port)
            since = material.window_start(self.db).isoformat()
            gaps = []

            def run(ctx):
                if self._minimizing():
                    chrome.set_minimized(ctx.pages[0] if ctx.pages else ctx.new_page(), True)
                gaps.extend(social.read_x_list(ctx, self.cfg, self.db, since, self._progress))
            self._with_browser(port, run)
            self._pending_notes += gaps
        except NeedLogin as e:
            log.info("낮 리스트 읽기 건너뜀: %s", e)  # 로그인 경고는 아침 수집이 한다
        except Exception:
            log.exception("낮 리스트 읽기 실패")
        finally:
            self.state.update(running=False, status=status)
            self.lock.release()

    def morning_loop(self):
        """앱이 켜져 있는 동안 1분마다 morning_tick, 그 사이 list_tick."""
        while True:
            try:
                if not self.morning_tick(datetime.now()):
                    self.list_tick(datetime.now())
            except Exception:
                log.exception("스케줄 확인 실패")
            time.sleep(60)
