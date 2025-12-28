"""Pytest configuration and shared fixtures."""

import os
import tempfile
from pathlib import Path
from typing import Any, Dict, Generator

import pytest
import yaml


@pytest.fixture
def project_root() -> Path:
    """Return the project root directory."""
    return Path(__file__).parent.parent


@pytest.fixture
def fixtures_dir() -> Path:
    """Return the fixtures directory."""
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def temp_dir() -> Generator[Path, None, None]:
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def sample_config() -> Dict[str, Any]:
    """Return a sample configuration dictionary."""
    return {
        "telegram": {
            "bot_token": "test_bot_token_123",
            "chat_id": "test_chat_id_456",
        },
        "monitoring": {
            "target_url": "https://www.americanexpress.com/test",
            "schedule": {
                "night": {"interval": 7200},
                "morning": {"interval": 1800},
                "daytime": {"interval": 3600},
                "evening": {"interval": 1800},
            },
            "burst_mode": {
                "enabled": True,
                "trigger": "ip_change",
                "check_count": 3,
                "interval_seconds": 90,
            },
            "cooldown_on_error": 1800,
            "cooldown_on_block": 7200,
        },
        "thresholds": {
            "alert_level_1": 200000,
            "alert_level_2": 250000,
        },
        "jackpot_mode": {
            "keepalive_interval": 300,
            "max_keepalive_hours": 4,
            "save_cookies": True,
            "save_screenshot": True,
            "save_html": True,
            "verify_cookies": True,
        },
        "cookie_management": {
            "mode": "selective",
            "clear_domains": ["americanexpress.com", ".americanexpress.com"],
            "preserve_domains": ["google.com", "amazon.com"],
            "clear_localstorage": True,
            "clear_sessionstorage": True,
        },
        "network": {
            "rotation_enabled": False,
            "interfaces": [
                {"name": "Wi-Fi", "interface_id": "en0", "type": "home_broadband"}
            ],
            "rotation_strategy": "round_robin",
        },
        "browser": {
            "headless": False,
            "use_profile": True,
            "profile_path": "./profile",
            "window_sizes": [[1920, 1080], [1440, 900], [1536, 864]],
        },
        "remote_access": {
            "check_on_startup": True,
            "check_interval": 3600,
            "chrome_remote_desktop": True,
            "alert_if_unavailable": True,
        },
        "logging": {
            "level": "INFO",
            "max_file_size": "10MB",
            "backup_count": 5,
        },
    }


@pytest.fixture
def config_file(temp_dir: Path, sample_config: Dict[str, Any]) -> Path:
    """Create a temporary config file."""
    config_path = temp_dir / "config.yaml"
    with open(config_path, "w") as f:
        yaml.dump(sample_config, f)
    return config_path


@pytest.fixture
def sample_html_150k(fixtures_dir: Path) -> str:
    """Return sample HTML with 150k offer."""
    html_path = fixtures_dir / "sample_150k.html"
    if html_path.exists():
        return html_path.read_text()
    return """
    <html>
    <body>
        <h1>Business Platinum Card</h1>
        <div class="offer">
            Earn 150,000 Membership Rewards points
        </div>
    </body>
    </html>
    """


@pytest.fixture
def sample_html_250k(fixtures_dir: Path) -> str:
    """Return sample HTML with 250k offer."""
    html_path = fixtures_dir / "sample_250k.html"
    if html_path.exists():
        return html_path.read_text()
    return """
    <html>
    <body>
        <h1>Business Platinum Card</h1>
        <div class="offer">
            <h2>Limited Time Offer</h2>
            Earn 250,000 Membership Rewards points
        </div>
    </body>
    </html>
    """


@pytest.fixture
def mock_cookies() -> list:
    """Return mock browser cookies."""
    return [
        {
            "name": "session_id",
            "value": "abc123",
            "domain": ".americanexpress.com",
            "path": "/",
            "secure": True,
        },
        {
            "name": "tracking",
            "value": "xyz789",
            "domain": ".google.com",
            "path": "/",
            "secure": True,
        },
    ]
