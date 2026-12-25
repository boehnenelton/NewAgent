# Domains: [global, python, data_bejson, libraries_105]
"""
Name:           platform_utils.py
Path:           web_routes/platform_utils.py
Description:    Shared Termux clipboard and browser dispatch helpers used by
                webagent.py and server_manager.py (deduplicated from both).
Version:        1.0.0
Date:           2026-12-21
Author:         Elton Boehnen · boehnenelton2024@gmail.com · boehnenelton2024.pages.dev · github.com/boehnenelton
License:        PolyForm-Noncommercial-1.0.0
"""

import logging
import subprocess

platform_logger = logging.getLogger("newagent.platform")


def copy_url_to_termux_clipboard(target_url: str) -> bool:
    """Copy target URL to Termux clipboard via termux-clipboard-set if available."""
    try:
        clipboard_process = subprocess.run(
            ["termux-clipboard-set"],
            input=target_url,
            text=True,
            capture_output=True,
            timeout=3,
        )
        return clipboard_process.returncode == 0
    except Exception:
        return False


def dispatch_chrome_browser(target_url: str, *, log_prefix: str = "[webagent]") -> bool:
    """Launch Google Chrome as primary browser via Android Activity Manager,
    falling back to standard Termux and Linux URL openers."""
    copy_url_to_termux_clipboard(target_url)

    # 1. Primary: Chrome via Activity Manager
    try:
        activity_process = subprocess.run(
            [
                "am",
                "start",
                "-n",
                "com.android.chrome/com.google.android.apps.chrome.Main",
                "-d",
                target_url,
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if activity_process.returncode == 0:
            platform_logger.info("%s Dispatched Google Chrome via Android Activity Manager.", log_prefix)
            return True
    except Exception:
        pass

    # 2. Secondary fallback: Termux and Linux URL openers
    for fallback_command_name in ("termux-open-url", "termux-open", "xdg-open"):
        try:
            fallback_process = subprocess.run(
                [fallback_command_name, target_url],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if fallback_process.returncode == 0:
                platform_logger.info("%s Dispatched browser via %s.", log_prefix, fallback_command_name)
                return True
        except Exception:
            continue

    platform_logger.warning("%s Could not auto-launch browser. Please open: %s", log_prefix, target_url)
    return False
