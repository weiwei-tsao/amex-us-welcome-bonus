"""Session keeper for maintaining browser sessions."""

import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

from modules.logger import LoggerMixin


class SessionState(Enum):
    """States for session keeper state machine."""

    IDLE = "idle"
    ACTIVE = "active"
    KEEPALIVE = "keepalive"
    JACKPOT = "jackpot"
    EXPIRED = "expired"
    ERROR = "error"


class JackpotAction(Enum):
    """Actions available in jackpot mode."""

    HOLD = "hold"  # Keep session active, don't navigate
    VERIFY = "verify"  # Verify offer in new tab
    NOTIFY = "notify"  # Send notification
    SCREENSHOT = "screenshot"  # Take screenshot
    EXIT = "exit"  # Exit jackpot mode


@dataclass
class SessionConfig:
    """Configuration for session keeper."""

    # Keep-alive settings
    keepalive_interval: int = 120  # seconds between keepalive actions
    keepalive_timeout: int = 14400  # 4 hours max session time
    min_interaction_delay: float = 0.5
    max_interaction_delay: float = 2.0

    # Session validation
    session_check_interval: int = 300  # seconds between session checks
    max_session_errors: int = 3

    # Jackpot mode settings
    jackpot_timeout: int = 3600  # 1 hour max jackpot time
    jackpot_verify_interval: int = 60  # seconds between verification checks

    # Expiration detection
    expiration_keywords: List[str] = field(default_factory=lambda: [
        "session expired",
        "session has expired",
        "please log in",
        "login required",
        "sign in",
        "timed out",
    ])

    @classmethod
    def from_dict(cls, config: Dict[str, Any]) -> "SessionConfig":
        """Create config from dictionary."""
        jackpot_config = config.get("jackpot_mode", {})
        return cls(
            keepalive_interval=jackpot_config.get("keepalive_interval", 120),
            keepalive_timeout=jackpot_config.get("keepalive_timeout", 14400),
            jackpot_timeout=jackpot_config.get("jackpot_timeout", 3600),
        )


@dataclass
class SessionStatus:
    """Status information about the current session."""

    state: SessionState
    started_at: Optional[datetime] = None
    last_activity: Optional[datetime] = None
    last_keepalive: Optional[datetime] = None
    error_count: int = 0
    keepalive_count: int = 0
    jackpot_value: Optional[int] = None
    jackpot_started_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "state": self.state.value,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "last_activity": self.last_activity.isoformat() if self.last_activity else None,
            "last_keepalive": self.last_keepalive.isoformat() if self.last_keepalive else None,
            "error_count": self.error_count,
            "keepalive_count": self.keepalive_count,
            "jackpot_value": self.jackpot_value,
            "jackpot_started_at": self.jackpot_started_at.isoformat() if self.jackpot_started_at else None,
        }

    @property
    def session_duration(self) -> Optional[timedelta]:
        """Get session duration."""
        if self.started_at:
            return datetime.now() - self.started_at
        return None

    @property
    def time_since_activity(self) -> Optional[timedelta]:
        """Get time since last activity."""
        if self.last_activity:
            return datetime.now() - self.last_activity
        return None

    @property
    def jackpot_duration(self) -> Optional[timedelta]:
        """Get jackpot mode duration."""
        if self.jackpot_started_at:
            return datetime.now() - self.jackpot_started_at
        return None


class MicroInteraction(LoggerMixin):
    """Performs micro-interactions to keep session alive."""

    def __init__(self, driver: Any):
        """
        Initialize micro-interaction handler.

        Args:
            driver: Selenium WebDriver instance
        """
        self.driver = driver

    def random_scroll(self) -> bool:
        """Perform a random small scroll."""
        try:
            # Small scroll up or down
            direction = random.choice([1, -1])
            amount = random.randint(50, 150) * direction

            self.driver.execute_script(f"window.scrollBy(0, {amount});")
            time.sleep(random.uniform(0.1, 0.3))

            # Sometimes scroll back a bit
            if random.random() > 0.7:
                self.driver.execute_script(f"window.scrollBy(0, {-amount // 2});")

            return True
        except Exception as e:
            self.logger.debug(f"Scroll interaction failed: {e}")
            return False

    def random_mouse_move(self) -> bool:
        """Perform a random mouse movement."""
        try:
            from selenium.webdriver.common.action_chains import ActionChains

            # Get viewport size
            viewport = self.driver.get_window_size()
            x = random.randint(100, viewport["width"] - 100)
            y = random.randint(100, viewport["height"] - 100)

            # Move to random position
            actions = ActionChains(self.driver)
            element = self.driver.find_element("tag name", "body")
            actions.move_to_element_with_offset(element, x, y)
            actions.perform()

            return True
        except Exception as e:
            self.logger.debug(f"Mouse move interaction failed: {e}")
            return False

    def focus_window(self) -> bool:
        """Ensure window has focus."""
        try:
            self.driver.execute_script("window.focus();")
            return True
        except Exception as e:
            self.logger.debug(f"Focus window failed: {e}")
            return False

    def trigger_activity(self) -> bool:
        """Trigger browser activity to prevent timeout."""
        try:
            # Execute a simple script to trigger activity
            self.driver.execute_script("void(0);")
            return True
        except Exception as e:
            self.logger.debug(f"Activity trigger failed: {e}")
            return False

    def perform_random_interaction(self) -> bool:
        """Perform a random interaction."""
        interactions = [
            (self.random_scroll, 0.4),
            (self.random_mouse_move, 0.3),
            (self.focus_window, 0.2),
            (self.trigger_activity, 0.1),
        ]

        # Weighted random selection
        rand = random.random()
        cumulative = 0.0

        for func, weight in interactions:
            cumulative += weight
            if rand <= cumulative:
                return func()

        return self.trigger_activity()


class SessionKeeper(LoggerMixin):
    """
    Keeps browser sessions alive and manages jackpot mode.

    Features:
    - Micro-interactions to prevent session timeout
    - Session expiration detection
    - Jackpot mode state machine
    - New tab verification
    - Configurable timeouts
    """

    def __init__(
        self,
        driver: Any,
        config: Optional[SessionConfig] = None,
    ):
        """
        Initialize session keeper.

        Args:
            driver: Selenium WebDriver instance
            config: Session configuration
        """
        self.driver = driver
        self.config = config or SessionConfig()
        self._status = SessionStatus(state=SessionState.IDLE)
        self._interaction = MicroInteraction(driver)
        self._callbacks: Dict[str, List[Callable]] = {
            "on_keepalive": [],
            "on_session_expired": [],
            "on_jackpot_enter": [],
            "on_jackpot_exit": [],
            "on_error": [],
        }
        self._original_window: Optional[str] = None
        self._verification_tab: Optional[str] = None

    @property
    def status(self) -> SessionStatus:
        """Get current session status."""
        return self._status

    @property
    def state(self) -> SessionState:
        """Get current session state."""
        return self._status.state

    def on(self, event: str, callback: Callable) -> None:
        """
        Register an event callback.

        Args:
            event: Event name (on_keepalive, on_session_expired, etc.)
            callback: Callback function
        """
        if event in self._callbacks:
            self._callbacks[event].append(callback)

    def _emit(self, event: str, *args: Any) -> None:
        """Emit an event to all registered callbacks."""
        if event in self._callbacks:
            for callback in self._callbacks[event]:
                try:
                    callback(*args)
                except Exception as e:
                    self.logger.warning(f"Event callback error: {e}")

    def start(self) -> None:
        """Start session tracking."""
        now = datetime.now()
        self._status = SessionStatus(
            state=SessionState.ACTIVE,
            started_at=now,
            last_activity=now,
        )
        self._original_window = self.driver.current_window_handle
        self.logger.info("Session started")

    def stop(self) -> None:
        """Stop session tracking."""
        self._close_verification_tab()
        self._status.state = SessionState.IDLE
        self.logger.info("Session stopped")

    def is_session_valid(self) -> bool:
        """
        Check if the current session is still valid.

        Returns:
            True if session appears valid
        """
        try:
            page_source = self.driver.page_source.lower()

            # Check for expiration keywords
            for keyword in self.config.expiration_keywords:
                if keyword in page_source:
                    self.logger.warning(f"Session expired: found '{keyword}'")
                    self._status.state = SessionState.EXPIRED
                    self._emit("on_session_expired")
                    return False

            return True

        except Exception as e:
            self.logger.error(f"Session validation error: {e}")
            self._status.error_count += 1
            return False

    def is_session_timeout(self) -> bool:
        """Check if session has exceeded maximum time."""
        if self._status.started_at:
            duration = datetime.now() - self._status.started_at
            if duration.total_seconds() > self.config.keepalive_timeout:
                self.logger.warning("Session timeout exceeded")
                return True
        return False

    def needs_keepalive(self) -> bool:
        """Check if keepalive action is needed."""
        if self._status.last_keepalive is None:
            return True

        elapsed = datetime.now() - self._status.last_keepalive
        return elapsed.total_seconds() >= self.config.keepalive_interval

    def perform_keepalive(self) -> bool:
        """
        Perform keepalive action.

        Returns:
            True if keepalive was successful
        """
        if self._status.state not in [SessionState.ACTIVE, SessionState.KEEPALIVE]:
            return False

        self._status.state = SessionState.KEEPALIVE

        # Random delay before interaction
        time.sleep(random.uniform(
            self.config.min_interaction_delay,
            self.config.max_interaction_delay,
        ))

        # Perform interaction
        success = self._interaction.perform_random_interaction()

        if success:
            self._status.last_keepalive = datetime.now()
            self._status.last_activity = datetime.now()
            self._status.keepalive_count += 1
            self._emit("on_keepalive")

        self._status.state = SessionState.ACTIVE
        return success

    def enter_jackpot_mode(self, offer_value: int) -> None:
        """
        Enter jackpot mode for high-value offer.

        Args:
            offer_value: The offer value that triggered jackpot
        """
        self._status.state = SessionState.JACKPOT
        self._status.jackpot_value = offer_value
        self._status.jackpot_started_at = datetime.now()
        self.logger.info(f"Entered jackpot mode: {offer_value} points")
        self._emit("on_jackpot_enter", offer_value)

    def exit_jackpot_mode(self) -> None:
        """Exit jackpot mode."""
        if self._status.state == SessionState.JACKPOT:
            self._close_verification_tab()
            self._status.state = SessionState.ACTIVE
            self._status.jackpot_value = None
            self._status.jackpot_started_at = None
            self.logger.info("Exited jackpot mode")
            self._emit("on_jackpot_exit")

    def is_jackpot_timeout(self) -> bool:
        """Check if jackpot mode has exceeded maximum time."""
        if self._status.jackpot_started_at:
            duration = datetime.now() - self._status.jackpot_started_at
            if duration.total_seconds() > self.config.jackpot_timeout:
                self.logger.warning("Jackpot timeout exceeded")
                return True
        return False

    def open_verification_tab(self, url: str) -> bool:
        """
        Open a new tab for offer verification.

        Args:
            url: URL to open in verification tab

        Returns:
            True if tab was opened successfully
        """
        try:
            # Save original window
            self._original_window = self.driver.current_window_handle

            # Open new tab
            self.driver.execute_script(f"window.open('{url}', '_blank');")
            time.sleep(0.5)

            # Switch to new tab
            windows = self.driver.window_handles
            for window in windows:
                if window != self._original_window:
                    self._verification_tab = window
                    self.driver.switch_to.window(window)
                    self.logger.debug("Opened verification tab")
                    return True

            return False

        except Exception as e:
            self.logger.error(f"Failed to open verification tab: {e}")
            return False

    def switch_to_main_tab(self) -> bool:
        """Switch back to the main tab."""
        try:
            if self._original_window:
                self.driver.switch_to.window(self._original_window)
                return True
            return False
        except Exception as e:
            self.logger.error(f"Failed to switch to main tab: {e}")
            return False

    def switch_to_verification_tab(self) -> bool:
        """Switch to the verification tab."""
        try:
            if self._verification_tab:
                self.driver.switch_to.window(self._verification_tab)
                return True
            return False
        except Exception as e:
            self.logger.error(f"Failed to switch to verification tab: {e}")
            return False

    def _close_verification_tab(self) -> None:
        """Close the verification tab if open."""
        try:
            if self._verification_tab:
                current = self.driver.current_window_handle
                self.driver.switch_to.window(self._verification_tab)
                self.driver.close()
                self._verification_tab = None

                # Switch back to original
                if self._original_window and current != self._verification_tab:
                    self.driver.switch_to.window(self._original_window)
        except Exception as e:
            self.logger.debug(f"Error closing verification tab: {e}")

    def verify_offer_in_new_tab(self, url: str) -> Optional[str]:
        """
        Open URL in new tab and return page source for verification.

        Args:
            url: URL to verify

        Returns:
            Page source or None if failed
        """
        if not self.open_verification_tab(url):
            return None

        try:
            time.sleep(2)  # Wait for page load
            return self.driver.page_source
        except Exception as e:
            self.logger.error(f"Verification failed: {e}")
            return None
        finally:
            self.switch_to_main_tab()

    def run_keepalive_loop(
        self,
        duration: Optional[int] = None,
        on_iteration: Optional[Callable[[], bool]] = None,
    ) -> None:
        """
        Run keepalive loop for specified duration.

        Args:
            duration: Duration in seconds (None for indefinite)
            on_iteration: Callback for each iteration, return False to stop
        """
        start_time = datetime.now()

        while True:
            # Check duration limit
            if duration:
                elapsed = (datetime.now() - start_time).total_seconds()
                if elapsed >= duration:
                    self.logger.info("Keepalive loop duration reached")
                    break

            # Check session timeout
            if self.is_session_timeout():
                self._status.state = SessionState.EXPIRED
                break

            # Check jackpot timeout
            if self._status.state == SessionState.JACKPOT:
                if self.is_jackpot_timeout():
                    self.exit_jackpot_mode()

            # Perform keepalive if needed
            if self.needs_keepalive():
                self.perform_keepalive()

            # Check session validity periodically
            if not self.is_session_valid():
                break

            # Call iteration callback
            if on_iteration and not on_iteration():
                self.logger.info("Keepalive loop stopped by callback")
                break

            # Wait before next iteration
            time.sleep(min(10, self.config.keepalive_interval // 10))


def create_session_keeper(
    driver: Any,
    config: Optional[Dict[str, Any]] = None,
) -> SessionKeeper:
    """
    Factory function to create a SessionKeeper instance.

    Args:
        driver: Selenium WebDriver instance
        config: Optional configuration dictionary

    Returns:
        Configured SessionKeeper instance
    """
    session_config = SessionConfig.from_dict(config or {})
    return SessionKeeper(driver, session_config)
