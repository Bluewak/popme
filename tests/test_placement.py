"""큰 말풍선·패널을 어디에 띄우나 (popme/placement.py): 캐릭터가 있는 모니터 안에서, 자리가 되는 쪽으로, 캐릭터를 덮지 않게.
2026-12-10: 캐릭터가 화면 위쪽에 있으면 말풍선이 캐릭터를 덮었고, 둘째 모니터에 두면 말풍선이 첫 모니터에 떠 꼬리만 길게 늘어났다."""
import pytest

from popme import placement

S = 1.5
BUBBLE = (495, 450)   # 330×300 논리 px, 150%
PANEL = (630, 960)    # 420×640
MAIN = (0, 0, 2560, 1528)        # 주 모니터 작업 영역
SECOND = (2560, 0, 5120, 1392)   # 오른쪽 둘째 모니터
PX = 225


def pet(right, bottom):
    return (right - PX, bottom - PX, right, bottom)


def body(r):
    """그림 칸의 가장자리 12%는 비어 있다 — 머리 위 말풍선은 그 여백에 살짝 걸친다 (예전 자리 그대로)."""
    m = int(PX * 0.12)
    return (r[0] + m, r[1] + m, r[2] - m, r[3] - m)


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def win(p, size):
    return (p.x, p.y, p.x + size[0], p.y + size[1])


def test_above_when_there_is_room_matches_the_old_layout():
    """아래쪽 구석(기본 자리): 예전과 같은 자리 — 머리 위, 오른쪽으로 40px 걸치게."""
    r = pet(2548, 1528)
    p = placement.place(BUBBLE, r, MAIN, S)
    head_x, head_y = int(2548 - PX * 0.40), int(1528 - PX * 0.80)
    assert p.side == "above"
    assert (p.x, p.y) == (min(head_x + 60 - 495, 2560 - 495), head_y - 24 - 450)
    assert p.base == (head_x - 9, p.y + 450) and p.tip == (head_x, head_y)


def test_no_room_above_goes_below_without_covering_the_character():
    """스크린샷의 자리 (화면 왼쪽 위): 위가 모자라면 아래로."""
    r = pet(377, 308)
    p = placement.place(BUBBLE, r, MAIN, S)
    assert p.side == "below" and p.y >= 308 and not overlaps(win(p, BUBBLE), r)
    assert p.base[1] == p.y and p.x <= p.base[0] <= p.x + 495   # 꼬리 밑변은 창 위쪽 가장자리
    assert r[0] <= p.tip[0] <= r[2] and r[1] <= p.tip[1] <= r[3]


def test_tall_panel_goes_beside_when_neither_above_nor_below_fits():
    r = pet(1400, 800)  # 화면 가운데: 패널(960px)은 위도 아래도 안 들어간다
    p = placement.place(PANEL, r, MAIN, S)
    assert p.side == "left" and p.x + 630 <= r[0] and not overlaps(win(p, PANEL), r)
    assert p.base[0] == p.x + 630 and p.y <= p.base[1] <= p.y + 960  # 밑변은 창 오른쪽 가장자리
    q = placement.place(PANEL, pet(500, 800), MAIN, S)  # 왼쪽도 모자라면 오른쪽
    assert q.side == "right" and q.x >= 500 and q.base[0] == q.x


def test_stays_on_the_monitor_the_character_is_on():
    """둘째 모니터에 둔 캐릭터: 말풍선도 그 모니터 안에 (예전엔 첫 모니터로 끌려가 꼬리가 늘어났다)."""
    r = pet(4000, 1392)
    p = placement.place(BUBBLE, r, SECOND, S)
    assert p.side == "above" and SECOND[0] <= p.x and p.x + 495 <= SECOND[2]
    assert abs(p.base[0] - p.tip[0]) < 495 and abs(p.base[1] - p.tip[1]) < 60  # 꼬리는 짧다


@pytest.mark.parametrize("work", [MAIN, SECOND, (-1920, 0, 0, 1040)])  # 왼쪽에 붙인 모니터는 좌표가 음수
@pytest.mark.parametrize("size", [BUBBLE, PANEL])
def test_never_covers_the_character_and_never_leaves_the_monitor(work, size):
    for right in range(work[0] + PX, work[2] + 1, 211):
        for bottom in range(work[1] + PX, work[3] + 1, 173):
            r = pet(right, bottom)
            p = placement.place(size, r, work, S)
            w = win(p, size)
            assert work[0] <= w[0] and w[2] <= work[2] and work[1] <= w[1] and w[3] <= work[3], (r, p)
            assert not overlaps(w, body(r)), (r, p)


def test_when_nothing_fits_takes_the_roomiest_side_and_stays_on_screen():
    tiny = (0, 0, 700, 600)
    p = placement.place(PANEL, pet(400, 400), tiny, S)
    assert p.x >= 0 and p.y >= 0  # 넘치면 왼쪽 위에 맞춘다 (닫기 단추가 보이게)


@pytest.mark.parametrize("side, want", [
    ("above", [(87, 194), (113, 194), (50, 20)]),
    ("below", [(87, 206), (113, 206), (50, 20)]),
    ("left",  [(94, 187), (94, 213), (50, 20)]),
    ("right", [(106, 187), (106, 213), (50, 20)]),
])
def test_tail_points_open_onto_the_window_edge(side, want):
    """꼬리 삼각형: 밑변은 창 테두리를 살짝 파고들고(이어져 보이게), 끝은 캐릭터 쪽."""
    assert placement.tail_points((100, 200), side, (50, 20), hw=13, inset=6) == want


def test_work_area_is_the_monitor_under_the_point():
    """주 모니터 위의 점 → 그 점을 품는 작업 영역 (실제 Windows 호출)."""
    from popme import app
    w = app._work_area((100, 100))
    assert w[0] <= 100 < w[2] and w[1] <= 100 < w[3]
    far = app._work_area((10 ** 6, 10 ** 6))  # 어느 모니터에도 없는 점 → 가장 가까운 모니터
    assert far[2] > far[0] and far[3] > far[1]


def test_saved_spot_on_an_unplugged_monitor_falls_back_to_the_corner(monkeypatch):
    """둘째 모니터에 두고 끈 뒤 모니터를 뽑으면 캐릭터가 화면 밖에 떠 있었다 — 저장된 자리가 화면에 없으면 기본 구석으로."""
    from popme import app
    me = app.Api.__new__(app.Api)
    monkeypatch.setattr(app, "_load_ui_state", lambda: {"anchor": [4000, 900]})
    monkeypatch.setattr(app, "_on_screen", lambda pt: False)
    monkeypatch.setattr(app, "_work_area", lambda pt=None: (0, 0, 2560, 1528))
    assert me._pet_anchor(1.5) == (2560 - 12, 1528)
    monkeypatch.setattr(app, "_on_screen", lambda pt: True)
    assert me._pet_anchor(1.5) == (4000, 900)


@pytest.mark.parametrize("window_side, right, want", [
    (None, 1400, "above"),      # 창이 없으면 머리 위
    ("above", 1400, "left"),    # 창이 머리 위 → 몸 왼쪽 옆으로 비킨다 (예전 그대로)
    ("below", 1400, "above"),
    ("right", 1400, "above"),
    ("left", 1400, "right"),    # 창이 왼쪽 → 오른쪽 옆으로 (머리 위 말풍선은 왼쪽으로 뻗어 창을 덮는다)
    ("left", 2540, "above"),    # 오른쪽에 자리가 없으면 머리 위
])
def test_one_line_speech_keeps_off_the_open_window(window_side, right, want):
    assert placement.speech_spot(window_side, pet(right, 800), MAIN, S) == want


def test_speech_bubble_can_point_left():
    """오른쪽 옆 말풍선: 꼬리가 왼쪽(캐릭터 쪽)으로 — 몸통은 꼬리 오른쪽에."""
    from popme.bubble import Bubble
    r, l = Bubble("안녕하세요", 1.0, tail="right"), Bubble("안녕하세요", 1.0, tail="left")
    assert l.size == r.size and l.tip[0] < l.box[0] and r.tip[0] > r.box[2] and l.tip[1] == r.tip[1]
    assert l.frame(99, 0.0).size == l.size


def test_tail_can_be_cleared_before_the_character_window_is_up():
    """켜자마자 창을 닫는 경로(set_tail(None))는 캐릭터 창이 뜨기 전에도 탈 없이."""
    from popme.pet import PetWindow
    p = PetWindow.__new__(PetWindow)
    p._tail_cache, p.hwnd = None, None
    p.set_tail(None)
    assert p._tail is None and p._attached is None


def test_real_character_size_never_covered_either():
    """기본 캐릭터 크기(118 논리 px, 150% = 177px)로도 덮지 않는다."""
    px = 177
    for right in range(px, 2561, 149):
        for bottom in range(px, 1529, 131):
            r = (right - px, bottom - px, right, bottom)
            m = int(px * 0.12)
            for size in (BUBBLE, PANEL):
                p = placement.place(size, r, MAIN, S)
                assert not overlaps(win(p, size), (r[0] + m, r[1] + m, r[2] - m, r[3] - m)), (r, p)
