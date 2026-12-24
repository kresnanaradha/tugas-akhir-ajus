import time
from urllib.parse import urlsplit, urlunsplit

from playwright.sync_api import sync_playwright
from playwright_stealth import Stealth

from .base import MeetBotBase


def _web_client_url(url: str) -> str:
    parts = urlsplit(url)
    path = parts.path.replace("/j/", "/wc/join/", 1)
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))


_MAX_JOIN_ATTEMPTS = 3
_ENDED_PHRASES = (
    "meeting has been ended by host",
    "host has ended this meeting",
    "this meeting has ended",
    "you have been removed from the meeting",
    "removed by the host",
)


class ZoomBot(MeetBotBase):
    def join(self) -> str:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=False,
                args=[
                    "--auto-accept-this-tab-capture",
                    f"--auto-select-tab-capture-source-by-title={self.secret_id}",
                    "--autoplay-policy=no-user-gesture-required",
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-unsafe-swiftshader",
                ],
            )
            last_error = None
            for attempt in range(1, _MAX_JOIN_ATTEMPTS + 1):
                try:
                    self._attempt_join(browser)
                    break
                except Exception as e:
                    last_error = e
                    print(f"[ZoomBot] join attempt {attempt}/{_MAX_JOIN_ATTEMPTS} failed: {e}")
                    if attempt < _MAX_JOIN_ATTEMPTS:
                        time.sleep(5)
            else:
                browser.close()
                raise last_error

            try:
                self.page.locator("button", has_text="Join Audio by Computer").first.click(timeout=8000)
            except Exception:
                pass

            try:
                out_path = self.record()
            finally:
                try:
                    self.page.locator("button", has_text="Leave").first.click(timeout=1500)
                    self.page.locator("button", has_text="Leave Meeting").first.click(timeout=1500)
                except Exception:
                    pass
                browser.close()
            return out_path

    def meeting_state(self) -> str:
        text = self.page.locator("body").inner_text(timeout=2000).lower()
        if any(phrase in text for phrase in _ENDED_PHRASES):
            return "ended"
        return "active"

    def _attempt_join(self, browser) -> None:
        context = browser.new_context(
            viewport={"width": 1280, "height": 720},
            ignore_https_errors=True,
            permissions=["camera", "microphone"],
        )
        Stealth(iframe_content_window=False, media_codecs=False, chrome_runtime=True).apply_stealth_sync(context)
        self.page = context.new_page()
        self.page.on("crash", lambda: print("[ZoomBot] page CRASHED"))
        self.page.on("close", lambda: print("[ZoomBot] page closed"))
        self.page.on("pageerror", lambda exc: print(f"[ZoomBot] page error: {exc}"))
        self.page.on("console", lambda msg: print(f"[ZoomBot] console.{msg.type}: {msg.text}"))
        context.on("close", lambda: print("[ZoomBot] context closed"))
        browser.on("disconnected", lambda: print("[ZoomBot] browser disconnected"))

        self.page.goto(_web_client_url(self.url), wait_until="domcontentloaded")

        try:
            accept = self.page.locator("button", has_text="Accept Cookies").first
            if accept.is_visible(timeout=2500):
                accept.click(force=True)
        except Exception:
            pass

        try:
            self.page.wait_for_selector('input[type="text"]', timeout=30000)
            self.page.fill('input[type="text"]', self.name)

            self.page.wait_for_timeout(6000)

            def click_toggle(selector: str, label: str) -> bool:
                try:
                    self.page.locator(selector).click(timeout=3000)
                    return True
                except Exception:
                    try:
                        self.page.locator("button", has_text=label).first.click(timeout=3000)
                        return True
                    except Exception:
                        return False

            def toggle_off(selector: str, click_label: str, off_label: str, name: str) -> None:
                click_toggle(selector, click_label)
                try:
                    label = self.page.locator(selector).get_attribute("aria-label", timeout=2000) or ""
                    if off_label not in label.lower():
                        self.page.wait_for_timeout(2000)
                        click_toggle(selector, click_label)
                        label = self.page.locator(selector).get_attribute("aria-label", timeout=2000) or ""
                    if off_label not in label.lower():
                        print(f"[ZoomBot] could not confirm {name} is off (aria-label: {label!r})")
                except Exception as e:
                    print(f"[ZoomBot] {name} toggle check failed: {e}")

            toggle_off("#preview-audio-control-button", "Mute", "unmute", "mic")
            toggle_off("#preview-video-control-button", "Stop Video", "start video", "camera")

            self.page.locator("button", has_text="Join").first.click()
        except Exception:
            context.close()
            raise RuntimeError("Could not find the Zoom web client join form")

        deadline = time.time() + 60
        admitted = False
        while time.time() < deadline:
            body_text = self.page.locator("body").inner_text()
            if "participants" in body_text.lower():
                admitted = True
                break
            time.sleep(2)
        if not admitted:
            context.close()
            raise RuntimeError("Not admitted to the Zoom meeting within timeout")
