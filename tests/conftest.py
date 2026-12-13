import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))


@pytest.fixture(scope="session")
def repos():
    from tonghop.settings import SettingsError, load_settings, use_repos
    try:
        return use_repos(load_settings(ROOT / "config/system.json"))
    except SettingsError as error:
        pytest.skip(str(error))
