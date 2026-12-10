"""SNS 수집 단계 (X·Threads): 볼 계정 고르기 → 전용 Chrome으로 읽기 → 중간 저장 → 발굴 → 후보 프로필 확인.
페이지를 어떻게 읽는지는 popme/collectors/x.py·threads.py, 언제 무엇을 같이 돌리는지는 popme/jobs.py."""
import logging

from popme import accounts, discovery, fieldscale, material
from popme.collectors import NeedLogin, threads, x

log = logging.getLogger(__name__)
COLLECTORS = {"x": x, "threads": threads}  # 발굴 후보 프로필을 열 수집기


class Saver:
    """수집 페이지마다 부르는 중간 저장 (on_batch). 계정 규모(users)는 바뀐 것만 저장한다 — 예전엔 페이지마다 그때까지
    모은 계정 전부를 다시 저장해서(수백~천여 명 × 페이지 30개) 쓰기가 제곱으로 늘었다. flush(): 남은 것 저장."""

    def __init__(self, db, users):
        self.db, self.users, self.saved = db, users, {}

    def flush(self):
        fresh = {h: u for h, u in list(self.users.items()) if self.saved.get(h) != u}
        if fresh:
            self.db.upsert_profiles(list(fresh.values()))
            self.saved.update((h, dict(u)) for h, u in fresh.items())

    def __call__(self, batch):
        self.db.upsert_tweets(batch)
        self.flush()


def collect_x(ctx, cfg, db, notes, warnings, progress, fail):
    """X: 볼 계정 고르기 → 계정 페이지·검색·리스트 읽기 → 리스트 정리 → 발굴 → 후보 확인. 실패는 warnings에 한 줄로 (밖으로 안 나간다).
    notes: 수집 상태(빠진 구간 등). fail(무엇, 오류) → 경고 문구."""
    try:
        since = material.window_start(db).isoformat()  # 이보다 오래된 글까지 내려오면 스크롤 멈춤
        # 30개가 넘으면 관심사 계정은 돌아가며 — 그 계정들은 지난번에 본 시각까지 내려 본다 (since_by)
        handles, since_by = accounts.x_plan(cfg, db, since, gaps=notes)
        users = {}  # 응답에 실려 오는 계정 규모 (발굴 인기 기준용)
        visited = []  # 실제로 글을 받아 온 계정 — 로그인이 풀리거나 창이 닫혀 못 본 계정은 「봤다」로 남기지 않는다
        saver = Saver(db, users)
        meta = {}  # 리스트 이름 (리스트를 보면 채워진다)
        try:
            # 페이지 하나 볼 때마다 저장 — 중간에 Chrome이 닫혀도 모은 데까지는 남는다
            x.collect(ctx, cfg, handles, progress, since, users, on_batch=saver,
                      since_by=since_by, visited=visited, list_since=accounts.list_since(cfg, since),
                      list_meta=meta, gaps=notes)
        finally:
            accounts.mark_x_visited(visited)
        saver.flush()  # 새 글 없이 끝난 페이지의 계정 규모도
        sync_x_list(ctx, cfg, db, meta.get("name"), warnings, progress, fail)
        # 발굴은 이번에 연 계정만이 아니라 보는 계정 전체를 「이미 보는 계정」으로 (돌아가며 안 연 계정이 후보로 오르지 않게)
        discovery.pool.update(db, [a["handle"] for a in accounts.core_accounts(cfg, db)], cfg,
                              seeds=accounts.seed_handles(cfg))
        calibrate(cfg, db)
        check_candidates("x", ctx, cfg, db, notes, warnings, progress)
    except NeedLogin as e:
        warnings.append(str(e))
    except Exception as e:
        log.exception("X 실패")
        warnings.append(fail("X", e))
    progress("X 완료")


def sync_x_list(ctx, cfg, db, name, warnings, progress, fail):
    """X 리스트를 보는 계정에 맞춘다 (넣기·빼기 합쳐 하루 LIST_ADD_PER_DAY개, accounts.list_todo). 실패해도 수집은 그대로
    (리스트에 없는 계정은 계정 페이지로 돌아가며 본다)."""
    adds, removes, name = accounts.list_todo(cfg, db, name)
    if not adds and not removes:
        return
    try:
        x.sync_list(ctx, adds, removes, name, lambda h, r: accounts.mark_list(cfg, h, r), progress)
    except NeedLogin as e:
        warnings.append(str(e))
    except Exception as e:
        log.exception("X 리스트 동기화 실패")
        warnings.append(fail("X 리스트에 계정 넣기", e))


def read_x_list(ctx, cfg, db, since, progress=lambda s: None):
    """낮에 X 리스트만 읽는다 (jobs.list_tick). since: UTC ISO. 반환: 빠진 구간 — 다음 브리핑의 수집 상태에 붙인다."""
    users, visited, gaps = {}, [], []
    saver = Saver(db, users)
    try:
        x.collect_list(ctx, cfg, accounts.list_since(cfg, since), users, saver, visited, {}, gaps, progress)
    finally:
        accounts.mark_x_visited(visited)
    saver.flush()
    return gaps


def collect_threads(ctx, cfg, db, notes, warnings, progress, fail):
    try:
        th_users = accounts.threads_accounts(cfg, db)
        since = material.window_start(db).isoformat()
        users = {}  # 계정 페이지에 실려 오는 팔로워 수 (발굴 인기 기준용)
        saver = Saver(db, users)
        threads.collect(ctx, cfg, th_users, progress, since, users, on_batch=saver)
        saver.flush()  # 새 글 없이 끝난 페이지의 계정 규모도
        discovery.pool.update_threads(db, th_users, cfg)
        check_candidates("threads", ctx, cfg, db, notes, warnings, progress)
    except NeedLogin as e:
        warnings.append(str(e))
    except Exception as e:
        log.exception("Threads 실패")
        warnings.append(fail("Threads", e))
    progress("Threads 완료")


def calibrate(cfg, db):
    """분야 발굴 기준 보정 (popme/fieldscale.py): 매주, 또는 기준이 아직 없는 관심사가 있으면 바로 — 방금 모은 계정 팔로워로."""
    try:
        if fieldscale.due() or fieldscale.missing(cfg):
            done = fieldscale.calibrate(db, cfg)
            if done:
                log.info("분야 발굴 기준 보정: %s", ", ".join(done))
    except Exception:
        log.exception("분야 발굴 기준 보정 실패")


def check_candidates(platform, ctx, cfg, db, notes, warnings, progress):
    """발굴 1·2단계: 팔로워 기준 → 필요한 후보만 프로필을 한 번 열어 (팔로워·)꾸준함 확인 → 승인 계정 점검."""
    try:
        discovery.checks.evaluate(db, cfg, platform)
        todo = discovery.checks.needs_check(db, cfg, platform)
        if todo:
            users = {}
            collector = COLLECTORS[platform]
            names = [h.split("/", 1)[-1] for h in todo]
            db.upsert_tweets(collector.check_profiles(ctx, names, progress, users))
            db.upsert_profiles(users.values())
            db.mark_checked(todo)
            discovery.checks.evaluate(db, cfg, platform)
        discovery.checks.review(db, cfg, platform)
    except NeedLogin as e:
        warnings.append(str(e))
    except Exception as e:
        log.exception("발굴 후보 확인 실패")
        notes.append(f"발굴 후보 확인 실패 ({platform}): {e}")  # 발굴 탭에만 영향
