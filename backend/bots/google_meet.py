import os
import re
import time

from playwright.sync_api import sync_playwright
from playwright_stealth import Stealth

from .base import MeetBotBase

_CONTINUE_WITHOUT_DEVICES = re.compile("Continue without microphone and camera", re.I)
_JOIN_BUTTON_TEXTS = ["Ask to join", "Join now"]
_NAME_INPUT = 'input[type="text"]'
_ADMITTED_SELECTOR = 'button[aria-label^="Leave call"]'
_CANT_JOIN_TEXT = "You can't join this video call"
_WAITING_TEXT = "Please wait until a meeting host brings you into the call"
_MAX_JOIN_ATTEMPTS = 3
_ENDED_PHRASES = ("return to home screen", "you've been removed", "you left the meeting", "call has ended", "meeting has ended")
_ALONE_PHRASE = "you're the only one here"
_ADMIT_WAIT_SECONDS = 60
_POPUP_CLOSE = 'button[aria-label="Close"], button[aria-label="Tutup"], button[aria-label="Dismiss"]'


def _close(context) -> None:
    (context.browser or context).close()


class GoogleMeetBot(MeetBotBase):
    def join(self) -> str:
        profile_dir = os.getenv("GOOGLE_PROFILE_DIR")
        auth_state_path = os.getenv("GOOGLE_AUTH_STATE_PATH", "auth/google.json")
        if not profile_dir and not os.path.exists(auth_state_path):
            raise RuntimeError(
                f"No saved Google session at {auth_state_path} - run "
                "`python -m bots.google_login` once to log in and create it."
            )

        with sync_playwright() as p:
            launch = dict(
                headless=False,
                args=[
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-first-run-ui",
                    "--disable-default-browser-promo",
                    "--disable-default-apps",
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--window-size=1280,800",
                    "--auto-accept-this-tab-capture",
                    "--autoplay-policy=no-user-gesture-required",
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-unsafe-swiftshader",
                ],
                ignore_default_args=["--mute-audio", "--enable-automation"],
            )
            view = dict(viewport={"width": 1280, "height": 720}, ignore_https_errors=True)
            if profile_dir:
                context = p.chromium.launch_persistent_context(profile_dir, **launch, **view)
            else:
                context = p.chromium.launch(**launch).new_context(storage_state=auth_state_path, **view)

            Stealth(iframe_content_window=False, media_codecs=False).apply_stealth_sync(context)
            self.page = context.pages[0] if context.pages else context.new_page()

            admitted = False
            last_error = None
            for attempt in range(1, _MAX_JOIN_ATTEMPTS + 1):
                try:
                    admitted = self._attempt_join()
                    if admitted:
                        break
                    last_error = "Not admitted to the meeting within timeout"
                except Exception as e:
                    last_error = str(e)

            if not admitted:
                _close(context)
                raise RuntimeError(last_error or "Could not join the meeting")

            try:
                self._dismiss_popups()
                out_path = self.record()
            finally:
                if not profile_dir:
                    try:
                        context.storage_state(path=auth_state_path)
                    except Exception as e:
                        print(f"[google-meet] gagal menyimpan sesi: {e}")
                _close(context)
            return out_path

    def meeting_state(self) -> str:
        text = self.page.locator("body").inner_text(timeout=2000).lower()
        if any(phrase in text for phrase in _ENDED_PHRASES):
            return "ended"
        if _ALONE_PHRASE in text:
            return "alone"
        return "active"

    def _dismiss_popups(self) -> None:
        self.page.wait_for_timeout(2500)
        for _ in range(3):
            try:
                self.page.keyboard.press("Escape")
                buttons = self.page.locator(_POPUP_CLOSE)
                for i in range(buttons.count()):
                    if buttons.nth(i).is_visible():
                        buttons.nth(i).click(timeout=1000)
            except Exception:
                pass
            self.page.wait_for_timeout(700)

    def _attempt_join(self) -> bool:
        self.page.goto(self.url, wait_until="domcontentloaded")

        try:
            continue_btn = self.page.locator("button", has_text=_CONTINUE_WITHOUT_DEVICES).first
            continue_btn.wait_for(state="visible", timeout=8000)
            continue_btn.click()
            continue_btn.wait_for(state="hidden", timeout=5000)
        except Exception:
            pass

        try:
            name_input = self.page.locator(_NAME_INPUT).first
            name_input.wait_for(state="visible", timeout=8000)
            name_input.fill(self.name)
        except Exception:
            pass

        joined_click = False
        for text in _JOIN_BUTTON_TEXTS:
            btn = self.page.locator("button", has_text=re.compile(text, re.I)).first
            try:
                btn.wait_for(state="visible", timeout=5000)
                btn.click()
                joined_click = True
                break
            except Exception:
                continue
        if not joined_click:
            raise RuntimeError('Could not find "Ask to join" / "Join now" button')

        deadline = time.time() + _ADMIT_WAIT_SECONDS
        while time.time() < deadline:
            try:
                body_text = self.page.evaluate("document.body.innerText")
                if _CANT_JOIN_TEXT in body_text:
                    return False
                if _WAITING_TEXT not in body_text and self.page.locator(_ADMITTED_SELECTOR).first.is_visible(timeout=500):
                    return True
            except Exception:
                return False
            time.sleep(2)
        return False
