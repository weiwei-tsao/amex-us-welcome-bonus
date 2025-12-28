"""Tests for scheduler module."""

from datetime import datetime, timedelta
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from modules.scheduler import (
    CooldownReason,
    ScheduleConfig,
    Scheduler,
    SchedulerState,
    SchedulerStatus,
    TimePeriod,
    create_scheduler,
)


class TestScheduleConfig:
    """Test cases for ScheduleConfig dataclass."""

    def test_default_config(self):
        """Test default configuration values."""
        config = ScheduleConfig()

        assert config.night_interval == 7200
        assert config.morning_interval == 1800
        assert config.daytime_interval == 3600
        assert config.evening_interval == 1800
        assert config.burst_enabled is True
        assert config.burst_interval == 60
        assert config.jackpot_threshold == 250000

    def test_custom_config(self):
        """Test custom configuration values."""
        config = ScheduleConfig(
            night_interval=3600,
            burst_interval=30,
            jackpot_threshold=200000,
        )

        assert config.night_interval == 3600
        assert config.burst_interval == 30
        assert config.jackpot_threshold == 200000

    def test_from_dict_empty(self):
        """Test creating config from empty dict."""
        config = ScheduleConfig.from_dict({})

        assert config.night_interval == 7200
        assert config.burst_enabled is True

    def test_from_dict_with_values(self):
        """Test creating config from dict with values."""
        data = {
            "schedule": {
                "night": 3600,
                "morning": 900,
                "daytime": 1800,
                "evening": 900,
                "cooldown_on_error": 900,
                "cooldown_on_block": 3600,
                "burst_mode": {
                    "enabled": True,
                    "interval": 30,
                    "duration": 300,
                },
            }
        }

        config = ScheduleConfig.from_dict(data)

        assert config.night_interval == 3600
        assert config.morning_interval == 900
        assert config.daytime_interval == 1800
        assert config.burst_interval == 30
        assert config.burst_duration == 300
        assert config.cooldown_on_error == 900
        assert config.cooldown_on_block == 3600


class TestSchedulerStatus:
    """Test cases for SchedulerStatus dataclass."""

    def test_default_status(self):
        """Test default status values."""
        status = SchedulerStatus(state=SchedulerState.IDLE)

        assert status.state == SchedulerState.IDLE
        assert status.started_at is None
        assert status.check_count == 0
        assert status.error_count == 0

    def test_to_dict(self):
        """Test converting to dictionary."""
        now = datetime.now()
        status = SchedulerStatus(
            state=SchedulerState.WAITING,
            started_at=now,
            last_check=now,
            check_count=10,
            current_period=TimePeriod.MORNING,
        )

        data = status.to_dict()

        assert data["state"] == "waiting"
        assert data["started_at"] is not None
        assert data["check_count"] == 10
        assert data["current_period"] == "morning"

    def test_is_in_cooldown_false(self):
        """Test cooldown check when not in cooldown."""
        status = SchedulerStatus(state=SchedulerState.WAITING)

        assert status.is_in_cooldown is False

    def test_is_in_cooldown_true(self):
        """Test cooldown check when in cooldown."""
        status = SchedulerStatus(
            state=SchedulerState.COOLDOWN,
            cooldown_until=datetime.now() + timedelta(minutes=10),
        )

        assert status.is_in_cooldown is True

    def test_cooldown_remaining(self):
        """Test cooldown remaining calculation."""
        status = SchedulerStatus(
            state=SchedulerState.COOLDOWN,
            cooldown_until=datetime.now() + timedelta(minutes=10),
        )

        remaining = status.cooldown_remaining

        assert remaining is not None
        assert remaining.total_seconds() > 0

    def test_cooldown_remaining_expired(self):
        """Test cooldown remaining when expired."""
        status = SchedulerStatus(
            state=SchedulerState.COOLDOWN,
            cooldown_until=datetime.now() - timedelta(minutes=10),
        )

        assert status.cooldown_remaining is None

    def test_time_until_next_check(self):
        """Test time until next check."""
        status = SchedulerStatus(
            state=SchedulerState.WAITING,
            next_check=datetime.now() + timedelta(minutes=5),
        )

        remaining = status.time_until_next_check

        assert remaining is not None
        assert remaining.total_seconds() > 0

    def test_burst_duration(self):
        """Test burst duration calculation."""
        status = SchedulerStatus(
            state=SchedulerState.BURST,
            burst_started_at=datetime.now() - timedelta(minutes=5),
        )

        duration = status.burst_duration

        assert duration is not None
        assert duration.total_seconds() >= 300

    def test_jackpot_duration(self):
        """Test jackpot duration calculation."""
        status = SchedulerStatus(
            state=SchedulerState.JACKPOT,
            jackpot_started_at=datetime.now() - timedelta(minutes=10),
        )

        duration = status.jackpot_duration

        assert duration is not None
        assert duration.total_seconds() >= 600


class TestSchedulerState:
    """Test cases for SchedulerState enum."""

    def test_all_states_exist(self):
        """Test all expected states exist."""
        states = [
            SchedulerState.IDLE,
            SchedulerState.CHECKING,
            SchedulerState.WAITING,
            SchedulerState.BURST,
            SchedulerState.JACKPOT,
            SchedulerState.COOLDOWN,
            SchedulerState.PAUSED,
            SchedulerState.STOPPED,
        ]

        assert len(states) == 8

    def test_state_values(self):
        """Test state values are correct."""
        assert SchedulerState.IDLE.value == "idle"
        assert SchedulerState.JACKPOT.value == "jackpot"
        assert SchedulerState.COOLDOWN.value == "cooldown"


class TestTimePeriod:
    """Test cases for TimePeriod enum."""

    def test_all_periods_exist(self):
        """Test all expected periods exist."""
        periods = [
            TimePeriod.NIGHT,
            TimePeriod.MORNING,
            TimePeriod.DAYTIME,
            TimePeriod.EVENING,
        ]

        assert len(periods) == 4

    def test_period_values(self):
        """Test period values are correct."""
        assert TimePeriod.NIGHT.value == "night"
        assert TimePeriod.MORNING.value == "morning"


class TestScheduler:
    """Test cases for Scheduler class."""

    @pytest.fixture
    def scheduler(self) -> Scheduler:
        """Create a scheduler instance."""
        return Scheduler()

    def test_init(self):
        """Test initialization."""
        scheduler = Scheduler()

        assert scheduler.state == SchedulerState.IDLE
        assert scheduler.config is not None

    def test_init_with_config(self):
        """Test initialization with custom config."""
        config = ScheduleConfig(burst_interval=30)
        scheduler = Scheduler(config)

        assert scheduler.config.burst_interval == 30

    def test_start(self, scheduler: Scheduler):
        """Test starting scheduler."""
        scheduler.start()

        assert scheduler.state == SchedulerState.WAITING
        assert scheduler.status.started_at is not None
        assert scheduler.status.next_check is not None

    def test_stop(self, scheduler: Scheduler):
        """Test stopping scheduler."""
        scheduler.start()
        scheduler.stop()

        assert scheduler.state == SchedulerState.STOPPED

    def test_pause(self, scheduler: Scheduler):
        """Test pausing scheduler."""
        scheduler.start()
        scheduler.pause()

        assert scheduler.state == SchedulerState.PAUSED

    def test_resume(self, scheduler: Scheduler):
        """Test resuming scheduler."""
        scheduler.start()
        scheduler.pause()
        scheduler.resume()

        assert scheduler.state == SchedulerState.WAITING

    def test_resume_not_paused(self, scheduler: Scheduler):
        """Test resuming when not paused."""
        scheduler.start()
        scheduler.resume()

        # Should remain in waiting state
        assert scheduler.state == SchedulerState.WAITING


class TestTimePeriodDetection:
    """Test cases for time period detection."""

    @pytest.fixture
    def scheduler(self) -> Scheduler:
        """Create a scheduler instance."""
        return Scheduler()

    def test_get_current_period_night(self, scheduler: Scheduler):
        """Test night period detection."""
        with patch("modules.scheduler.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2024, 1, 1, 3, 0, 0)

            period = scheduler.get_current_period()

            assert period == TimePeriod.NIGHT

    def test_get_current_period_morning(self, scheduler: Scheduler):
        """Test morning period detection."""
        with patch("modules.scheduler.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2024, 1, 1, 9, 0, 0)

            period = scheduler.get_current_period()

            assert period == TimePeriod.MORNING

    def test_get_current_period_daytime(self, scheduler: Scheduler):
        """Test daytime period detection."""
        with patch("modules.scheduler.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2024, 1, 1, 14, 0, 0)

            period = scheduler.get_current_period()

            assert period == TimePeriod.DAYTIME

    def test_get_current_period_evening(self, scheduler: Scheduler):
        """Test evening period detection."""
        with patch("modules.scheduler.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2024, 1, 1, 20, 0, 0)

            period = scheduler.get_current_period()

            assert period == TimePeriod.EVENING


class TestIntervalCalculation:
    """Test cases for interval calculation."""

    @pytest.fixture
    def scheduler(self) -> Scheduler:
        """Create a scheduler instance."""
        return Scheduler()

    def test_get_base_interval_night(self, scheduler: Scheduler):
        """Test base interval for night."""
        interval = scheduler.get_base_interval(TimePeriod.NIGHT)

        assert interval == scheduler.config.night_interval

    def test_get_base_interval_morning(self, scheduler: Scheduler):
        """Test base interval for morning."""
        interval = scheduler.get_base_interval(TimePeriod.MORNING)

        assert interval == scheduler.config.morning_interval

    def test_calculate_interval_no_jitter(self, scheduler: Scheduler):
        """Test interval calculation without jitter."""
        with patch.object(scheduler, "get_current_period", return_value=TimePeriod.MORNING):
            interval = scheduler.calculate_interval(add_jitter=False)

            assert interval == scheduler.config.morning_interval

    def test_calculate_interval_with_jitter(self, scheduler: Scheduler):
        """Test interval calculation with jitter."""
        with patch.object(scheduler, "get_current_period", return_value=TimePeriod.MORNING):
            intervals = [scheduler.calculate_interval(add_jitter=True) for _ in range(10)]

            # Intervals should vary due to jitter
            assert len(set(intervals)) > 1

    def test_calculate_interval_burst_mode(self, scheduler: Scheduler):
        """Test interval calculation in burst mode."""
        scheduler.start()
        scheduler._set_state(SchedulerState.BURST)

        interval = scheduler.calculate_interval(add_jitter=False)

        assert interval == scheduler.config.burst_interval

    def test_calculate_interval_minimum(self, scheduler: Scheduler):
        """Test minimum interval enforcement."""
        scheduler.config.morning_interval = 10  # Very short

        with patch.object(scheduler, "get_current_period", return_value=TimePeriod.MORNING):
            interval = scheduler.calculate_interval(add_jitter=False)

            assert interval >= 30  # Minimum is 30 seconds


class TestCheckDue:
    """Test cases for check due detection."""

    @pytest.fixture
    def scheduler(self) -> Scheduler:
        """Create a scheduler instance."""
        return Scheduler()

    def test_is_check_due_stopped(self, scheduler: Scheduler):
        """Test check due when stopped."""
        scheduler.stop()

        assert scheduler.is_check_due() is False

    def test_is_check_due_paused(self, scheduler: Scheduler):
        """Test check due when paused."""
        scheduler.start()
        scheduler.pause()

        assert scheduler.is_check_due() is False

    def test_is_check_due_jackpot(self, scheduler: Scheduler):
        """Test check due in jackpot mode."""
        scheduler.start()
        scheduler._set_state(SchedulerState.JACKPOT)

        assert scheduler.is_check_due() is False

    def test_is_check_due_cooldown_active(self, scheduler: Scheduler):
        """Test check due during active cooldown."""
        scheduler.start()
        scheduler._status.cooldown_until = datetime.now() + timedelta(minutes=10)
        scheduler._set_state(SchedulerState.COOLDOWN)

        assert scheduler.is_check_due() is False

    def test_is_check_due_past(self, scheduler: Scheduler):
        """Test check due when time has passed."""
        scheduler.start()
        scheduler._status.next_check = datetime.now() - timedelta(minutes=1)

        assert scheduler.is_check_due() is True

    def test_is_check_due_not_yet(self, scheduler: Scheduler):
        """Test check due when not yet time."""
        scheduler.start()
        scheduler._status.next_check = datetime.now() + timedelta(minutes=10)

        assert scheduler.is_check_due() is False


class TestCheckCompletion:
    """Test cases for check completion handling."""

    @pytest.fixture
    def scheduler(self) -> Scheduler:
        """Create a scheduler instance."""
        return Scheduler()

    def test_mark_check_started(self, scheduler: Scheduler):
        """Test marking check as started."""
        scheduler.start()
        scheduler.mark_check_started()

        assert scheduler.state == SchedulerState.CHECKING

    def test_mark_check_completed(self, scheduler: Scheduler):
        """Test marking check as completed."""
        scheduler.start()
        scheduler.mark_check_started()
        scheduler.mark_check_completed()

        assert scheduler.state == SchedulerState.WAITING
        assert scheduler.status.check_count == 1
        assert scheduler.status.consecutive_errors == 0

    def test_mark_check_completed_with_value(self, scheduler: Scheduler):
        """Test check completion with offer value."""
        scheduler.start()
        scheduler.mark_check_started()
        scheduler.mark_check_completed(offer_value=150000)

        assert scheduler.state == SchedulerState.WAITING
        assert scheduler.status.check_count == 1

    def test_mark_check_failed(self, scheduler: Scheduler):
        """Test marking check as failed."""
        scheduler.start()
        scheduler.mark_check_started()
        scheduler.mark_check_failed()

        assert scheduler.status.error_count == 1
        assert scheduler.status.consecutive_errors == 1

    def test_mark_check_failed_blocked(self, scheduler: Scheduler):
        """Test check failure due to block."""
        scheduler.start()
        scheduler.mark_check_started()
        scheduler.mark_check_failed(is_blocked=True)

        assert scheduler.state == SchedulerState.COOLDOWN
        assert scheduler.status.cooldown_reason == CooldownReason.BLOCK


class TestBurstMode:
    """Test cases for burst mode functionality."""

    @pytest.fixture
    def scheduler(self) -> Scheduler:
        """Create a scheduler instance."""
        return Scheduler()

    def test_enter_burst_mode(self, scheduler: Scheduler):
        """Test entering burst mode."""
        scheduler.start()
        scheduler.mark_check_completed(offer_value=200000)

        assert scheduler.state == SchedulerState.BURST
        assert scheduler.status.burst_started_at is not None

    def test_burst_mode_threshold(self, scheduler: Scheduler):
        """Test burst mode threshold."""
        scheduler.start()
        scheduler.mark_check_completed(offer_value=199999)

        # Should not enter burst (below threshold)
        assert scheduler.state == SchedulerState.WAITING

    def test_exit_burst_mode_timeout(self, scheduler: Scheduler):
        """Test exiting burst mode on timeout."""
        scheduler.start()
        scheduler._enter_burst()
        scheduler._status.burst_started_at = datetime.now() - timedelta(minutes=15)

        scheduler.mark_check_completed()

        assert scheduler.state == SchedulerState.WAITING

    def test_burst_callback(self, scheduler: Scheduler):
        """Test burst mode callback."""
        entered = []
        exited = []

        scheduler.on("on_burst_enter", lambda: entered.append(True))
        scheduler.on("on_burst_exit", lambda: exited.append(True))

        scheduler.start()
        scheduler._enter_burst()
        scheduler._exit_burst()

        assert len(entered) == 1
        assert len(exited) == 1


class TestJackpotMode:
    """Test cases for jackpot mode functionality."""

    @pytest.fixture
    def scheduler(self) -> Scheduler:
        """Create a scheduler instance."""
        return Scheduler()

    def test_enter_jackpot_mode(self, scheduler: Scheduler):
        """Test entering jackpot mode."""
        scheduler.start()
        scheduler.mark_check_completed(offer_value=250000)

        assert scheduler.state == SchedulerState.JACKPOT
        assert scheduler.status.jackpot_value == 250000
        assert scheduler.status.jackpot_started_at is not None

    def test_jackpot_threshold(self, scheduler: Scheduler):
        """Test jackpot mode threshold."""
        scheduler.start()
        scheduler.mark_check_completed(offer_value=249999)

        # Should be in burst, not jackpot
        assert scheduler.state != SchedulerState.JACKPOT

    def test_exit_jackpot_mode(self, scheduler: Scheduler):
        """Test exiting jackpot mode."""
        scheduler.start()
        scheduler._enter_jackpot(250000)
        scheduler.exit_jackpot()

        assert scheduler.state == SchedulerState.WAITING
        assert scheduler.status.jackpot_value is None

    def test_is_jackpot_timeout(self, scheduler: Scheduler):
        """Test jackpot timeout check."""
        scheduler.start()
        scheduler._enter_jackpot(250000)
        scheduler._status.jackpot_started_at = datetime.now() - timedelta(hours=2)

        assert scheduler.is_jackpot_timeout() is True

    def test_jackpot_callback(self, scheduler: Scheduler):
        """Test jackpot mode callback."""
        received_values = []

        scheduler.on("on_jackpot_enter", lambda v: received_values.append(v))

        scheduler.start()
        scheduler.mark_check_completed(offer_value=250000)

        assert received_values == [250000]


class TestCooldownMode:
    """Test cases for cooldown functionality."""

    @pytest.fixture
    def scheduler(self) -> Scheduler:
        """Create a scheduler instance."""
        return Scheduler()

    def test_enter_cooldown_on_errors(self, scheduler: Scheduler):
        """Test entering cooldown after consecutive errors."""
        scheduler.start()

        for _ in range(scheduler.config.max_consecutive_errors):
            scheduler.mark_check_failed()

        assert scheduler.state == SchedulerState.COOLDOWN
        assert scheduler.status.cooldown_reason == CooldownReason.ERROR

    def test_enter_cooldown_on_block(self, scheduler: Scheduler):
        """Test entering cooldown on block."""
        scheduler.start()
        scheduler.mark_check_failed(is_blocked=True)

        assert scheduler.state == SchedulerState.COOLDOWN
        assert scheduler.status.cooldown_reason == CooldownReason.BLOCK

    def test_cooldown_duration_error(self, scheduler: Scheduler):
        """Test cooldown duration for error."""
        scheduler.start()
        scheduler._enter_cooldown(CooldownReason.ERROR)

        remaining = scheduler.status.cooldown_remaining
        assert remaining is not None
        assert remaining.total_seconds() <= scheduler.config.cooldown_on_error

    def test_cooldown_duration_block(self, scheduler: Scheduler):
        """Test cooldown duration for block."""
        scheduler.start()
        scheduler._enter_cooldown(CooldownReason.BLOCK)

        remaining = scheduler.status.cooldown_remaining
        assert remaining is not None
        assert remaining.total_seconds() <= scheduler.config.cooldown_on_block

    def test_force_cooldown(self, scheduler: Scheduler):
        """Test forcing cooldown."""
        scheduler.start()
        scheduler.force_cooldown(CooldownReason.MANUAL, duration=600)

        assert scheduler.state == SchedulerState.COOLDOWN
        assert scheduler.status.cooldown_reason == CooldownReason.MANUAL

    def test_cooldown_callback(self, scheduler: Scheduler):
        """Test cooldown callback."""
        cooldown_events = []

        scheduler.on(
            "on_cooldown_enter",
            lambda r, d: cooldown_events.append(("enter", r, d))
        )
        scheduler.on("on_cooldown_exit", lambda: cooldown_events.append(("exit",)))

        scheduler.start()
        scheduler._enter_cooldown(CooldownReason.ERROR)
        scheduler._exit_cooldown()

        assert len(cooldown_events) == 2
        assert cooldown_events[0][0] == "enter"
        assert cooldown_events[1][0] == "exit"


class TestEventCallbacks:
    """Test cases for event callback functionality."""

    @pytest.fixture
    def scheduler(self) -> Scheduler:
        """Create a scheduler instance."""
        return Scheduler()

    def test_on_state_change_callback(self, scheduler: Scheduler):
        """Test state change callback."""
        state_changes = []

        scheduler.on("on_state_change", lambda o, n: state_changes.append((o, n)))
        scheduler.start()

        assert len(state_changes) >= 1

    def test_callback_error_handling(self, scheduler: Scheduler):
        """Test callback error handling."""
        def bad_callback():
            raise Exception("Test error")

        scheduler.on("on_burst_enter", bad_callback)
        scheduler.start()

        # Should not raise, just log the error
        scheduler._enter_burst()


class TestWaitTime:
    """Test cases for wait time calculation."""

    @pytest.fixture
    def scheduler(self) -> Scheduler:
        """Create a scheduler instance."""
        return Scheduler()

    def test_get_wait_time_waiting(self, scheduler: Scheduler):
        """Test wait time when waiting."""
        scheduler.start()
        scheduler._status.next_check = datetime.now() + timedelta(minutes=5)

        wait_time = scheduler.get_wait_time()

        assert wait_time > 0
        assert wait_time <= 300

    def test_get_wait_time_cooldown(self, scheduler: Scheduler):
        """Test wait time during cooldown."""
        scheduler.start()
        scheduler._status.cooldown_until = datetime.now() + timedelta(minutes=10)
        scheduler._set_state(SchedulerState.COOLDOWN)

        wait_time = scheduler.get_wait_time()

        assert wait_time > 0
        assert wait_time <= 600

    def test_get_wait_time_past_due(self, scheduler: Scheduler):
        """Test wait time when past due."""
        scheduler.start()
        scheduler._status.next_check = datetime.now() - timedelta(minutes=1)

        wait_time = scheduler.get_wait_time()

        assert wait_time == 0


class TestStatistics:
    """Test cases for statistics gathering."""

    @pytest.fixture
    def scheduler(self) -> Scheduler:
        """Create a scheduler instance."""
        return Scheduler()

    def test_get_statistics(self, scheduler: Scheduler):
        """Test getting statistics."""
        scheduler.start()
        scheduler.mark_check_completed()
        scheduler.mark_check_completed()

        stats = scheduler.get_statistics()

        assert stats["state"] == "waiting"
        assert stats["check_count"] == 2
        assert stats["uptime_seconds"] is not None

    def test_get_statistics_burst(self, scheduler: Scheduler):
        """Test statistics in burst mode."""
        scheduler.start()
        scheduler._enter_burst()

        stats = scheduler.get_statistics()

        assert stats["in_burst"] is True

    def test_get_statistics_jackpot(self, scheduler: Scheduler):
        """Test statistics in jackpot mode."""
        scheduler.start()
        scheduler._enter_jackpot(250000)

        stats = scheduler.get_statistics()

        assert stats["in_jackpot"] is True


class TestRunLoop:
    """Test cases for run loop functionality."""

    @pytest.fixture
    def scheduler(self) -> Scheduler:
        """Create a scheduler with short intervals."""
        config = ScheduleConfig(
            morning_interval=1,
            interval_jitter=0,
        )
        return Scheduler(config)

    def test_run_loop_basic(self, scheduler: Scheduler):
        """Test basic run loop."""
        check_count = [0]

        def check_callback():
            check_count[0] += 1
            return None

        def stop_callback():
            return check_count[0] >= 2

        # Mock is_check_due to always return True for testing
        with patch.object(scheduler, 'is_check_due', return_value=True):
            with patch.object(scheduler, 'get_wait_time', return_value=0):
                scheduler.run_loop(
                    check_callback=check_callback,
                    stop_callback=stop_callback,
                    sleep_callback=lambda t: None,
                )

        assert check_count[0] >= 2
        assert scheduler.state == SchedulerState.STOPPED

    def test_run_loop_with_offer(self, scheduler: Scheduler):
        """Test run loop with offer detection."""
        check_count = [0]

        def check_callback():
            check_count[0] += 1
            if check_count[0] == 2:
                return 250000  # Jackpot
            return None

        def stop_callback():
            return scheduler.state == SchedulerState.JACKPOT

        with patch.object(scheduler, 'is_check_due', return_value=True):
            with patch.object(scheduler, 'get_wait_time', return_value=0):
                scheduler.run_loop(
                    check_callback=check_callback,
                    stop_callback=stop_callback,
                    sleep_callback=lambda t: None,
                )

        assert scheduler.status.jackpot_value == 250000

    def test_run_loop_error_handling(self, scheduler: Scheduler):
        """Test run loop error handling."""
        check_count = [0]

        def check_callback():
            check_count[0] += 1
            if check_count[0] <= 2:
                raise Exception("Test error")
            return None

        def stop_callback():
            return check_count[0] >= 3

        with patch.object(scheduler, 'is_check_due', return_value=True):
            with patch.object(scheduler, 'get_wait_time', return_value=0):
                scheduler.run_loop(
                    check_callback=check_callback,
                    stop_callback=stop_callback,
                    sleep_callback=lambda t: None,
                )

        assert scheduler.status.error_count >= 2


class TestCreateScheduler:
    """Test cases for factory function."""

    def test_create_with_empty_config(self):
        """Test creating with empty config."""
        scheduler = create_scheduler({})

        assert isinstance(scheduler, Scheduler)
        assert scheduler.config.night_interval == 7200

    def test_create_with_config(self):
        """Test creating with config."""
        config = {
            "schedule": {
                "night": 3600,
                "burst_mode": {
                    "interval": 30,
                },
            }
        }

        scheduler = create_scheduler(config)

        assert scheduler.config.night_interval == 3600
        assert scheduler.config.burst_interval == 30

    def test_create_with_none(self):
        """Test creating with None config."""
        scheduler = create_scheduler(None)

        assert isinstance(scheduler, Scheduler)
