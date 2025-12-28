"""Integration tests for the AmEx Welcome Bonus Monitor."""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

from stealth_main import AmExMonitor, StartupChecker


class TestStartupChecker:
    """Test cases for StartupChecker class."""

    @pytest.fixture
    def valid_config(self) -> Dict[str, Any]:
        """Create a valid configuration."""
        return {
            "monitoring": {
                "target_url": "https://test.com",
            },
            "telegram": {
                "bot_token": "test_token",
                "chat_id": "123456",
            },
        }

    @pytest.fixture
    def incomplete_config(self) -> Dict[str, Any]:
        """Create an incomplete configuration."""
        return {
            "monitoring": {
                "target_url": "https://test.com",
            },
        }

    def test_check_config_valid(self, valid_config: Dict[str, Any]):
        """Test config check with valid config."""
        checker = StartupChecker(valid_config)

        result = checker.check_config()

        assert result is True

    def test_check_config_missing_keys(self, incomplete_config: Dict[str, Any]):
        """Test config check with missing keys."""
        checker = StartupChecker(incomplete_config)

        result = checker.check_config()

        assert result is False

    def test_check_directories(self, temp_dir: Path):
        """Test directory check and creation."""
        checker = StartupChecker({})

        with patch.object(Path, "exists", return_value=True):
            result = checker.check_directories()

        assert result is True

    def test_check_network_success(self, valid_config: Dict[str, Any]):
        """Test network check success."""
        checker = StartupChecker(valid_config)

        with patch("socket.create_connection"):
            result = checker.check_network()

        assert result is True

    def test_check_network_failure(self, valid_config: Dict[str, Any]):
        """Test network check failure."""
        checker = StartupChecker(valid_config)

        with patch("socket.create_connection", side_effect=OSError("No network")):
            result = checker.check_network()

        assert result is False

    def test_run_all_checks(self, valid_config: Dict[str, Any]):
        """Test running all checks."""
        checker = StartupChecker(valid_config)

        with patch.object(checker, "check_config", return_value=True):
            with patch.object(checker, "check_directories", return_value=True):
                with patch.object(checker, "check_network", return_value=True):
                    result = checker.run_all_checks()

        assert result is True

    def test_run_all_checks_partial_failure(self, valid_config: Dict[str, Any]):
        """Test all checks with partial failure."""
        checker = StartupChecker(valid_config)

        with patch.object(checker, "check_config", return_value=True):
            with patch.object(checker, "check_directories", return_value=True):
                with patch.object(checker, "check_network", return_value=False):
                    result = checker.run_all_checks()

        assert result is False


class TestAmExMonitor:
    """Test cases for AmExMonitor class."""

    @pytest.fixture
    def mock_config(self) -> Dict[str, Any]:
        """Create a mock configuration."""
        return {
            "target_url": "https://www.americanexpress.com/test",
            "telegram": {
                "bot_token": "test_token",
                "chat_id": "123456",
            },
            "logging": {
                "level": "DEBUG",
                "file": "logs/test.log",
            },
            "thresholds": {
                "evidence": 150000,
                "notify": 200000,
            },
            "schedule": {
                "burst_mode": {
                    "ip_change": False,
                },
            },
            "cookie_management": {
                "clear_before_check": False,
            },
        }

    @pytest.fixture
    def monitor(self, mock_config: Dict[str, Any]) -> AmExMonitor:
        """Create a monitor instance with mocked setup."""
        with patch("stealth_main.Config") as mock_config_cls:
            mock_config_cls.return_value.to_dict.return_value = mock_config
            monitor = AmExMonitor(config_path="test_config.yaml")
            monitor.config = mock_config
        return monitor

    def test_init(self):
        """Test monitor initialization."""
        monitor = AmExMonitor(config_path="test.yaml")

        assert monitor.config_path == "test.yaml"
        assert monitor._running is False
        assert monitor._shutdown_requested is False

    def test_setup_success(self, mock_config: Dict[str, Any]):
        """Test successful setup."""
        with patch("stealth_main.Config") as mock_config_cls:
            mock_config_cls.return_value.to_dict.return_value = mock_config

            with patch("stealth_main.setup_logger"):
                with patch.object(AmExMonitor, "_init_modules"):
                    with patch.object(AmExMonitor, "_register_signals"):
                        monitor = AmExMonitor()
                        result = monitor.setup()

        assert result is True

    def test_setup_config_error(self):
        """Test setup with config error."""
        from modules.exceptions import ConfigError

        with patch("stealth_main.Config") as mock_config_cls:
            mock_config_cls.side_effect = ConfigError("Test error")

            monitor = AmExMonitor()
            result = monitor.setup()

        assert result is False

    def test_init_modules(self, monitor: AmExMonitor):
        """Test module initialization."""
        with patch("stealth_main.create_browser_manager") as mock_browser:
            with patch("stealth_main.create_parser") as mock_parser:
                with patch("stealth_main.create_notifier") as mock_notifier:
                    with patch("stealth_main.create_scheduler") as mock_scheduler:
                        with patch("stealth_main.create_cookie_manager") as mock_cookie:
                            with patch("stealth_main.create_evidence_collector") as mock_evidence:
                                with patch("stealth_main.create_network_manager") as mock_network:
                                    monitor._init_modules()

        assert monitor._browser is not None
        assert monitor._parser is not None
        assert monitor._scheduler is not None

    def test_init_modules_notifier_failure(self, monitor: AmExMonitor):
        """Test module initialization with notifier failure."""
        with patch("stealth_main.create_browser_manager"):
            with patch("stealth_main.create_parser"):
                with patch("stealth_main.create_notifier", side_effect=Exception("No token")):
                    with patch("stealth_main.create_scheduler"):
                        with patch("stealth_main.create_cookie_manager"):
                            with patch("stealth_main.create_evidence_collector"):
                                with patch("stealth_main.create_network_manager"):
                                    monitor._init_modules()

        # Should continue without notifier
        assert monitor._notifier is None

    def test_on_jackpot(self, monitor: AmExMonitor):
        """Test jackpot callback."""
        mock_notifier = MagicMock()
        monitor._notifier = mock_notifier

        monitor._on_jackpot(250000)

        mock_notifier.send_urgent.assert_called_once()
        call_args = mock_notifier.send_urgent.call_args[0][0]
        assert "250,000" in call_args

    def test_on_cooldown(self, monitor: AmExMonitor):
        """Test cooldown callback."""
        from modules.scheduler import CooldownReason

        mock_notifier = MagicMock()
        monitor._notifier = mock_notifier

        monitor._on_cooldown(CooldownReason.BLOCK, 7200)

        mock_notifier.send_warning.assert_called_once()

    def test_on_burst_enter(self, monitor: AmExMonitor):
        """Test burst mode callback."""
        # Should not raise
        monitor._on_burst_enter()


class TestPerformCheck:
    """Test cases for perform_check functionality."""

    @pytest.fixture
    def mock_config(self) -> Dict[str, Any]:
        """Create a mock configuration."""
        return {
            "monitoring": {
                "target_url": "https://www.americanexpress.com/test",
            },
            "thresholds": {
                "evidence": 150000,
                "notify": 200000,
            },
            "schedule": {
                "burst_mode": {
                    "ip_change": False,
                },
            },
            "cookie_management": {
                "clear_before_check": False,
            },
        }

    @pytest.fixture
    def monitor(self, mock_config: Dict[str, Any]) -> AmExMonitor:
        """Create a configured monitor."""
        monitor = AmExMonitor()
        monitor.config = mock_config
        return monitor

    def test_perform_check_no_url(self, monitor: AmExMonitor):
        """Test check with no target URL."""
        # Set empty target_url
        monitor.config["monitoring"]["target_url"] = ""

        result = monitor._perform_check()

        assert result is None

    def test_perform_check_success(self, monitor: AmExMonitor):
        """Test successful check with offers."""
        from modules.parser import ParseResult, ParseStatus

        mock_browser = MagicMock()
        mock_browser.is_running.return_value = True
        mock_browser.navigate.return_value = True
        mock_browser.get_page_source.return_value = "<html></html>"
        mock_browser.get_current_url.return_value = "https://test.com"

        mock_parser = MagicMock()
        mock_result = ParseResult(
            status=ParseStatus.SUCCESS,
            offers=[150000, 175000],
            raw_matches=[],
        )
        mock_parser.parse.return_value = mock_result

        monitor._browser = mock_browser
        monitor._parser = mock_parser
        monitor._evidence_collector = None
        monitor._notifier = None

        result = monitor._perform_check()

        assert result == 175000

    def test_perform_check_blocked(self, monitor: AmExMonitor):
        """Test check when blocked."""
        from modules.parser import ParseResult, ParseStatus

        mock_browser = MagicMock()
        mock_browser.is_running.return_value = True
        mock_browser.navigate.return_value = True
        mock_browser.get_page_source.return_value = "<html></html>"
        mock_browser.get_current_url.return_value = "https://test.com"

        mock_parser = MagicMock()
        mock_result = ParseResult(
            status=ParseStatus.BLOCKED,
            offers=[],
            raw_matches=[],
        )
        mock_parser.parse.return_value = mock_result

        monitor._browser = mock_browser
        monitor._parser = mock_parser

        with pytest.raises(Exception, match="Page blocked"):
            monitor._perform_check()

    def test_perform_check_captcha(self, monitor: AmExMonitor):
        """Test check when captcha detected."""
        from modules.parser import ParseResult, ParseStatus

        mock_browser = MagicMock()
        mock_browser.is_running.return_value = True
        mock_browser.navigate.return_value = True
        mock_browser.get_page_source.return_value = "<html></html>"
        mock_browser.get_current_url.return_value = "https://test.com"

        mock_parser = MagicMock()
        mock_result = ParseResult(
            status=ParseStatus.CAPTCHA,
            offers=[],
            raw_matches=[],
        )
        mock_parser.parse.return_value = mock_result

        monitor._browser = mock_browser
        monitor._parser = mock_parser

        with pytest.raises(Exception, match="Captcha detected"):
            monitor._perform_check()

    def test_perform_check_no_offers(self, monitor: AmExMonitor):
        """Test check with no offers found."""
        from modules.parser import ParseResult, ParseStatus

        mock_browser = MagicMock()
        mock_browser.is_running.return_value = True
        mock_browser.navigate.return_value = True
        mock_browser.get_page_source.return_value = "<html></html>"
        mock_browser.get_current_url.return_value = "https://test.com"

        mock_parser = MagicMock()
        mock_result = ParseResult(
            status=ParseStatus.NO_OFFER_FOUND,
            offers=[],
            raw_matches=[],
        )
        mock_parser.parse.return_value = mock_result

        monitor._browser = mock_browser
        monitor._parser = mock_parser

        result = monitor._perform_check()

        assert result is None


class TestIPRotation:
    """Test cases for IP rotation functionality."""

    @pytest.fixture
    def monitor(self) -> AmExMonitor:
        """Create a monitor instance."""
        monitor = AmExMonitor()
        monitor.config = {
            "schedule": {
                "burst_mode": {
                    "ip_change": True,
                },
            },
        }
        return monitor

    def test_should_rotate_ip_no_manager(self, monitor: AmExMonitor):
        """Test IP rotation check with no network manager."""
        monitor._network_manager = None

        result = monitor._should_rotate_ip()

        assert result is False

    def test_should_rotate_ip_burst_mode(self, monitor: AmExMonitor):
        """Test IP rotation in burst mode."""
        from modules.scheduler import SchedulerState

        mock_network = MagicMock()
        mock_scheduler = MagicMock()
        mock_scheduler.state = SchedulerState.BURST

        monitor._network_manager = mock_network
        monitor._scheduler = mock_scheduler

        result = monitor._should_rotate_ip()

        assert result is True

    def test_should_rotate_ip_not_burst(self, monitor: AmExMonitor):
        """Test IP rotation not in burst mode."""
        from modules.scheduler import SchedulerState

        mock_network = MagicMock()
        mock_scheduler = MagicMock()
        mock_scheduler.state = SchedulerState.WAITING

        monitor._network_manager = mock_network
        monitor._scheduler = mock_scheduler

        result = monitor._should_rotate_ip()

        assert result is False

    def test_rotate_ip_success(self, monitor: AmExMonitor):
        """Test successful IP rotation."""
        mock_network = MagicMock()
        mock_network.get_current_ip.side_effect = ["1.1.1.1", "2.2.2.2"]
        mock_network.rotate_interface.return_value = True

        monitor._network_manager = mock_network

        monitor._rotate_ip()

        mock_network.rotate_interface.assert_called_once()


class TestEvidenceCollection:
    """Test cases for evidence collection."""

    @pytest.fixture
    def monitor(self) -> AmExMonitor:
        """Create a monitor instance."""
        monitor = AmExMonitor()
        monitor.config = {}
        return monitor

    def test_collect_evidence_no_collector(self, monitor: AmExMonitor):
        """Test evidence collection with no collector."""
        from modules.parser import ParseResult, ParseStatus

        monitor._evidence_collector = None
        result = ParseResult(status=ParseStatus.SUCCESS, offers=[200000], raw_matches=[])

        # Should not raise
        monitor._collect_evidence(200000, result)

    def test_collect_evidence_success(self, monitor: AmExMonitor):
        """Test successful evidence collection."""
        from modules.parser import ParseResult, ParseStatus
        from pathlib import Path

        mock_collector = MagicMock()
        mock_collector.create_evidence_session.return_value = Path("/tmp/evidence")

        mock_browser = MagicMock()
        mock_browser.get_screenshot_as_png.return_value = b"PNG"
        mock_browser.get_page_source.return_value = "<html></html>"
        mock_browser.get_cookies.return_value = []
        mock_browser.get_current_url.return_value = "https://test.com"

        monitor._evidence_collector = mock_collector
        monitor._browser = mock_browser

        result = ParseResult(status=ParseStatus.SUCCESS, offers=[200000], raw_matches=[])
        monitor._collect_evidence(200000, result)

        mock_collector.save_screenshot.assert_called_once()
        mock_collector.save_html.assert_called_once()
        mock_collector.save_cookies.assert_called_once()
        mock_collector.save_metadata.assert_called_once()


class TestNotification:
    """Test cases for notification functionality."""

    @pytest.fixture
    def monitor(self) -> AmExMonitor:
        """Create a monitor instance."""
        monitor = AmExMonitor()
        monitor.config = {}
        return monitor

    def test_send_notification_no_notifier(self, monitor: AmExMonitor):
        """Test notification with no notifier."""
        from modules.parser import ParseResult, ParseStatus

        monitor._notifier = None
        result = ParseResult(status=ParseStatus.SUCCESS, offers=[200000], raw_matches=[])

        # Should not raise
        monitor._send_offer_notification(200000, result)

    def test_send_notification_with_screenshot(self, monitor: AmExMonitor):
        """Test notification with screenshot."""
        from modules.parser import ParseResult, ParseStatus

        mock_notifier = MagicMock()
        mock_browser = MagicMock()
        mock_browser.get_screenshot_as_png.return_value = b"PNG"
        mock_browser.get_current_url.return_value = "https://test.com"

        monitor._notifier = mock_notifier
        monitor._browser = mock_browser

        result = ParseResult(status=ParseStatus.SUCCESS, offers=[200000], raw_matches=[])
        monitor._send_offer_notification(200000, result)

        mock_notifier.send_photo.assert_called_once()

    def test_send_notification_without_screenshot(self, monitor: AmExMonitor):
        """Test notification without screenshot."""
        from modules.parser import ParseResult, ParseStatus

        mock_notifier = MagicMock()
        mock_browser = MagicMock()
        mock_browser.get_screenshot_as_png.return_value = None
        mock_browser.get_current_url.return_value = "https://test.com"

        monitor._notifier = mock_notifier
        monitor._browser = mock_browser

        result = ParseResult(status=ParseStatus.SUCCESS, offers=[200000], raw_matches=[])
        monitor._send_offer_notification(200000, result)

        mock_notifier.send_message.assert_called_once()


class TestShutdown:
    """Test cases for shutdown functionality."""

    @pytest.fixture
    def monitor(self) -> AmExMonitor:
        """Create a monitor instance."""
        return AmExMonitor()

    def test_shutdown_stops_session_keeper(self, monitor: AmExMonitor):
        """Test shutdown stops session keeper."""
        mock_keeper = MagicMock()
        monitor._session_keeper = mock_keeper

        monitor.shutdown()

        mock_keeper.stop.assert_called_once()

    def test_shutdown_stops_browser(self, monitor: AmExMonitor):
        """Test shutdown stops browser."""
        mock_browser = MagicMock()
        monitor._browser = mock_browser

        monitor.shutdown()

        mock_browser.stop.assert_called_once()

    def test_shutdown_sends_notification(self, monitor: AmExMonitor):
        """Test shutdown sends notification."""
        mock_notifier = MagicMock()
        monitor._notifier = mock_notifier

        monitor.shutdown()

        mock_notifier.send_message.assert_called_once()

    def test_shutdown_handles_errors(self, monitor: AmExMonitor):
        """Test shutdown handles errors gracefully."""
        mock_browser = MagicMock()
        mock_browser.stop.side_effect = Exception("Error")
        monitor._browser = mock_browser

        # Should not raise
        monitor.shutdown()
