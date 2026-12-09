"""수집·브리핑 실패를 사람 말로: 인터넷 확인, Chrome 창 닫힘 알아보기, 오류 → 짧은 이유."""
import json
import socket
import subprocess

from popme import llm
from popme.collectors import NeedLogin

# 수집 중 전용 Chrome 창이 닫혔을 때 남기는 경고 (앞부분으로 알아본다 — app.py가 「다시 모으기」 말풍선을 띄운다)
CHROME_CLOSED = "Chrome 창이 닫혀서"
# 인터넷 확인: 이름을 찾고(DNS) 연결까지 되는지 — 2026-10-20 아침 09:00에 인터넷이 끊겨 있었는데 그대로 모아서
# 출처 176곳 실패·X 「응답 구조가 바뀐 것 같아요」(오진)·묵은 자료로 만든 브리핑이 나왔다
NET_HOSTS = [("www.gstatic.com", 443), ("github.com", 443), ("www.naver.com", 443)]
OFFLINE = "인터넷이 끊겨서"


def online(timeout=4):
    """인터넷이 되나: 알려진 곳 중 하나라도 이름을 찾고 연결되면 참."""
    for host, port in NET_HOSTS:
        try:
            socket.create_connection((host, port), timeout=timeout).close()
            return True
        except OSError:
            continue
    return False


def missed(names):
    """「X·Threads는」「일정은」 — 받침에 맞는 조사까지 붙인 이름."""
    text = "·".join(names)
    last = text[-1]
    batchim = "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 > 0
    return text + ("은" if batchim else "는")


def chrome_closed(e):
    """수집 중에 사용자가 전용 Chrome 창을 닫아 Playwright 연결이 끊긴 오류인가."""
    s = str(e).lower()
    # ("disconnected"만 보면 인터넷 끊김 net::ERR_INTERNET_DISCONNECTED까지 걸려서 넣지 않는다)
    return any(k in s for k in ("has been closed", "target closed", "browser closed", "connection closed", "econnrefused"))


def why(e, cfg=None):
    """수집·브리핑 오류 → 사용자에게 보일 짧은 이유. 원문은 log.exception으로 남긴다. cfg: AI 이름을 쓸 설정 (없으면 기본 공급자)."""
    if isinstance(e, NeedLogin):
        return str(e)
    if isinstance(e, json.JSONDecodeError):  # AI 답이 두 번 다 JSON이 아니었다 ("Expecting ',' delimiter …")
        return "AI 답 형식이 깨졌어요. 「브리핑만 다시 만들기」를 눌러 주세요"
    s = str(e).lower()
    # AI 쪽 실패는 페이지·연결 오류보다 먼저 가른다 (claude 시간 초과 문구에도 "timed out"이 들어 있다)
    if "prompt is too long" in s or "context length" in s or "context window" in s:
        return "브리핑 자료가 너무 많아 AI가 받지 못했어요"
    if isinstance(e, subprocess.TimeoutExpired):
        return "AI가 브리핑을 너무 오래 써서 멈췄어요"
    if chrome_closed(e):
        return "Chrome 창이 닫혔어요"
    if "net::err_internet_disconnected" in s or "getaddrinfo" in s or "urlopen error" in s or "network" in s:
        return "인터넷 연결이 불안정했어요"
    if "net::err_aborted" in s:
        return "페이지를 여는 도중에 끊겼어요"
    if "timeout" in s or "timed out" in s:
        return "페이지가 너무 오래 걸렸어요"
    if llm.is_limit(s):  # config.load()를 다시 부르지 않는다 (설정 옮기기 같은 부수 효과가 있다)
        return f"{llm.provider_name(cfg or {})} 사용 한도에 걸렸어요. 한도가 풀리면 「브리핑만 다시 만들기」를 눌러 주세요"
    if llm.is_login(s):
        return "AI 로그인이 풀렸어요. 트레이 → 설정 → 브리핑 AI에서 로그인해 주세요"
    if "구조가 바뀐" in s:  # 수집기가 이미 사람 말로 쓴 경고
        return str(e).split(" (로그에")[0]
    return "알 수 없는 문제가 생겼어요 (popme.log에 자세히 남겼어요)"


def describe(what, e, cfg=None, closed=None):
    """수집 경고 한 줄 (사람 말). Chrome이 닫힌 거면 CHROME_CLOSED로 시작하고 closed(list)에 what을 남긴다 — 끝나고 「다시 모으기」.
    인터넷이 끊긴 거면 그렇게 말한다 (빈 응답을 「X 응답 구조가 바뀐 것 같아요」로 오진하지 않게). cfg: AI 이름을 쓸 설정."""
    if not online():
        return f"{OFFLINE} {missed([what])} 이번에 못 모았어요"
    if chrome_closed(e):
        if closed is not None:
            closed.append(what)
        return f"{CHROME_CLOSED} {missed([what])} 이번에 못 모았어요"
    return f"{what} 수집 실패: {why(e, cfg)}"
