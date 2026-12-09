import json
import random
import time

from popme import config


# 수집 경로 (tweets.via 접두어). 읽는 쪽(briefing 재료 구획, discovery, funnel)은 이 이름으로 고른다.
VIA_X_USER, VIA_X_SEARCH, VIA_X_CHECK, VIA_X_LIST = "user:", "search:", "check:", "list:"
VIA_TH_USER, VIA_TH_SEARCH, VIA_TH_TAG, VIA_TH_CHECK = "th-user:", "th-search:", "th-tag:", "th-check:"


class NeedLogin(Exception):
    """전용 Chrome에서 로그인이 풀렸거나 차단 신호가 보임 → 즉시 중단하고 사용자에게 알림."""


def reached_since(posts, owner, since):
    """프로필 주인 글 중 since보다 오래된 게 3개 이상 보이면 그 아래는 볼 필요가 없다.
    고정글은 오래돼도 맨 위에 뜨므로 1~2개는 여유로 둔다. created_at·since는 UTC ISO 문자열."""
    owner = owner.lower()
    old = sum(1 for p in posts if (p.get("author") or "").lower() == owner
              and p.get("created_at") and p["created_at"] < since)
    return old >= 3


def dump_raw(kind: str, name: str, data, keep: int = 30):
    """파서가 깨졌을 때 고칠 수 있도록 최근 원본 응답만 남긴다."""
    d = config.RAW_DIR / kind  # 그때그때 (import 시점에 묶으면 테스트가 바꿔 끼운 폴더를 못 따라간다)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{int(time.time() * 1000)}_{name}.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8")
    files = sorted(d.glob("*.json"))
    for f in files[:-keep]:
        f.unlink(missing_ok=True)


def browse(page, url, responses, *, keep, blocked, settle, scrolls, scroll, pause, stop=lambda: False):
    """페이지 하나를 사람 속도로 읽는다: 응답 가로채기 → 열기 → 잠깐 기다림 → 막혔으면 NeedLogin → 스크롤 반복.
    keep(응답) → 참이면 responses에 넣는다. blocked(page) → 막혔으면 사용자에게 보일 문구, 아니면 None.
    settle·pause: 열고 나서·스크롤마다 기다리는 시간 범위(ms). scroll(page): 스크롤 한 번.
    stop(): 스크롤하기 전에 부른다 — 참이면 그만. 응답을 어떻게 푸는지는 부르는 쪽이 정한다. 반환: 실제 스크롤 횟수."""
    def handler(r):
        if keep(r):
            responses.append(r)

    page.on("response", handler)
    done = 0
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(random.uniform(*settle))
        msg = blocked(page)
        if msg:
            raise NeedLogin(msg)
        for _ in range(scrolls):
            if stop():
                break
            scroll(page)
            page.wait_for_timeout(random.uniform(*pause))
            done += 1
    finally:
        page.remove_listener("response", handler)
    return done
