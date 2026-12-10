"""큰 말풍선·패널을 어디에 띄울지 (화면 좌표 계산만 — 창은 popme/app.py, 꼬리 그리기는 popme/pet.py).

캐릭터가 있는 모니터의 작업 영역 안에서 위 → 아래 → 왼쪽 → 오른쪽 차례로 자리가 되는 쪽을 고른다.
예전엔 늘 머리 위였고 모자라면 화면 맨 위에 눌러 붙여 캐릭터를 덮었다. 작업 영역도 주 모니터 것만 써서,
둘째 모니터에 둔 캐릭터의 말풍선이 첫 모니터에 뜨고 꼬리만 길게 늘어났다 (2026-12-10)."""
from typing import NamedTuple


class Place(NamedTuple):
    x: int          # 창 왼쪽 위
    y: int
    side: str       # 캐릭터에서 본 창의 방향: "above" | "below" | "left" | "right"
    base: tuple     # 꼬리 밑변의 가운데 (창 가장자리 위의 점)
    tip: tuple      # 꼬리 끝 (캐릭터 몸의 점)


SIDES = ("above", "below", "left", "right")


def _clamp(v, lo, hi):
    return max(lo, min(v, hi))  # 창이 영역보다 크면 lo(왼쪽·위)에 맞춘다 — 닫기 단추가 보이게


def place(size, pet, work, s):
    """size: 창 (w, h). pet: 캐릭터 그림 영역 (left, top, right, bottom). work: 그 모니터의 작업 영역. s: 배율(DPI/96).
    전부 화면 px. 자리가 되는 쪽이 없으면 남는 자리가 가장 넉넉한 쪽으로 (작업 영역 안으로 맞춘다)."""
    w, h = size
    left, top, right, bottom = pet
    wl, wt, wr, wb = work
    px = right - left
    gap, edge = int(16 * s), int(30 * s)
    head = (int(right - px * 0.40), int(bottom - px * 0.80))  # 머리 왼쪽 위
    tips = {"above": head, "below": (int(right - px * 0.50), int(bottom - px * 0.04)),
            "left": (int(right - px * 0.86), int(bottom - px * 0.45)), "right": (int(right - px * 0.14), int(bottom - px * 0.45))}
    # 위·아래는 머리 위로 조금 걸치게(예전 자리), 옆은 몸 높이에 맞춰
    over_x = _clamp(head[0] + int(40 * s) - w, wl, wr - w)
    beside_y = _clamp(tips["left"][1] - h // 3, wt, wb - h)
    spot = {"above": (over_x, head[1] - gap - h), "below": (over_x, bottom + gap),
            "left": (left - gap - w, beside_y), "right": (right + gap, beside_y)}
    room = {"above": head[1] - gap - wt - h, "below": wb - bottom - gap - h,   # 남는 자리 (음수면 모자람)
            "left": left - gap - wl - w, "right": wr - right - gap - w}
    side = next((d for d in SIDES if room[d] >= 0), None) or max(SIDES, key=lambda d: room[d])
    x, y = _clamp(spot[side][0], wl, wr - w), _clamp(spot[side][1], wt, wb - h)
    tip = tips[side]
    if side == "above":
        base = (_clamp(head[0] - int(6 * s), x + edge, x + w - edge), y + h)
    elif side == "below":
        base = (_clamp(tip[0], x + edge, x + w - edge), y)
    elif side == "left":
        base = (x + w, _clamp(tip[1], y + edge, y + h - edge))
    else:
        base = (x, _clamp(tip[1], y + edge, y + h - edge))
    return Place(x, y, side, base, tip)


def tail_points(base, side, tip, hw, inset):
    """꼬리 삼각형의 세 점 [밑변 두 점, 끝]. base·tip은 같은 좌표계. hw: 밑변 반 너비, inset: 창 안으로 파고드는 깊이
    (테두리를 덮어 창과 이어져 보이게)."""
    bx, by = base
    if side == "above":      # 창이 위 — 밑변은 창 아래 가장자리
        return [(bx - hw, by - inset), (bx + hw, by - inset), tip]
    if side == "below":
        return [(bx - hw, by + inset), (bx + hw, by + inset), tip]
    if side == "left":       # 창이 왼쪽 — 밑변은 창 오른쪽 가장자리
        return [(bx - inset, by - hw), (bx - inset, by + hw), tip]
    return [(bx + inset, by - hw), (bx + inset, by + hw), tip]


def speech_spot(window_side, pet, work, s):
    """한 줄 말풍선을 어디서 말하나: "above"(머리 위) | "left"(몸 왼쪽 옆) | "right"(몸 오른쪽 옆).
    window_side: 열려 있는 큰 말풍선·패널의 방향 (없으면 None). 머리 위 말풍선은 머리에서 왼쪽으로 뻗는다 —
    창이 머리 위에 있으면 왼쪽 옆으로, 창이 왼쪽에 있으면 오른쪽 옆으로 비킨다 (자리가 없으면 머리 위 그대로)."""
    if window_side == "above":
        return "left"
    if window_side == "left" and work[2] - pet[2] >= int(280 * s):  # 한 줄 말풍선 최대 너비(글 210 + 여백·꼬리)
        return "right"
    return "above"
