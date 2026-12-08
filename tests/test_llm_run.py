"""AI CLI 호출 (popme/llm.py): 시간이 넘으면 손자 프로세스까지 끝내기, Gemini 시스템 프롬프트 파일은 호출마다 따로."""
import sys
import time

import pytest

from popme import llm


@pytest.mark.skipif(sys.platform != "win32", reason="cmd.exe → 손자 프로세스 구조는 Windows")
def test_timeout_kills_grandchild(tmp_path):
    """.cmd가 띄운 손자 프로세스가 출력을 쥐고 있어도 시간 안에 끝난다 (예전엔 손자가 끝날 때까지 멈췄다)."""
    slow = tmp_path / "slow.cmd"
    slow.write_text(f'@"{sys.executable}" -c "import time; time.sleep(60)"\r\n', encoding="utf-8")
    t = time.time()
    with pytest.raises(llm.subprocess.TimeoutExpired):
        llm._run([str(slow)], "", 2, str(tmp_path))
    assert time.time() - t < 20


def test_gemini_system_file_per_call(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "find_gemini", lambda cfg: "gemini")
    seen = []

    def fake_run(cmd, input, timeout, cwd, env=None):
        path = env["GEMINI_SYSTEM_MD"]
        seen.append((path, open(path, encoding="utf-8").read()))
        return llm.subprocess.CompletedProcess(cmd, 0, '{"response": "ok"}', "")
    monkeypatch.setattr(llm, "_run", fake_run)
    assert llm.ask({"llm": {"provider": "gemini"}}, "지시 A", "p") == "ok"
    assert llm.ask({"llm": {"provider": "gemini"}}, "지시 B", "p") == "ok"
    (a, ta), (b, tb) = seen
    assert a != b and (ta, tb) == ("지시 A", "지시 B")
    assert not list((llm.config.DATA_DIR / "llm-empty-gemini" / ".gemini").glob("system-*.md"))


def test_login_and_limit_words():
    assert llm.is_login("Invalid API key · Please run /login") and llm.is_login("401 Unauthorized")
    assert not llm.is_login("KeyError: 'author'") and not llm.is_login("id 14012")


def _claude_calls(monkeypatch, outputs):
    """Claude 호출 명령을 모은다. outputs: 차례로 돌려줄 (returncode, stdout, stderr)."""
    monkeypatch.setattr(llm, "find_claude", lambda cfg: "claude")
    seen, left = [], list(outputs)

    def fake_run(cmd, input, timeout, cwd, env=None):
        seen.append(cmd)
        code, out, err = left.pop(0) if left else (0, "ok", "")
        return llm.subprocess.CompletedProcess(cmd, code, out, err)
    monkeypatch.setattr(llm, "_run", fake_run)
    return seen


def _effort(cmd):
    return cmd[cmd.index("--effort") + 1] if "--effort" in cmd else None


def test_claude_effort_is_pinned_not_inherited(monkeypatch):
    """2026-12-07~08: Claude Code 설정(Opus 5.5 xhigh)을 그대로 따라가 브리핑이 세 번 10분을 넘겼다.
    POPME는 추론 강도를 직접 넘긴다 — 기본 medium, [llm] effort로 바꿀 수 있고, 이 호출만 바꿀 수도 있다."""
    seen = _claude_calls(monkeypatch, [])
    llm.ask({}, "s", "p")
    llm.ask({"llm": {"effort": "High"}}, "s", "p")
    llm.ask({"llm": {"effort": "아주 세게"}}, "s", "p")  # 모르는 값은 기본으로
    llm.ask({"llm": {"effort": "high"}}, "s", "p", effort="low")
    assert [_effort(c) for c in seen] == ["medium", "high", "medium", "low"]


def test_old_claude_without_effort_flag_still_works(monkeypatch):
    seen = _claude_calls(monkeypatch, [(1, "", "error: unknown option '--effort'"), (0, "답", "")])
    assert llm.ask({}, "s", "p") == "답"
    assert _effort(seen[0]) == "medium" and _effort(seen[1]) is None
