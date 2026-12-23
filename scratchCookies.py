from pathlib import Path
import sys
import browser_cookie3


def chromium_cookie_paths(browser: str) -> list[Path]:
    home = Path.home()
    if sys.platform == "darwin":
        bases = {
            "chrome": [home / "Library/Application Support/Google/Chrome"],
            "edge": [home / "Library/Application Support/Microsoft Edge"],
        }
    elif sys.platform == "win32":
        local = Path.home() / "AppData/Local"
        bases = {
            "chrome": [local / "Google/Chrome/User Data"],
            "edge": [local / "Microsoft/Edge/User Data"],
        }
    else:
        cfg = home / ".config"
        bases = {
            "chrome": [cfg / "google-chrome"],
            "edge": [cfg / "microsoft-edge"],
        }

    found: list[Path] = []
    for base in bases.get(browser, []):
        if not base.exists():
            continue
        for rel in ("Network/Cookies", "Cookies"):
            found.extend(base.glob(f"Default/{rel}"))
            found.extend(base.glob(f"Profile */{rel}"))
    return found


def firefox_cookie_paths() -> list[Path]:
    home = Path.home()
    if sys.platform == "darwin":
        bases = [home / "Library/Application Support/Firefox/Profiles"]
    elif sys.platform == "win32":
        appdata = Path.home() / "AppData/Roaming"
        bases = [appdata / "Mozilla/Firefox/Profiles"]
    else:
        bases = [home / ".mozilla/firefox", home / "snap/firefox/common/.mozilla/firefox"]

    return [cookie_file for base in bases if base.exists()
            for cookie_file in base.glob("*/cookies.sqlite")]


def get_scratch_session(browser: str) -> tuple[str | None, str | None]:
    loaders = {
        "chrome": browser_cookie3.chrome,
        "edge": browser_cookie3.edge,
        "firefox": browser_cookie3.firefox,
    }
    if browser not in loaders:
        return None, None

    paths = firefox_cookie_paths() if browser == "firefox" else chromium_cookie_paths(browser)
    for path in paths:
        try:
            cj = loaders[browser](cookie_file=str(path))
        except Exception:
            continue

        session_id = None
        csrf_token = None
        for c in cj:
            if "scratch.mit.edu" not in c.domain:
                continue
            if c.name == "scratchsessionsid":
                session_id = c.value.strip('"')
            elif c.name == "scratchcsrftoken":
                csrf_token = c.value

        if session_id:
            return session_id, csrf_token

    return None, None


