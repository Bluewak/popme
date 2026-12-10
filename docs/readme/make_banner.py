"""README 배너 만들기: banner.html을 창 없는 Chrome으로 열어 banner.png로 찍는다.
    python docs/readme/make_banner.py
Playwright(앱이 이미 쓰는 패키지)와 PC의 Chrome을 쓴다. 글꼴은 popme/ui/fonts의 주아체, 그림은 기본 캐릭터."""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE.parents[1]  # 저장소 루트
SCALE = 1.5  # 1280×420 → 1920×630 (캐릭터 원본이 192px이라 더 키우면 흐려진다)


def main():
    html = (HERE / "banner.html").read_text(encoding="utf-8")
    html = html.replace("FONT_URL", (ROOT / "popme/ui/fonts/Jua-Regular.ttf").as_uri())
    html = html.replace("CHAR/", (ROOT / "popme/defaults/characters").as_uri() + "/")
    tmp = HERE / "_banner_filled.html"
    tmp.write_text(html, encoding="utf-8", newline="")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 420}, device_scale_factor=SCALE)
            page.goto(tmp.as_uri())
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(300)
            page.screenshot(path=str(HERE / "banner.png"))
            browser.close()
    finally:
        tmp.unlink(missing_ok=True)
    print("saved", HERE / "banner.png")


if __name__ == "__main__":
    main()
