"""Smart scheduler for monitoring with time-aware intervals."""

import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

from modules.logger import LoggerMixin


class SchedulerState(Enum):
    """States for scheduler state machine."""

    IDLE = "idle"
    CHECKING = "checking"
    WAITING = "waiting"
    BURST = "burst"
    JACKPOT = "jackpot"
    COOLDOWN = "cooldown"
    PAUSED = "paused"
    STOPPED = "stopped"


class TimePeriod(Enum):
    """Time periods for scheduling."""

    NIGHT = "night"  # 00:00 - 06:00
    MORNING = "morning"  # 06:00 - 12:00
    DAYTIME = "daytime"  # 12:00 - 18:00
    EVENING = "evening"  # 18:00 - 24:00


class CooldownReason(Enum):
    """Reasons for entering cooldown."""

    ERROR = "error"
    BLOCK = "block"
    RATE_LIMIT = "rate_limit"
    SESSION_EXPIRED = "session_expired"
    MANUAL = "manual"


@dataclass
class ScheduleConfig:
    """Configuration for scheduler."""

    # Time period intervals (in seconds)
    night_interval: int = 7200  # 2 hours
    morning_interval: int = 1800  # 30 minutes
    daytime_interval: int = 3600  # 1 hour
    evening_interval: int = 1800  # 30 minutes

    # Interval randomization (percentage)
    interval_jitter: float = 0.2  # ±20%

    # Burst mode settings
    burst_enabled: bool = True
    burst_interval: int = 60  # 1 minute during burst
    burst_duration: int = 600  # 10 minutes max burst
    burst_trigger_threshold: int = 200000  # Trigger burst on 200k+ offers

    # Cooldown settings
    cooldown_on_error: int = 1800  # 30 minutes
    cooldown_on_block: int = 7200  # 2 hours
    max_consecutive_errors: int = 3

    # Jackpot settings
    jackpot_threshold: int = 250000  # 250k points
    jackpot_hold_time: int = 3600  # 1 hour max hold

    # Time period definitions (hour ranges)
    night_hours: Tuple[int, int] = (0, 6)
    morning_hours: Tuple[int, int] = (6, 12)
    daytime_hours: Tuple[int, int] = (12, 18)
    evening_hours: Tuple[int, int] = (18, 24)

    @classmethod
    def from_dict(cls, config: Dict[str, Any]) -> "ScheduleConfig":
        """Create config from dictionary."""
        schedule_config = config.get("schedule", {})
        burst_config = schedule_config.get("burst_mode", {})

        return cls(
            night_interval=schedule_config.get("night", 7200),
            morning_interval=schedule_config.get("morning", 1800),
            daytime_interval=schedule_config.get("daytime", 3600),
            evening_interval=schedule_config.get("evening", 1800),
            burst_enabled=burst_config.get("enabled", True),
            burst_interval=burst_config.get("interval", 60),
            burst_duration=burst_config.get("duration", 600),
            burst_trigger_threshold=burst_config.get("trigger_threshold", 200000),
            cooldown_on_error=schedule_config.get("cooldown_on_error", 1800),
            cooldown_on_block=schedule_config.get("cooldown_on_block", 7200),
            max_consecutive_errors=schedule_config.get("max_consecutive_errors", 3),
            jackpot_threshold=schedule_config.get("jackpot_threshold", 250000),
        )


@dataclass
class SchedulerStatus:
    """Status information about the scheduler."""

    state: SchedulerState
    started_at: Optional[datetime] = None
    last_check: Optional[datetime] = None
    next_check: Optional[datetime] = None
    check_count: int = 0
    error_count: int = 0
    consecutive_errors: int = 0
    burst_started_at: Optional[datetime] = None
    cooldown_until: Optional[datetime] = None
    cooldown_reason: Optional[CooldownReason] = None
    jackpot_value: Optional[int] = None
    jackpot_started_at: Optional[datetime] = None
    current_period: Optional[TimePeriod] = None
    current_interval: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "state": self.state.value,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "last_check": self.last_check.isoformat() if self.last_check else None,
            "next_check": self.next_check.isoformat() if self.next_check else None,
            "check_count": self.check_count,
            "error_count": self.error_count,
            "consecutive_errors": self.consecutive_errors,
            "burst_started_at": self.burst_started_at.isoformat() if self.burst_started_at else None,
            "cooldown_until": self.cooldown_until.isoformat() if self.cooldown_until else None,
            "cooldown_reason": self.cooldown_reason.value if self.cooldown_reason else None,
            "jackpot_value": self.jackpot_value,
            "jackpot_started_at": self.jackpot_started_at.isoformat() if self.jackpot_started_at else None,
            "current_period": self.current_period.value if self.current_period else None,
            "current_interval": self.current_interval,
        }

    @property
    def is_in_cooldown(self) -> bool:
        """Check if currently in cooldown."""
        if self.cooldown_until:
            return datetime.now() < self.cooldown_until
        return False

    @property
    def cooldown_remaining(self) -> Optional[timedelta]:
        """Get remaining cooldown time."""
        if self.cooldown_until:
            remaining = self.cooldown_until - datetime.now()
            if remaining.total_seconds() > 0:
                return remaining
        return None

    @property
    def time_until_next_check(self) -> Optional[timedelta]:
        """Get time until next check."""
        if self.next_check:
            remaining = self.next_check - datetime.now()
            if remaining.total_seconds() > 0:
                return remaining
        return None

    @property
    def burst_duration(self) -> Optional[timedelta]:
        """Get burst mode duration."""
        if self.burst_started_at:
            return datetime.now() - self.burst_started_at
        return None

    @property
    def jackpot_duration(self) -> Optional[timedelta]:
        """Get jackpot mode duration."""
        if self.jackpot_started_at:
            return datetime.now() - self.jackpot_started_at
        return None


class Scheduler(LoggerMixin):
    """
    Smart scheduler with time-aware intervals and burst mode.

    Features:
    - Time period awareness (night/morning/daytime/evening)
    - Burst mode for high-value offers
    - Error cooldown with exponential backoff
    - Jackpot mode for maximum offers
    - State machine for control flow
    """

    def __init__(self, config: Optional[ScheduleConfig] = None):
        """
        Initialize scheduler.

        Args:
            config: Schedule configuration
        """
        self.config = config or ScheduleConfig()
        self._status = SchedulerStatus(state=SchedulerState.IDLE)
        self._callbacks: Dict[str, List[Callable]] = {
            "on_check_due": [],
            "on_burst_enter": [],
            "on_burst_exit": [],
            "on_jackpot_enter": [],
            "on_jackpot_exit": [],
            "on_cooldown_enter": [],
            "on_cooldown_exit": [],
            "on_state_change": [],
        }
        self._stop_requested = False

    @property
    def status(self) -> SchedulerStatus:
        """Get current scheduler status."""
        return self._status

    @property
    def state(self) -> SchedulerState:
        """Get current scheduler state."""
        return self._status.state

    def on(self, event: str, callback: Callable) -> None:
        """
        Register an event callback.

        Args:
            event: Event name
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

    def _set_state(self, new_state: SchedulerState) -> None:
        """Set scheduler state and emit event."""
        old_state = self._status.state
        if old_state != new_state:
            self._status.state = new_state
            self.logger.debug(f"State change: {old_state.value} -> {new_state.value}")
            self._emit("on_state_change", old_state, new_state)

    def get_current_period(self) -> TimePeriod:
        """Get the current time period."""
        hour = datetime.now().hour

        if self.config.night_hours[0] <= hour < self.config.night_hours[1]:
            return TimePeriod.NIGHT
        elif self.config.morning_hours[0] <= hour < self.config.morning_hours[1]:
            return TimePeriod.MORNING
        elif self.config.daytime_hours[0] <= hour < self.config.daytime_hours[1]:
            return TimePeriod.DAYTIME
        else:
            return TimePeriod.EVENING

    def get_base_interval(self, period: Optional[TimePeriod] = None) -> int:
        """
        Get base interval for a time period.

        Args:
            period: Time period (uses current if None)

        Returns:
            Interval in seconds
        """
        if period is None:
            period = self.get_current_period()

        intervals = {
            TimePeriod.NIGHT: self.config.night_interval,
            TimePeriod.MORNING: self.config.morning_interval,
            TimePeriod.DAYTIME: self.config.daytime_interval,
            TimePeriod.EVENING: self.config.evening_interval,
        }

        return intervals.get(period, self.config.daytime_interval)

    def calculate_interval(self, add_jitter: bool = True) -> int:
        """
        Calculate next check interval with jitter.

        Args:
            add_jitter: Whether to add random jitter

        Returns:
            Interval in seconds
        """
        # Use burst interval if in burst mode
        if self._status.state == SchedulerState.BURST:
            base = self.config.burst_interval
        else:
            base = self.get_base_interval()

        if add_jitter:
            jitter_range = base * self.config.interval_jitter
            jitter = random.uniform(-jitter_range, jitter_range)
            interval = int(base + jitter)
        else:
            interval = base

        # Ensure minimum interval
        return max(interval, 30)

    def start(self) -> None:
        """Start the scheduler."""
        now = datetime.now()
        self._status = SchedulerStatus(
            state=SchedulerState.IDLE,
            started_at=now,
            current_period=self.get_current_period(),
        )
        self._stop_requested = False
        self._set_state(SchedulerState.WAITING)
        self._schedule_next_check()
        self.logger.info(f"Scheduler started in {self._status.current_period.value} period")

    def stop(self) -> None:
        """Stop the scheduler."""
        self._stop_requested = True
        self._set_state(SchedulerState.STOPPED)
        self.logger.info("Scheduler stopped")

    def pause(self) -> None:
        """Pause the scheduler."""
        if self._status.state not in [SchedulerState.STOPPED, SchedulerState.PAUSED]:
            self._set_state(SchedulerState.PAUSED)
            self.logger.info("Scheduler paused")

    def resume(self) -> None:
        """Resume the scheduler."""
        if self._status.state == SchedulerState.PAUSED:
            self._set_state(SchedulerState.WAITING)
            self._schedule_next_check()
            self.logger.info("Scheduler resumed")

    def _schedule_next_check(self) -> None:
        """Schedule the next check."""
        interval = self.calculate_interval()
        self._status.next_check = datetime.now() + timedelta(seconds=interval)
        self._status.current_interval = interval
        self._status.current_period = self.get_current_period()
        self.logger.debug(f"Next check in {interval}s ({self._status.current_period.value})")

    def is_check_due(self) -> bool:
        """Check if a check is due."""
        if self._status.state in [SchedulerState.STOPPED, SchedulerState.PAUSED]:
            return False

        if self._status.state == SchedulerState.COOLDOWN:
            if self._status.is_in_cooldown:
                return False
            else:
                self._exit_cooldown()

        if self._status.state == SchedulerState.JACKPOT:
            return False

        if self._status.next_check:
            return datetime.now() >= self._status.next_check

        return True

    def mark_check_started(self) -> None:
        """Mark that a check has started."""
        self._set_state(SchedulerState.CHECKING)

    def mark_check_completed(self, offer_value: Optional[int] = None) -> None:
        """
        Mark that a check has completed.

        Args:
            offer_value: Value of offer found (if any)
        """
        now = datetime.now()
        self._status.last_check = now
        self._status.check_count += 1
        self._status.consecutive_errors = 0

        # Check for jackpot
        if offer_value and offer_value >= self.config.jackpot_threshold:
            self._enter_jackpot(offer_value)
            return

        # Check for burst mode trigger
        if (offer_value and
            offer_value >= self.config.burst_trigger_threshold and
            self._status.state != SchedulerState.BURST):
            self._enter_burst()
            self._schedule_next_check()
            self._emit("on_check_due")
            return

        # Check burst timeout if already in burst mode
        if self._status.state == SchedulerState.BURST:
            if self._is_burst_timeout():
                self._exit_burst()
            else:
                # Stay in burst mode
                self._schedule_next_check()
                self._emit("on_check_due")
                return

        # Schedule next check (normal mode)
        self._set_state(SchedulerState.WAITING)
        self._schedule_next_check()
        self._emit("on_check_due")

    def mark_check_failed(self, is_blocked: bool = False) -> None:
        """
        Mark that a check has failed.

        Args:
            is_blocked: Whether the failure was due to being blocked
        """
        self._status.error_count += 1
        self._status.consecutive_errors += 1

        if is_blocked:
            self._enter_cooldown(CooldownReason.BLOCK)
        elif self._status.consecutive_errors >= self.config.max_consecutive_errors:
            self._enter_cooldown(CooldownReason.ERROR)
        else:
            self._set_state(SchedulerState.WAITING)
            self._schedule_next_check()

    def _enter_burst(self) -> None:
        """Enter burst mode."""
        self._status.burst_started_at = datetime.now()
        self._set_state(SchedulerState.BURST)
        self.logger.info("Entered burst mode")
        self._emit("on_burst_enter")

    def _exit_burst(self) -> None:
        """Exit burst mode."""
        if self._status.state == SchedulerState.BURST:
            self._status.burst_started_at = None
            self._set_state(SchedulerState.WAITING)
            self.logger.info("Exited burst mode")
            self._emit("on_burst_exit")

    def _is_burst_timeout(self) -> bool:
        """Check if burst mode has timed out."""
        if self._status.burst_started_at:
            duration = datetime.now() - self._status.burst_started_at
            return duration.total_seconds() >= self.config.burst_duration
        return False

    def _enter_jackpot(self, offer_value: int) -> None:
        """Enter jackpot mode."""
        self._status.jackpot_value = offer_value
        self._status.jackpot_started_at = datetime.now()
        self._set_state(SchedulerState.JACKPOT)
        self.logger.info(f"Entered jackpot mode: {offer_value} points")
        self._emit("on_jackpot_enter", offer_value)

    def exit_jackpot(self) -> None:
        """Exit jackpot mode."""
        if self._status.state == SchedulerState.JACKPOT:
            self._status.jackpot_value = None
            self._status.jackpot_started_at = None
            self._set_state(SchedulerState.WAITING)
            self._schedule_next_check()
            self.logger.info("Exited jackpot mode")
            self._emit("on_jackpot_exit")

    def is_jackpot_timeout(self) -> bool:
        """Check if jackpot mode has timed out."""
        if self._status.jackpot_started_at:
            duration = datetime.now() - self._status.jackpot_started_at
            return duration.total_seconds() >= self.config.jackpot_hold_time
        return False

    def _enter_cooldown(self, reason: CooldownReason) -> None:
        """
        Enter cooldown mode.

        Args:
            reason: Reason for cooldown
        """
        if reason == CooldownReason.BLOCK:
            duration = self.config.cooldown_on_block
        else:
            duration = self.config.cooldown_on_error

        self._status.cooldown_until = datetime.now() + timedelta(seconds=duration)
        self._status.cooldown_reason = reason
        self._set_state(SchedulerState.COOLDOWN)
        self.logger.warning(f"Entered cooldown: {reason.value} for {duration}s")
        self._emit("on_cooldown_enter", reason, duration)

    def _exit_cooldown(self) -> None:
        """Exit cooldown mode."""
        if self._status.state == SchedulerState.COOLDOWN:
            self._status.cooldown_until = None
            self._status.cooldown_reason = None
            self._status.consecutive_errors = 0
            self._set_state(SchedulerState.WAITING)
            self._schedule_next_check()
            self.logger.info("Exited cooldown")
            self._emit("on_cooldown_exit")

    def force_cooldown(self, reason: CooldownReason, duration: Optional[int] = None) -> None:
        """
        Force enter cooldown mode.

        Args:
            reason: Reason for cooldown
            duration: Custom duration in seconds
        """
        if duration is None:
            if reason == CooldownReason.BLOCK:
                duration = self.config.cooldown_on_block
            else:
                duration = self.config.cooldown_on_error

        self._status.cooldown_until = datetime.now() + timedelta(seconds=duration)
        self._status.cooldown_reason = reason
        self._set_state(SchedulerState.COOLDOWN)
        self.logger.warning(f"Forced cooldown: {reason.value} for {duration}s")
        self._emit("on_cooldown_enter", reason, duration)

    def get_wait_time(self) -> float:
        """
        Get time to wait until next check.

        Returns:
            Seconds to wait (0 if check is due)
        """
        if self._status.state == SchedulerState.COOLDOWN:
            remaining = self._status.cooldown_remaining
            if remaining:
                return remaining.total_seconds()

        if self._status.next_check:
            remaining = self._status.next_check - datetime.now()
            if remaining.total_seconds() > 0:
                return remaining.total_seconds()

        return 0

    def run_loop(
        self,
        check_callback: Callable[[], Optional[int]],
        stop_callback: Optional[Callable[[], bool]] = None,
        sleep_callback: Optional[Callable[[float], None]] = None,
    ) -> None:
        """
        Run the scheduler loop.

        Args:
            check_callback: Function to call for each check, returns offer value or None
            stop_callback: Function to check if loop should stop
            sleep_callback: Function to call for sleeping (default: time.sleep)
        """
        if sleep_callback is None:
            sleep_callback = time.sleep

        self.start()

        while not self._stop_requested:
            # Check stop condition
            if stop_callback and stop_callback():
                break

            # Wait for next check
            wait_time = self.get_wait_time()
            if wait_time > 0:
                # Sleep in small increments to allow stopping
                while wait_time > 0 and not self._stop_requested:
                    sleep_time = min(wait_time, 1.0)
                    sleep_callback(sleep_time)
                    wait_time -= sleep_time

                    if stop_callback and stop_callback():
                        self._stop_requested = True
                        break

            if self._stop_requested:
                break

            # Check if due
            if not self.is_check_due():
                continue

            # Perform check
            self.mark_check_started()
            try:
                offer_value = check_callback()
                self.mark_check_completed(offer_value)
            except Exception as e:
                self.logger.error(f"Check failed: {e}")
                self.mark_check_failed()

        self.stop()

    def get_statistics(self) -> Dict[str, Any]:
        """Get scheduler statistics."""
        uptime = None
        if self._status.started_at:
            uptime = (datetime.now() - self._status.started_at).total_seconds()

        return {
            "state": self._status.state.value,
            "uptime_seconds": uptime,
            "check_count": self._status.check_count,
            "error_count": self._status.error_count,
            "current_period": self._status.current_period.value if self._status.current_period else None,
            "current_interval": self._status.current_interval,
            "in_burst": self._status.state == SchedulerState.BURST,
            "in_jackpot": self._status.state == SchedulerState.JACKPOT,
            "in_cooldown": self._status.state == SchedulerState.COOLDOWN,
        }


def create_scheduler(config: Optional[Dict[str, Any]] = None) -> Scheduler:
    """
    Factory function to create a Scheduler instance.

    Args:
        config: Optional configuration dictionary

    Returns:
        Configured Scheduler instance
    """
    schedule_config = ScheduleConfig.from_dict(config or {})
    return Scheduler(schedule_config)
