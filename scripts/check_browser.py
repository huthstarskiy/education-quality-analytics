"""Дополнительная проверка внешнего вида в Chromium (нужен Playwright)."""

import argparse
import os
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from playwright.sync_api import sync_playwright


def wait_for_server(url, attempts=40):
    opener = build_opener(ProxyHandler({}))
    for _ in range(attempts):
        try:
            with opener.open(url + "/health", timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(.25)
    raise RuntimeError("Сервер не запустился")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", required=True, help="Интерпретатор с зависимостями приложения")
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--output", default="browser_checks")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    url = "http://127.0.0.1:8089"
    with tempfile.TemporaryDirectory() as instance:
        env = os.environ.copy()
        env.update(EDUQUALITY_INSTANCE=instance, EDUQUALITY_DEMO="1", EDUQUALITY_HTTPS="0")
        # Не раскрываем ссылку на интерпретатор: она указывает на виртуальное окружение.
        process = subprocess.Popen([str(Path(args.python).absolute()), str(root / "main.py"), "--port", "8089"],
                                   cwd=root, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            try:
                wait_for_server(url)
            except RuntimeError:
                if process.poll() is not None and process.stderr:
                    print(process.stderr.read().decode(errors="replace"))
                raise
            with sync_playwright() as runtime:
                browser = runtime.chromium.launch(executable_path=args.chromium, headless=True,
                                                  args=["--no-sandbox", "--no-proxy-server"])
                desktop = browser.new_page(viewport={"width": 1440, "height": 960}, device_scale_factor=1)
                errors = []
                desktop.on("pageerror", lambda exc: errors.append(str(exc)))
                desktop.goto(url + "/login", wait_until="networkidle")
                desktop.screenshot(path=str(output / "login.png"))
                desktop.get_by_role("button", name="Аналитик", exact=True).click()
                desktop.get_by_role("button", name="Войти", exact=False).click()
                desktop.wait_for_url(url + "/")
                desktop.locator(".js-plotly-plot").first.wait_for(timeout=20000)
                desktop.screenshot(path=str(output / "dashboard.png"), full_page=True)
                desktop.screenshot(path=str(output / "dashboard_viewport.png"))
                for path, filename in (("/forecast", "forecast.png"), ("/compare", "comparison.png"), ("/models", "models.png"), ("/lab", "lab.png")):
                    desktop.goto(url + path, wait_until="networkidle")
                    desktop.screenshot(path=str(output / filename), full_page=True)
                mobile = browser.new_page(viewport={"width": 375, "height": 812}, device_scale_factor=1)
                mobile.goto(url + "/login", wait_until="networkidle")
                mobile.get_by_role("button", name="Наблюдатель", exact=True).click()
                mobile.get_by_role("button", name="Войти", exact=False).click()
                mobile.wait_for_url(url + "/")
                mobile.locator(".js-plotly-plot").first.wait_for(timeout=20000)
                mobile.screenshot(path=str(output / "mobile.png"), full_page=True)
                width = mobile.evaluate("document.documentElement.scrollWidth")
                if width > 375:
                    raise AssertionError(f"Горизонтальная прокрутка страницы: {width}")
                mobile.get_by_role("button", name="Открыть меню").click()
                if not mobile.locator("body.menu-open").count():
                    raise AssertionError("Мобильное меню не открылось")
                mobile.keyboard.press("Escape")
                if errors:
                    raise RuntimeError("Ошибки JavaScript: " + "; ".join(errors))
                browser.close()
            print(f"Снимки интерфейса: {output}")
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
            if process.stderr:
                process.stderr.close()


if __name__ == "__main__":
    main()
