"""Browser manager for AmEx Welcome Bonus Monitor."""

import math
import os
import platform
import random
import signal
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from modules.logger import LoggerMixin


@dataclass
class BrowserConfig:
    """Configuration for browser manager."""

    headless: bool = False
    use_profile: bool = True
    profile_path: Optional[str] = None
    implicit_wait: int = 10
    page_load_timeout: int = 30
    script_timeout: int = 30
    window_sizes: List[List[int]] = field(default_factory=lambda: [
        [1920, 1080],
        [1440, 900],
        [1536, 864],
        [1366, 768],
        [1280, 720],
    ])
    user_agents: List[str] = field(default_factory=lambda: [
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    ])

    @classmethod
    def from_dict(cls, config: Dict[str, Any]) -> "BrowserConfig":
        """Create config from dictionary."""
        browser_config = config.get("browser", {})
        return cls(
            headless=browser_config.get("headless", False),
            use_profile=browser_config.get("use_profile", True),
            profile_path=browser_config.get("profile_path"),
            implicit_wait=browser_config.get("implicit_wait", 10),
            page_load_timeout=browser_config.get("page_load_timeout", 30),
            script_timeout=browser_config.get("script_timeout", 30),
            window_sizes=browser_config.get("window_sizes", cls().window_sizes),
            user_agents=browser_config.get("user_agents", cls().user_agents),
        )


class BezierCurve:
    """Generate Bezier curve for smooth mouse movements."""

    @staticmethod
    def calculate_point(
        t: float,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        p2: Tuple[float, float],
        p3: Tuple[float, float],
    ) -> Tuple[float, float]:
        """
        Calculate point on cubic Bezier curve.

        Args:
            t: Parameter from 0 to 1
            p0, p1, p2, p3: Control points

        Returns:
            Point (x, y) on the curve
        """
        u = 1 - t
        tt = t * t
        uu = u * u
        uuu = uu * u
        ttt = tt * t

        x = uuu * p0[0] + 3 * uu * t * p1[0] + 3 * u * tt * p2[0] + ttt * p3[0]
        y = uuu * p0[1] + 3 * uu * t * p1[1] + 3 * u * tt * p2[1] + ttt * p3[1]

        return (x, y)

    @classmethod
    def generate_path(
        cls,
        start: Tuple[int, int],
        end: Tuple[int, int],
        num_points: int = 50,
    ) -> List[Tuple[int, int]]:
        """
        Generate a path of points along a Bezier curve.

        Args:
            start: Starting point (x, y)
            end: Ending point (x, y)
            num_points: Number of points in the path

        Returns:
            List of points along the curve
        """
        # Generate random control points for natural movement
        dx = end[0] - start[0]
        dy = end[1] - start[1]

        # Control points with some randomness
        offset_x = random.uniform(-abs(dx) * 0.3, abs(dx) * 0.3)
        offset_y = random.uniform(-abs(dy) * 0.3, abs(dy) * 0.3)

        p0 = (float(start[0]), float(start[1]))
        p1 = (start[0] + dx * 0.3 + offset_x, start[1] + dy * 0.3 + offset_y)
        p2 = (start[0] + dx * 0.7 - offset_x, start[1] + dy * 0.7 - offset_y)
        p3 = (float(end[0]), float(end[1]))

        points = []
        for i in range(num_points):
            t = i / (num_points - 1)
            point = cls.calculate_point(t, p0, p1, p2, p3)
            points.append((int(point[0]), int(point[1])))

        return points


class ProcessCleaner(LoggerMixin):
    """Utility class for cleaning up browser processes."""

    CHROME_PROCESS_NAMES = [
        "chrome",
        "Chrome",
        "Google Chrome",
        "chromedriver",
    ]

    @classmethod
    def get_chrome_pids(cls) -> List[int]:
        """Get PIDs of running Chrome processes."""
        pids = []

        if platform.system() == "Darwin":  # macOS
            for name in cls.CHROME_PROCESS_NAMES:
                try:
                    result = subprocess.run(
                        ["pgrep", "-f", name],
                        capture_output=True,
                        text=True,
                        timeout=5,
                    )
                    if result.returncode == 0:
                        for line in result.stdout.strip().split("\n"):
                            if line:
                                pids.append(int(line))
                except (subprocess.TimeoutExpired, ValueError):
                    continue

        elif platform.system() == "Windows":
            try:
                result = subprocess.run(
                    ["tasklist", "/FI", "IMAGENAME eq chrome.exe", "/FO", "CSV"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if result.returncode == 0:
                    for line in result.stdout.strip().split("\n")[1:]:
                        if line:
                            parts = line.split(",")
                            if len(parts) >= 2:
                                pid_str = parts[1].strip('"')
                                pids.append(int(pid_str))
            except (subprocess.TimeoutExpired, ValueError):
                pass

        return list(set(pids))

    @classmethod
    def kill_process(cls, pid: int) -> bool:
        """Kill a process by PID."""
        try:
            os.kill(pid, signal.SIGTERM)
            return True
        except (OSError, ProcessLookupError):
            return False

    @classmethod
    def cleanup_chrome_processes(
        cls, exclude_pids: Optional[List[int]] = None
    ) -> int:
        """
        Kill orphaned Chrome processes.

        Args:
            exclude_pids: PIDs to exclude from cleanup

        Returns:
            Number of processes killed
        """
        exclude_pids = exclude_pids or []
        pids = cls.get_chrome_pids()
        killed = 0

        for pid in pids:
            if pid not in exclude_pids:
                if cls.kill_process(pid):
                    killed += 1

        return killed

    @classmethod
    def cleanup_profile_locks(cls, profile_path: Union[str, Path]) -> bool:
        """
        Clean up Chrome profile lock files.

        Args:
            profile_path: Path to Chrome profile directory

        Returns:
            True if cleanup was successful
        """
        profile_path = Path(profile_path)
        lock_files = [
            "SingletonLock",
            "SingletonSocket",
            "SingletonCookie",
        ]

        cleaned = False
        for lock_file in lock_files:
            lock_path = profile_path / lock_file
            if lock_path.exists():
                try:
                    lock_path.unlink()
                    cleaned = True
                except OSError:
                    pass

        return cleaned


class MouseSimulator(LoggerMixin):
    """Simulate human-like mouse movements."""

    def __init__(self, driver: Any):
        """
        Initialize mouse simulator.

        Args:
            driver: Selenium WebDriver instance
        """
        self.driver = driver

    def move_to(
        self,
        x: int,
        y: int,
        duration: float = 0.5,
    ) -> None:
        """
        Move mouse to position using Bezier curve.

        Args:
            x: Target X coordinate
            y: Target Y coordinate
            duration: Movement duration in seconds
        """
        try:
            from selenium.webdriver.common.action_chains import ActionChains

            # Get current mouse position (approximate from viewport center)
            viewport_size = self.driver.get_window_size()
            current_x = viewport_size["width"] // 2
            current_y = viewport_size["height"] // 2

            # Generate Bezier path
            path = BezierCurve.generate_path(
                (current_x, current_y),
                (x, y),
                num_points=max(10, int(duration * 50)),
            )

            actions = ActionChains(self.driver)
            delay = duration / len(path)

            for point in path:
                # Move relative to current position
                actions.move_by_offset(
                    point[0] - current_x,
                    point[1] - current_y,
                )
                current_x, current_y = point
                time.sleep(delay * random.uniform(0.8, 1.2))

            actions.perform()

        except Exception as e:
            self.logger.debug(f"Mouse movement failed: {e}")

    def random_move(self) -> None:
        """Perform a random mouse movement within viewport."""
        try:
            viewport_size = self.driver.get_window_size()
            x = random.randint(100, viewport_size["width"] - 100)
            y = random.randint(100, viewport_size["height"] - 100)
            self.move_to(x, y, duration=random.uniform(0.3, 0.8))
        except Exception as e:
            self.logger.debug(f"Random mouse move failed: {e}")


class ScrollSimulator(LoggerMixin):
    """Simulate human-like scrolling behavior."""

    def __init__(self, driver: Any):
        """
        Initialize scroll simulator.

        Args:
            driver: Selenium WebDriver instance
        """
        self.driver = driver

    def scroll_by(
        self,
        pixels: int,
        duration: float = 1.0,
        smooth: bool = True,
    ) -> None:
        """
        Scroll by a number of pixels.

        Args:
            pixels: Pixels to scroll (positive = down, negative = up)
            duration: Scroll duration in seconds
            smooth: Use smooth scrolling
        """
        try:
            if smooth:
                # Smooth scroll with easing
                steps = max(10, int(duration * 20))
                pixels_per_step = pixels / steps

                for i in range(steps):
                    # Ease in-out effect
                    t = i / steps
                    eased = t * t * (3 - 2 * t)  # Smoothstep
                    scroll_amount = int(pixels_per_step * (1 + 0.3 * math.sin(t * math.pi)))

                    self.driver.execute_script(f"window.scrollBy(0, {scroll_amount});")
                    time.sleep(duration / steps * random.uniform(0.8, 1.2))
            else:
                self.driver.execute_script(f"window.scrollBy(0, {pixels});")

        except Exception as e:
            self.logger.debug(f"Scroll failed: {e}")

    def scroll_to_bottom(self, duration: float = 2.0) -> None:
        """Scroll to page bottom gradually."""
        try:
            total_height = self.driver.execute_script(
                "return document.body.scrollHeight"
            )
            current_pos = self.driver.execute_script("return window.pageYOffset")
            remaining = total_height - current_pos

            if remaining > 0:
                self.scroll_by(remaining, duration)

        except Exception as e:
            self.logger.debug(f"Scroll to bottom failed: {e}")

    def scroll_to_top(self, duration: float = 1.0) -> None:
        """Scroll to page top gradually."""
        try:
            current_pos = self.driver.execute_script("return window.pageYOffset")
            if current_pos > 0:
                self.scroll_by(-current_pos, duration)

        except Exception as e:
            self.logger.debug(f"Scroll to top failed: {e}")

    def random_scroll(self) -> None:
        """Perform a random scroll action."""
        try:
            viewport_height = self.driver.execute_script("return window.innerHeight")
            scroll_amount = random.randint(
                int(viewport_height * 0.3),
                int(viewport_height * 0.8),
            )

            # 70% chance to scroll down, 30% up
            if random.random() > 0.3:
                self.scroll_by(scroll_amount, random.uniform(0.5, 1.5))
            else:
                self.scroll_by(-scroll_amount, random.uniform(0.5, 1.5))

        except Exception as e:
            self.logger.debug(f"Random scroll failed: {e}")


class BrowserManager(LoggerMixin):
    """
    Manages Chrome browser lifecycle with anti-detection features.

    Features:
    - undetected-chromedriver integration
    - Random User-Agent and window size
    - Profile lock cleanup
    - Process cleanup on exit
    - Human-like interaction simulation
    - Context manager support
    """

    def __init__(self, config: Optional[BrowserConfig] = None):
        """
        Initialize browser manager.

        Args:
            config: Browser configuration
        """
        self.config = config or BrowserConfig()
        self._driver = None
        self._original_pids: List[int] = []
        self._mouse_simulator: Optional[MouseSimulator] = None
        self._scroll_simulator: Optional[ScrollSimulator] = None

    @property
    def driver(self) -> Any:
        """Get the WebDriver instance."""
        if self._driver is None:
            raise RuntimeError("Browser not started. Call start() first.")
        return self._driver

    @property
    def mouse(self) -> MouseSimulator:
        """Get mouse simulator."""
        if self._mouse_simulator is None:
            self._mouse_simulator = MouseSimulator(self.driver)
        return self._mouse_simulator

    @property
    def scroll(self) -> ScrollSimulator:
        """Get scroll simulator."""
        if self._scroll_simulator is None:
            self._scroll_simulator = ScrollSimulator(self.driver)
        return self._scroll_simulator

    def _get_random_user_agent(self) -> str:
        """Get a random User-Agent string."""
        return random.choice(self.config.user_agents)

    def _get_random_window_size(self) -> Tuple[int, int]:
        """Get a random window size."""
        size = random.choice(self.config.window_sizes)
        return (size[0], size[1])

    def _cleanup_before_start(self) -> None:
        """Clean up before starting browser."""
        # Record existing Chrome PIDs to exclude from cleanup later
        self._original_pids = ProcessCleaner.get_chrome_pids()

        # Clean up profile locks if using profile
        if self.config.use_profile and self.config.profile_path:
            profile_path = Path(self.config.profile_path)
            if profile_path.exists():
                ProcessCleaner.cleanup_profile_locks(profile_path)
                self.logger.debug("Cleaned up profile lock files")

    def start(self) -> Any:
        """
        Start the browser.

        Returns:
            WebDriver instance
        """
        self._cleanup_before_start()

        try:
            import undetected_chromedriver as uc

            options = uc.ChromeOptions()

            # Set User-Agent
            user_agent = self._get_random_user_agent()
            options.add_argument(f"--user-agent={user_agent}")

            # Headless mode
            if self.config.headless:
                options.add_argument("--headless=new")

            # Additional anti-detection options
            options.add_argument("--disable-blink-features=AutomationControlled")
            options.add_argument("--disable-infobars")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-gpu")

            # Profile settings
            if self.config.use_profile and self.config.profile_path:
                profile_path = Path(self.config.profile_path)
                profile_path.mkdir(parents=True, exist_ok=True)
                options.add_argument(f"--user-data-dir={profile_path}")

            # Create driver
            self._driver = uc.Chrome(options=options)

            # Set timeouts
            self._driver.implicitly_wait(self.config.implicit_wait)
            self._driver.set_page_load_timeout(self.config.page_load_timeout)
            self._driver.set_script_timeout(self.config.script_timeout)

            # Set window size
            width, height = self._get_random_window_size()
            self._driver.set_window_size(width, height)

            self.logger.info(
                f"Browser started (UA: {user_agent[:50]}..., Size: {width}x{height})"
            )

            return self._driver

        except ImportError:
            self.logger.error(
                "undetected-chromedriver not installed. "
                "Install with: pip install undetected-chromedriver"
            )
            raise

    def stop(self) -> None:
        """Stop the browser and clean up."""
        if self._driver is not None:
            try:
                self._driver.quit()
                self.logger.info("Browser stopped")
            except Exception as e:
                self.logger.warning(f"Error stopping browser: {e}")
            finally:
                self._driver = None
                self._mouse_simulator = None
                self._scroll_simulator = None

        # Clean up orphaned processes
        killed = ProcessCleaner.cleanup_chrome_processes(self._original_pids)
        if killed > 0:
            self.logger.debug(f"Cleaned up {killed} orphaned Chrome processes")

    def restart(self) -> Any:
        """Restart the browser."""
        self.stop()
        time.sleep(1)  # Brief pause before restart
        return self.start()

    def is_running(self) -> bool:
        """Check if browser is running."""
        if self._driver is None:
            return False

        try:
            # Try to get current URL to verify browser is responsive
            _ = self._driver.current_url
            return True
        except Exception:
            return False

    def navigate(self, url: str, wait_time: Optional[float] = None) -> bool:
        """
        Navigate to a URL.

        Args:
            url: URL to navigate to
            wait_time: Optional time to wait after navigation

        Returns:
            True if navigation successful
        """
        try:
            self.driver.get(url)

            if wait_time:
                time.sleep(wait_time)

            self.logger.debug(f"Navigated to: {url}")
            return True

        except Exception as e:
            self.logger.error(f"Navigation failed: {e}")
            return False

    def wait_random(self, min_seconds: float = 2.0, max_seconds: float = 5.0) -> None:
        """Wait for a random duration."""
        wait_time = random.uniform(min_seconds, max_seconds)
        time.sleep(wait_time)

    def simulate_human_behavior(self) -> None:
        """Simulate random human-like behavior."""
        # Random mouse movement
        if random.random() > 0.5:
            self.mouse.random_move()

        # Random scroll
        if random.random() > 0.5:
            self.scroll.random_scroll()

        # Random wait
        self.wait_random(0.5, 2.0)

    def get_screenshot_as_png(self) -> bytes:
        """Get screenshot as PNG bytes."""
        return self.driver.get_screenshot_as_png()

    def get_page_source(self) -> str:
        """Get current page source."""
        return self.driver.page_source

    def get_current_url(self) -> str:
        """Get current URL."""
        return self.driver.current_url

    def get_cookies(self) -> List[Dict[str, Any]]:
        """Get all cookies."""
        return self.driver.get_cookies()

    def execute_script(self, script: str, *args: Any) -> Any:
        """Execute JavaScript."""
        return self.driver.execute_script(script, *args)

    def __enter__(self) -> "BrowserManager":
        """Context manager entry."""
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Context manager exit."""
        self.stop()


def create_browser_manager(
    config: Optional[Dict[str, Any]] = None
) -> BrowserManager:
    """
    Factory function to create a BrowserManager instance.

    Args:
        config: Optional configuration dictionary

    Returns:
        Configured BrowserManager instance
    """
    browser_config = BrowserConfig.from_dict(config or {})
    return BrowserManager(browser_config)
