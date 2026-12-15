import re
import sys
from pathlib import Path

import requests
from loguru import logger

from src.version_manager import Version
from version import app_version

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class UpdatesManager:
    def __init__(self):
        self._repo_url = "https://github.com/Nighty3098/SkyFall"
        self._update_script = (
            "https://raw.githubusercontent.com/Nighty3098/SkyFall/main/install.sh"
        )
        self._new_version_url = "https://raw.githubusercontent.com/Nighty3098/SkyFall/refs/heads/main/version.py"

    def _parse_new_version(self) -> str:
        try:
            response = requests.get(self._new_version_url, timeout=3).text
            match = re.search(
                r'app_version(?:\s*:\s*str)?\s*=\s*["\']([^"\']+)["\']',
                response,
            )
            new_version = match.group(1) if match else None
            if new_version:
                logger.info(f"New version available: {new_version}")
                return new_version
            else:
                return ""
        except Exception as e:
            logger.error(e)
            return ""

    def check_version(self) -> tuple[bool, str]:
        new_version = self._parse_new_version()
        if not new_version:
            logger.info("No updates available.")
            return False, ""

        try:
            update_available = Version(new_version) > Version(app_version)
        except ValueError as e:
            logger.error(f"Cannot compare versions: {e}")
            return False, ""

        if update_available:
            logger.info(f"Update available: {new_version} (current: {app_version})")
            return True, new_version

        logger.info("No updates available.")
        return False, ""


if __name__ == "__main__":
    updates_manager = UpdatesManager()
    updates_manager.check_version()
