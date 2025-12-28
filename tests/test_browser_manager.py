"""Tests for browser manager module."""

import os
from pathlib import Path
from typing import Any, Dict
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

from modules.browser_manager import (
    BezierCurve,
    BrowserConfig,
    BrowserManager,
    MouseSimulator,
    ProcessCleaner,
    ScrollSimulator,
    create_browser_manager,
)


class TestBrowserConfig:
    """Test cases for BrowserConfig dataclass."""

    def test_default_config(self):
        """Test default configuration values."""
        config = BrowserConfig()

        assert config.headless is False
        assert config.use_profile is True
        assert config.implicit_wait == 10
        assert config.page_load_timeout == 30
        assert len(config.window_sizes) > 0
        assert len(config.user_agents) > 0

    def test_custom_config(self):
        """Test custom configuration values."""
        config = BrowserConfig(
            headless=True,
            use_profile=False,
            implicit_wait=20,
        )

        assert config.headless is True
        assert config.use_profile is False
        assert config.implicit_wait == 20

    def test_from_dict_empty(self):
        """Test creating config from empty dict."""
        config = BrowserConfig.from_dict({})

        assert config.headless is False
        assert config.use_profile is True

    def test_from_dict_with_values(self):
        """Test creating config from dict with values."""
        data = {
            "browser": {
                "headless": True,
                "use_profile": False,
                "profile_path": "/tmp/profile",
                "implicit_wait": 15,
                "page_load_timeout": 45,
            }
        }

        config = BrowserConfig.from_dict(data)

        assert config.headless is True
        assert config.use_profile is False
        assert config.profile_path == "/tmp/profile"
        assert config.implicit_wait == 15
        assert config.page_load_timeout == 45


class TestBezierCurve:
    """Test cases for BezierCurve class."""

    def test_calculate_point_start(self):
        """Test point at t=0 is the start point."""
        p0 = (0.0, 0.0)
        p1 = (100.0, 200.0)
        p2 = (200.0, 100.0)
        p3 = (300.0, 300.0)

        point = BezierCurve.calculate_point(0.0, p0, p1, p2, p3)

        assert point[0] == pytest.approx(0.0)
        assert point[1] == pytest.approx(0.0)

    def test_calculate_point_end(self):
        """Test point at t=1 is the end point."""
        p0 = (0.0, 0.0)
        p1 = (100.0, 200.0)
        p2 = (200.0, 100.0)
        p3 = (300.0, 300.0)

        point = BezierCurve.calculate_point(1.0, p0, p1, p2, p3)

        assert point[0] == pytest.approx(300.0)
        assert point[1] == pytest.approx(300.0)

    def test_calculate_point_middle(self):
        """Test point at t=0.5 is between start and end."""
        p0 = (0.0, 0.0)
        p1 = (100.0, 100.0)
        p2 = (200.0, 100.0)
        p3 = (300.0, 0.0)

        point = BezierCurve.calculate_point(0.5, p0, p1, p2, p3)

        assert 0 < point[0] < 300
        assert point[1] >= 0

    def test_generate_path(self):
        """Test path generation."""
        start = (0, 0)
        end = (100, 100)

        path = BezierCurve.generate_path(start, end, num_points=10)

        assert len(path) == 10
        assert path[0] == start
        assert path[-1] == end

    def test_generate_path_all_points_different(self):
        """Test that path points are generally different."""
        start = (0, 0)
        end = (200, 200)

        path = BezierCurve.generate_path(start, end, num_points=20)

        # Most consecutive points should be different
        different_count = sum(
            1 for i in range(len(path) - 1)
            if path[i] != path[i + 1]
        )
        assert different_count > len(path) // 2


class TestProcessCleaner:
    """Test cases for ProcessCleaner class."""

    def test_get_chrome_pids_returns_list(self):
        """Test that get_chrome_pids returns a list."""
        pids = ProcessCleaner.get_chrome_pids()
        assert isinstance(pids, list)

    def test_kill_process_nonexistent(self):
        """Test killing nonexistent process returns False."""
        # Use a very high PID that's unlikely to exist
        result = ProcessCleaner.kill_process(9999999)
        assert result is False

    def test_cleanup_profile_locks(self, temp_dir: Path):
        """Test cleaning up profile lock files."""
        # Create fake lock files
        lock_files = ["SingletonLock", "SingletonSocket", "SingletonCookie"]
        for lock_file in lock_files:
            (temp_dir / lock_file).touch()

        result = ProcessCleaner.cleanup_profile_locks(temp_dir)

        assert result is True
        for lock_file in lock_files:
            assert not (temp_dir / lock_file).exists()

    def test_cleanup_profile_locks_no_locks(self, temp_dir: Path):
        """Test cleanup when no lock files exist."""
        result = ProcessCleaner.cleanup_profile_locks(temp_dir)
        assert result is False


class TestMouseSimulator:
    """Test cases for MouseSimulator class."""

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver."""
        driver = MagicMock()
        driver.get_window_size.return_value = {"width": 1920, "height": 1080}
        return driver

    def test_init(self, mock_driver: MagicMock):
        """Test initialization."""
        simulator = MouseSimulator(mock_driver)
        assert simulator.driver is mock_driver

    def test_random_move(self, mock_driver: MagicMock):
        """Test random move doesn't raise exception."""
        simulator = MouseSimulator(mock_driver)

        # Should not raise
        simulator.random_move()

    def test_move_to_handles_exception(self, mock_driver: MagicMock):
        """Test move_to handles exceptions gracefully."""
        mock_driver.get_window_size.side_effect = Exception("Test error")
        simulator = MouseSimulator(mock_driver)

        # Should not raise, just log the error
        simulator.move_to(100, 100)


class TestScrollSimulator:
    """Test cases for ScrollSimulator class."""

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver."""
        driver = MagicMock()
        driver.execute_script.return_value = 1000
        return driver

    def test_init(self, mock_driver: MagicMock):
        """Test initialization."""
        simulator = ScrollSimulator(mock_driver)
        assert simulator.driver is mock_driver

    def test_scroll_by_smooth(self, mock_driver: MagicMock):
        """Test smooth scrolling."""
        simulator = ScrollSimulator(mock_driver)

        simulator.scroll_by(500, duration=0.1, smooth=True)

        assert mock_driver.execute_script.called

    def test_scroll_by_instant(self, mock_driver: MagicMock):
        """Test instant scrolling."""
        simulator = ScrollSimulator(mock_driver)

        simulator.scroll_by(500, smooth=False)

        mock_driver.execute_script.assert_called_with("window.scrollBy(0, 500);")

    def test_scroll_to_bottom(self, mock_driver: MagicMock):
        """Test scrolling to bottom."""
        mock_driver.execute_script.side_effect = [2000, 500]  # height, current
        simulator = ScrollSimulator(mock_driver)

        simulator.scroll_to_bottom(duration=0.1)

        assert mock_driver.execute_script.called

    def test_scroll_to_top(self, mock_driver: MagicMock):
        """Test scrolling to top."""
        mock_driver.execute_script.return_value = 500
        simulator = ScrollSimulator(mock_driver)

        simulator.scroll_to_top(duration=0.1)

        assert mock_driver.execute_script.called

    def test_random_scroll(self, mock_driver: MagicMock):
        """Test random scroll."""
        mock_driver.execute_script.return_value = 800
        simulator = ScrollSimulator(mock_driver)

        # Should not raise
        simulator.random_scroll()


class TestBrowserManager:
    """Test cases for BrowserManager class."""

    @pytest.fixture
    def manager(self) -> BrowserManager:
        """Create a browser manager instance."""
        return BrowserManager()

    @pytest.fixture
    def mock_uc(self):
        """Mock undetected_chromedriver."""
        with patch("modules.browser_manager.uc") as mock:
            mock_driver = MagicMock()
            mock.Chrome.return_value = mock_driver
            mock.ChromeOptions.return_value = MagicMock()
            yield mock, mock_driver

    def test_init_default_config(self, manager: BrowserManager):
        """Test initialization with default config."""
        assert manager.config is not None
        assert manager._driver is None

    def test_init_custom_config(self):
        """Test initialization with custom config."""
        config = BrowserConfig(headless=True)
        manager = BrowserManager(config)

        assert manager.config.headless is True

    def test_driver_property_not_started(self, manager: BrowserManager):
        """Test driver property raises when not started."""
        with pytest.raises(RuntimeError, match="Browser not started"):
            _ = manager.driver

    def test_is_running_false_when_not_started(self, manager: BrowserManager):
        """Test is_running returns False when not started."""
        assert manager.is_running() is False

    def test_get_random_user_agent(self, manager: BrowserManager):
        """Test getting random user agent."""
        ua = manager._get_random_user_agent()

        assert ua in manager.config.user_agents

    def test_get_random_window_size(self, manager: BrowserManager):
        """Test getting random window size."""
        size = manager._get_random_window_size()

        assert isinstance(size, tuple)
        assert len(size) == 2
        assert size[0] > 0
        assert size[1] > 0

    @patch.object(ProcessCleaner, "get_chrome_pids", return_value=[])
    @patch.object(ProcessCleaner, "cleanup_profile_locks", return_value=False)
    def test_cleanup_before_start(
        self, mock_cleanup: MagicMock, mock_pids: MagicMock, manager: BrowserManager
    ):
        """Test cleanup before start."""
        manager._cleanup_before_start()

        mock_pids.assert_called_once()

    def test_stop_when_not_running(self, manager: BrowserManager):
        """Test stop when browser not running."""
        # Should not raise
        manager.stop()

    def test_context_manager_calls_stop(self, manager: BrowserManager):
        """Test that context manager calls stop on exit."""
        with patch.object(manager, "start") as mock_start:
            with patch.object(manager, "stop") as mock_stop:
                mock_start.return_value = MagicMock()

                with manager:
                    pass

                mock_stop.assert_called_once()


class TestBrowserManagerWithDriver:
    """Test cases for BrowserManager with mocked driver."""

    @pytest.fixture
    def manager_with_driver(self) -> BrowserManager:
        """Create a browser manager with mocked driver."""
        manager = BrowserManager()
        mock_driver = MagicMock()
        mock_driver.current_url = "https://test.com"
        mock_driver.page_source = "<html></html>"
        mock_driver.get_cookies.return_value = []
        mock_driver.get_screenshot_as_png.return_value = b"PNG"
        mock_driver.get_window_size.return_value = {"width": 1920, "height": 1080}
        mock_driver.execute_script.return_value = 1000
        manager._driver = mock_driver
        return manager

    def test_is_running_true(self, manager_with_driver: BrowserManager):
        """Test is_running returns True when driver active."""
        assert manager_with_driver.is_running() is True

    def test_navigate(self, manager_with_driver: BrowserManager):
        """Test navigation."""
        result = manager_with_driver.navigate("https://test.com")

        assert result is True
        manager_with_driver._driver.get.assert_called_with("https://test.com")

    def test_navigate_with_wait(self, manager_with_driver: BrowserManager):
        """Test navigation with wait time."""
        result = manager_with_driver.navigate("https://test.com", wait_time=0.01)

        assert result is True

    def test_navigate_failure(self, manager_with_driver: BrowserManager):
        """Test navigation failure."""
        manager_with_driver._driver.get.side_effect = Exception("Failed")

        result = manager_with_driver.navigate("https://test.com")

        assert result is False

    def test_get_screenshot_as_png(self, manager_with_driver: BrowserManager):
        """Test getting screenshot."""
        result = manager_with_driver.get_screenshot_as_png()

        assert result == b"PNG"

    def test_get_page_source(self, manager_with_driver: BrowserManager):
        """Test getting page source."""
        result = manager_with_driver.get_page_source()

        assert result == "<html></html>"

    def test_get_current_url(self, manager_with_driver: BrowserManager):
        """Test getting current URL."""
        result = manager_with_driver.get_current_url()

        assert result == "https://test.com"

    def test_get_cookies(self, manager_with_driver: BrowserManager):
        """Test getting cookies."""
        result = manager_with_driver.get_cookies()

        assert result == []

    def test_execute_script(self, manager_with_driver: BrowserManager):
        """Test executing JavaScript."""
        result = manager_with_driver.execute_script("return 1 + 1")

        manager_with_driver._driver.execute_script.assert_called_with("return 1 + 1")

    def test_wait_random(self, manager_with_driver: BrowserManager):
        """Test random wait."""
        import time
        start = time.time()
        manager_with_driver.wait_random(0.01, 0.02)
        elapsed = time.time() - start

        assert elapsed >= 0.01

    def test_simulate_human_behavior(self, manager_with_driver: BrowserManager):
        """Test human behavior simulation."""
        # Should not raise
        manager_with_driver.simulate_human_behavior()

    def test_mouse_property(self, manager_with_driver: BrowserManager):
        """Test mouse property returns MouseSimulator."""
        mouse = manager_with_driver.mouse

        assert isinstance(mouse, MouseSimulator)
        # Should cache the simulator
        assert manager_with_driver.mouse is mouse

    def test_scroll_property(self, manager_with_driver: BrowserManager):
        """Test scroll property returns ScrollSimulator."""
        scroll = manager_with_driver.scroll

        assert isinstance(scroll, ScrollSimulator)
        # Should cache the simulator
        assert manager_with_driver.scroll is scroll


class TestCreateBrowserManager:
    """Test cases for factory function."""

    def test_create_with_empty_config(self):
        """Test creating with empty config."""
        manager = create_browser_manager({})

        assert isinstance(manager, BrowserManager)
        assert manager.config.headless is False

    def test_create_with_config(self):
        """Test creating with config."""
        config = {
            "browser": {
                "headless": True,
                "implicit_wait": 20,
            }
        }

        manager = create_browser_manager(config)

        assert manager.config.headless is True
        assert manager.config.implicit_wait == 20

    def test_create_with_none(self):
        """Test creating with None config."""
        manager = create_browser_manager(None)

        assert isinstance(manager, BrowserManager)
