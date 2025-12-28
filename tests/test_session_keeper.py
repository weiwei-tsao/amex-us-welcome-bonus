"""Tests for session keeper module."""

from datetime import datetime, timedelta
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from modules.session_keeper import (
    JackpotAction,
    MicroInteraction,
    SessionConfig,
    SessionKeeper,
    SessionState,
    SessionStatus,
    create_session_keeper,
)


class TestSessionConfig:
    """Test cases for SessionConfig dataclass."""

    def test_default_config(self):
        """Test default configuration values."""
        config = SessionConfig()

        assert config.keepalive_interval == 120
        assert config.keepalive_timeout == 14400
        assert config.jackpot_timeout == 3600
        assert len(config.expiration_keywords) > 0

    def test_custom_config(self):
        """Test custom configuration values."""
        config = SessionConfig(
            keepalive_interval=60,
            keepalive_timeout=7200,
            jackpot_timeout=1800,
        )

        assert config.keepalive_interval == 60
        assert config.keepalive_timeout == 7200
        assert config.jackpot_timeout == 1800

    def test_from_dict_empty(self):
        """Test creating config from empty dict."""
        config = SessionConfig.from_dict({})

        assert config.keepalive_interval == 120
        assert config.jackpot_timeout == 3600

    def test_from_dict_with_values(self):
        """Test creating config from dict with values."""
        data = {
            "jackpot_mode": {
                "keepalive_interval": 90,
                "keepalive_timeout": 10800,
                "jackpot_timeout": 2400,
            }
        }

        config = SessionConfig.from_dict(data)

        assert config.keepalive_interval == 90
        assert config.keepalive_timeout == 10800
        assert config.jackpot_timeout == 2400


class TestSessionStatus:
    """Test cases for SessionStatus dataclass."""

    def test_default_status(self):
        """Test default status values."""
        status = SessionStatus(state=SessionState.IDLE)

        assert status.state == SessionState.IDLE
        assert status.started_at is None
        assert status.error_count == 0

    def test_to_dict(self):
        """Test converting to dictionary."""
        now = datetime.now()
        status = SessionStatus(
            state=SessionState.ACTIVE,
            started_at=now,
            last_activity=now,
            keepalive_count=5,
        )

        data = status.to_dict()

        assert data["state"] == "active"
        assert data["started_at"] is not None
        assert data["keepalive_count"] == 5

    def test_session_duration(self):
        """Test session duration calculation."""
        status = SessionStatus(
            state=SessionState.ACTIVE,
            started_at=datetime.now() - timedelta(hours=1),
        )

        duration = status.session_duration

        assert duration is not None
        assert duration.total_seconds() >= 3600

    def test_session_duration_none(self):
        """Test session duration when not started."""
        status = SessionStatus(state=SessionState.IDLE)

        assert status.session_duration is None

    def test_time_since_activity(self):
        """Test time since activity calculation."""
        status = SessionStatus(
            state=SessionState.ACTIVE,
            last_activity=datetime.now() - timedelta(minutes=5),
        )

        elapsed = status.time_since_activity

        assert elapsed is not None
        assert elapsed.total_seconds() >= 300

    def test_jackpot_duration(self):
        """Test jackpot duration calculation."""
        status = SessionStatus(
            state=SessionState.JACKPOT,
            jackpot_started_at=datetime.now() - timedelta(minutes=10),
        )

        duration = status.jackpot_duration

        assert duration is not None
        assert duration.total_seconds() >= 600


class TestSessionState:
    """Test cases for SessionState enum."""

    def test_all_states_exist(self):
        """Test all expected states exist."""
        states = [
            SessionState.IDLE,
            SessionState.ACTIVE,
            SessionState.KEEPALIVE,
            SessionState.JACKPOT,
            SessionState.EXPIRED,
            SessionState.ERROR,
        ]

        assert len(states) == 6

    def test_state_values(self):
        """Test state values are correct."""
        assert SessionState.IDLE.value == "idle"
        assert SessionState.JACKPOT.value == "jackpot"


class TestMicroInteraction:
    """Test cases for MicroInteraction class."""

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver."""
        driver = MagicMock()
        driver.get_window_size.return_value = {"width": 1920, "height": 1080}
        driver.execute_script.return_value = None
        driver.find_element.return_value = MagicMock()
        return driver

    def test_init(self, mock_driver: MagicMock):
        """Test initialization."""
        interaction = MicroInteraction(mock_driver)
        assert interaction.driver is mock_driver

    def test_random_scroll(self, mock_driver: MagicMock):
        """Test random scroll."""
        interaction = MicroInteraction(mock_driver)

        result = interaction.random_scroll()

        assert result is True
        assert mock_driver.execute_script.called

    def test_random_scroll_failure(self, mock_driver: MagicMock):
        """Test random scroll handles failure."""
        mock_driver.execute_script.side_effect = Exception("Test error")
        interaction = MicroInteraction(mock_driver)

        result = interaction.random_scroll()

        assert result is False

    def test_focus_window(self, mock_driver: MagicMock):
        """Test focus window."""
        interaction = MicroInteraction(mock_driver)

        result = interaction.focus_window()

        assert result is True
        mock_driver.execute_script.assert_called_with("window.focus();")

    def test_trigger_activity(self, mock_driver: MagicMock):
        """Test trigger activity."""
        interaction = MicroInteraction(mock_driver)

        result = interaction.trigger_activity()

        assert result is True
        mock_driver.execute_script.assert_called_with("void(0);")

    def test_perform_random_interaction(self, mock_driver: MagicMock):
        """Test performing random interaction."""
        interaction = MicroInteraction(mock_driver)

        result = interaction.perform_random_interaction()

        assert result is True


class TestSessionKeeper:
    """Test cases for SessionKeeper class."""

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver."""
        driver = MagicMock()
        driver.page_source = "<html><body>Test page</body></html>"
        driver.current_window_handle = "main_window"
        driver.window_handles = ["main_window"]
        driver.get_window_size.return_value = {"width": 1920, "height": 1080}
        driver.execute_script.return_value = None
        driver.find_element.return_value = MagicMock()
        return driver

    @pytest.fixture
    def keeper(self, mock_driver: MagicMock) -> SessionKeeper:
        """Create a session keeper instance."""
        return SessionKeeper(mock_driver)

    def test_init(self, mock_driver: MagicMock):
        """Test initialization."""
        keeper = SessionKeeper(mock_driver)

        assert keeper.driver is mock_driver
        assert keeper.state == SessionState.IDLE
        assert keeper.config is not None

    def test_init_with_config(self, mock_driver: MagicMock):
        """Test initialization with custom config."""
        config = SessionConfig(keepalive_interval=60)
        keeper = SessionKeeper(mock_driver, config)

        assert keeper.config.keepalive_interval == 60

    def test_start(self, keeper: SessionKeeper):
        """Test starting session."""
        keeper.start()

        assert keeper.state == SessionState.ACTIVE
        assert keeper.status.started_at is not None
        assert keeper.status.last_activity is not None

    def test_stop(self, keeper: SessionKeeper):
        """Test stopping session."""
        keeper.start()
        keeper.stop()

        assert keeper.state == SessionState.IDLE

    def test_is_session_valid_true(self, keeper: SessionKeeper):
        """Test session validation when valid."""
        result = keeper.is_session_valid()

        assert result is True

    def test_is_session_valid_expired(self, keeper: SessionKeeper, mock_driver: MagicMock):
        """Test session validation when expired."""
        mock_driver.page_source = "<html>Your session expired</html>"

        result = keeper.is_session_valid()

        assert result is False
        assert keeper.state == SessionState.EXPIRED

    def test_is_session_timeout_false(self, keeper: SessionKeeper):
        """Test session timeout check when not timed out."""
        keeper.start()

        result = keeper.is_session_timeout()

        assert result is False

    def test_is_session_timeout_true(self, keeper: SessionKeeper):
        """Test session timeout check when timed out."""
        keeper.start()
        keeper._status.started_at = datetime.now() - timedelta(hours=5)

        result = keeper.is_session_timeout()

        assert result is True

    def test_needs_keepalive_initial(self, keeper: SessionKeeper):
        """Test needs keepalive on initial state."""
        keeper.start()

        result = keeper.needs_keepalive()

        assert result is True

    def test_needs_keepalive_after_action(self, keeper: SessionKeeper):
        """Test needs keepalive after recent action."""
        keeper.start()
        keeper._status.last_keepalive = datetime.now()

        result = keeper.needs_keepalive()

        assert result is False

    def test_perform_keepalive(self, keeper: SessionKeeper):
        """Test performing keepalive."""
        keeper.start()

        # Mock the interaction to always succeed
        with patch.object(keeper._interaction, 'perform_random_interaction', return_value=True):
            result = keeper.perform_keepalive()

        assert result is True
        assert keeper.status.keepalive_count == 1
        assert keeper.status.last_keepalive is not None

    def test_perform_keepalive_wrong_state(self, keeper: SessionKeeper):
        """Test keepalive fails in wrong state."""
        # State is IDLE, not ACTIVE
        result = keeper.perform_keepalive()

        assert result is False


class TestJackpotMode:
    """Test cases for jackpot mode functionality."""

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver."""
        driver = MagicMock()
        driver.page_source = "<html><body>Test page</body></html>"
        driver.current_window_handle = "main_window"
        driver.window_handles = ["main_window"]
        driver.get_window_size.return_value = {"width": 1920, "height": 1080}
        driver.execute_script.return_value = None
        return driver

    @pytest.fixture
    def keeper(self, mock_driver: MagicMock) -> SessionKeeper:
        """Create a session keeper instance."""
        return SessionKeeper(mock_driver)

    def test_enter_jackpot_mode(self, keeper: SessionKeeper):
        """Test entering jackpot mode."""
        keeper.start()
        keeper.enter_jackpot_mode(250000)

        assert keeper.state == SessionState.JACKPOT
        assert keeper.status.jackpot_value == 250000
        assert keeper.status.jackpot_started_at is not None

    def test_exit_jackpot_mode(self, keeper: SessionKeeper):
        """Test exiting jackpot mode."""
        keeper.start()
        keeper.enter_jackpot_mode(250000)
        keeper.exit_jackpot_mode()

        assert keeper.state == SessionState.ACTIVE
        assert keeper.status.jackpot_value is None
        assert keeper.status.jackpot_started_at is None

    def test_is_jackpot_timeout_false(self, keeper: SessionKeeper):
        """Test jackpot timeout check when not timed out."""
        keeper.start()
        keeper.enter_jackpot_mode(250000)

        result = keeper.is_jackpot_timeout()

        assert result is False

    def test_is_jackpot_timeout_true(self, keeper: SessionKeeper):
        """Test jackpot timeout check when timed out."""
        keeper.start()
        keeper.enter_jackpot_mode(250000)
        keeper._status.jackpot_started_at = datetime.now() - timedelta(hours=2)

        result = keeper.is_jackpot_timeout()

        assert result is True


class TestTabManagement:
    """Test cases for tab management functionality."""

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver."""
        driver = MagicMock()
        driver.current_window_handle = "main_window"
        driver.window_handles = ["main_window"]
        driver.get_window_size.return_value = {"width": 1920, "height": 1080}
        driver.page_source = "<html></html>"
        return driver

    @pytest.fixture
    def keeper(self, mock_driver: MagicMock) -> SessionKeeper:
        """Create a session keeper instance."""
        return SessionKeeper(mock_driver)

    def test_open_verification_tab(self, keeper: SessionKeeper, mock_driver: MagicMock):
        """Test opening verification tab."""
        # Simulate new tab being opened
        mock_driver.window_handles = ["main_window", "new_tab"]

        result = keeper.open_verification_tab("https://test.com")

        assert result is True
        assert keeper._verification_tab == "new_tab"

    def test_open_verification_tab_failure(self, keeper: SessionKeeper, mock_driver: MagicMock):
        """Test verification tab failure."""
        mock_driver.execute_script.side_effect = Exception("Failed")

        result = keeper.open_verification_tab("https://test.com")

        assert result is False

    def test_switch_to_main_tab(self, keeper: SessionKeeper, mock_driver: MagicMock):
        """Test switching to main tab."""
        keeper._original_window = "main_window"

        result = keeper.switch_to_main_tab()

        assert result is True
        mock_driver.switch_to.window.assert_called_with("main_window")

    def test_switch_to_verification_tab(self, keeper: SessionKeeper, mock_driver: MagicMock):
        """Test switching to verification tab."""
        keeper._verification_tab = "verify_tab"

        result = keeper.switch_to_verification_tab()

        assert result is True
        mock_driver.switch_to.window.assert_called_with("verify_tab")


class TestEventCallbacks:
    """Test cases for event callback functionality."""

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver."""
        driver = MagicMock()
        driver.page_source = "<html></html>"
        driver.current_window_handle = "main"
        driver.window_handles = ["main"]
        driver.get_window_size.return_value = {"width": 1920, "height": 1080}
        driver.find_element.return_value = MagicMock()
        return driver

    @pytest.fixture
    def keeper(self, mock_driver: MagicMock) -> SessionKeeper:
        """Create a session keeper instance."""
        return SessionKeeper(mock_driver)

    def test_on_keepalive_callback(self, keeper: SessionKeeper):
        """Test keepalive callback is called."""
        callback_called = []

        keeper.on("on_keepalive", lambda: callback_called.append(True))
        keeper.start()

        # Mock the interaction to always succeed
        with patch.object(keeper._interaction, 'perform_random_interaction', return_value=True):
            keeper.perform_keepalive()

        assert len(callback_called) == 1

    def test_on_jackpot_enter_callback(self, keeper: SessionKeeper):
        """Test jackpot enter callback is called."""
        received_values = []

        keeper.on("on_jackpot_enter", lambda v: received_values.append(v))
        keeper.start()
        keeper.enter_jackpot_mode(300000)

        assert received_values == [300000]

    def test_on_jackpot_exit_callback(self, keeper: SessionKeeper):
        """Test jackpot exit callback is called."""
        callback_called = []

        keeper.on("on_jackpot_exit", lambda: callback_called.append(True))
        keeper.start()
        keeper.enter_jackpot_mode(250000)
        keeper.exit_jackpot_mode()

        assert len(callback_called) == 1

    def test_on_session_expired_callback(self, keeper: SessionKeeper, mock_driver: MagicMock):
        """Test session expired callback is called."""
        callback_called = []
        mock_driver.page_source = "Your session expired please log in"

        keeper.on("on_session_expired", lambda: callback_called.append(True))
        keeper.is_session_valid()

        assert len(callback_called) == 1


class TestCreateSessionKeeper:
    """Test cases for factory function."""

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver."""
        return MagicMock()

    def test_create_with_empty_config(self, mock_driver: MagicMock):
        """Test creating with empty config."""
        keeper = create_session_keeper(mock_driver, {})

        assert isinstance(keeper, SessionKeeper)
        assert keeper.config.keepalive_interval == 120

    def test_create_with_config(self, mock_driver: MagicMock):
        """Test creating with config."""
        config = {
            "jackpot_mode": {
                "keepalive_interval": 60,
                "jackpot_timeout": 1800,
            }
        }

        keeper = create_session_keeper(mock_driver, config)

        assert keeper.config.keepalive_interval == 60
        assert keeper.config.jackpot_timeout == 1800

    def test_create_with_none(self, mock_driver: MagicMock):
        """Test creating with None config."""
        keeper = create_session_keeper(mock_driver, None)

        assert isinstance(keeper, SessionKeeper)
