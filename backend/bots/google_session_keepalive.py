import os
import sys

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()

AUTH_STATE_PATH = os.getenv("GOOGLE_AUTH_STATE_PATH", "auth/google.json")
PROFILE_DIR = os.getenv("GOOGLE_PROFILE_DIR")
_CHECK_URL = "https://myaccount.google.com/"


def session_alive(refresh: bool = True) -> bool:
    if PROFILE_DIR:
        return _profile_alive()
    if not os.path.exists(AUTH_STATE_PATH):
        return False

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-setuid-sandbox"])
        try:
            context = browser.new_context(storage_state=AUTH_STATE_PATH)
            page = context.new_page()
            page.goto(_CHECK_URL, wait_until="domcontentloaded", timeout=30000)
            if "myaccount.google.com" not in page.url:
                return False
            if refresh:
                context.storage_state(path=AUTH_STATE_PATH)
            return True
        finally:
            browser.close()


def _on_account_page(page) -> bool:
    page.goto(_CHECK_URL, wait_until="domcontentloaded", timeout=30000)
    return "myaccount.google.com" in page.url


def _profile_alive() -> bool:
    if not os.path.isdir(PROFILE_DIR) or not os.listdir(PROFILE_DIR):
        return False
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(PROFILE_DIR, headless=False, args=["--no-sandbox", "--disable-setuid-sandbox"])
        try:
            return _on_account_page(context.pages[0] if context.pages else context.new_page())
        finally:
            context.close()


def main() -> int:
    if not PROFILE_DIR and not os.path.exists(AUTH_STATE_PATH):
        print(f"No saved session at {AUTH_STATE_PATH} -- run `python -m bots.google_login` first.")
        return 1
    if not session_alive():
        print(f"Session at {AUTH_STATE_PATH} has expired (redirected to sign-in) -- re-run google_login.py.")
        return 1
    print(f"Session still alive, refreshed {AUTH_STATE_PATH}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
