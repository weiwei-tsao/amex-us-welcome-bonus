"""Tests for logging module."""

import logging
from pathlib import Path

import pytest

from modules.logger import (
    ColoredFormatter,
    LoggerMixin,
    configure_from_dict,
    get_logger,
    get_module_logger,
    parse_file_size,
    setup_logger,
)


class TestParseFileSize:
    """Test cases for parse_file_size function."""

    def test_parse_bytes(self):
        """Test parsing bytes."""
        assert parse_file_size("100B") == 100
        assert parse_file_size("1b") == 1

    def test_parse_kilobytes(self):
        """Test parsing kilobytes."""
        assert parse_file_size("1KB") == 1024
        assert parse_file_size("10kb") == 10 * 1024

    def test_parse_megabytes(self):
        """Test parsing megabytes."""
        assert parse_file_size("1MB") == 1024 * 1024
        assert parse_file_size("10MB") == 10 * 1024 * 1024
        assert parse_file_size("10mb") == 10 * 1024 * 1024

    def test_parse_gigabytes(self):
        """Test parsing gigabytes."""
        assert parse_file_size("1GB") == 1024 * 1024 * 1024

    def test_parse_with_decimal(self):
        """Test parsing with decimal values."""
        assert parse_file_size("1.5MB") == int(1.5 * 1024 * 1024)

    def test_parse_with_whitespace(self):
        """Test parsing with surrounding whitespace."""
        assert parse_file_size("  10MB  ") == 10 * 1024 * 1024

    def test_parse_invalid_returns_default(self):
        """Test that invalid input returns default 10MB."""
        assert parse_file_size("invalid") == 10 * 1024 * 1024
        assert parse_file_size("") == 10 * 1024 * 1024


class TestColoredFormatter:
    """Test cases for ColoredFormatter class."""

    def test_format_without_colors(self):
        """Test formatting without colors."""
        formatter = ColoredFormatter(
            "%(levelname)s - %(message)s",
            use_colors=False,
        )

        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        result = formatter.format(record)
        assert "INFO" in result
        assert "Test message" in result
        # Should not contain color codes
        assert "\033[" not in result

    def test_levelname_preserved(self):
        """Test that original levelname is preserved after formatting."""
        formatter = ColoredFormatter(
            "%(levelname)s - %(message)s",
            use_colors=False,
        )

        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg="Test",
            args=(),
            exc_info=None,
        )

        original_levelname = record.levelname
        formatter.format(record)
        assert record.levelname == original_levelname


class TestSetupLogger:
    """Test cases for setup_logger function."""

    def test_setup_logger_basic(self, temp_dir: Path):
        """Test basic logger setup."""
        # Clear any existing handlers
        logger = logging.getLogger("test_basic")
        logger.handlers.clear()

        logger = setup_logger(
            name="test_basic",
            level="DEBUG",
            log_dir=temp_dir,
            console_output=True,
            file_output=True,
        )

        assert logger.name == "test_basic"
        assert logger.level == logging.DEBUG
        assert len(logger.handlers) == 2  # Console + File

    def test_setup_logger_console_only(self):
        """Test logger with console output only."""
        logger = logging.getLogger("test_console")
        logger.handlers.clear()

        logger = setup_logger(
            name="test_console",
            level="INFO",
            console_output=True,
            file_output=False,
        )

        assert len(logger.handlers) == 1
        assert isinstance(logger.handlers[0], logging.StreamHandler)

    def test_setup_logger_file_only(self, temp_dir: Path):
        """Test logger with file output only."""
        logger = logging.getLogger("test_file")
        logger.handlers.clear()

        logger = setup_logger(
            name="test_file",
            level="INFO",
            log_dir=temp_dir,
            console_output=False,
            file_output=True,
        )

        assert len(logger.handlers) == 1

    def test_setup_logger_creates_log_dir(self, temp_dir: Path):
        """Test that setup_logger creates log directory."""
        log_dir = temp_dir / "new_logs"
        assert not log_dir.exists()

        logger = logging.getLogger("test_create_dir")
        logger.handlers.clear()

        setup_logger(
            name="test_create_dir",
            log_dir=log_dir,
            file_output=True,
        )

        assert log_dir.exists()

    def test_setup_logger_string_level(self, temp_dir: Path):
        """Test setting level with string."""
        logger = logging.getLogger("test_string_level")
        logger.handlers.clear()

        logger = setup_logger(
            name="test_string_level",
            level="WARNING",
            log_dir=temp_dir,
        )

        assert logger.level == logging.WARNING

    def test_setup_logger_int_level(self, temp_dir: Path):
        """Test setting level with integer."""
        logger = logging.getLogger("test_int_level")
        logger.handlers.clear()

        logger = setup_logger(
            name="test_int_level",
            level=logging.ERROR,
            log_dir=temp_dir,
        )

        assert logger.level == logging.ERROR

    def test_setup_logger_idempotent(self, temp_dir: Path):
        """Test that calling setup_logger twice returns same logger."""
        logger = logging.getLogger("test_idempotent")
        logger.handlers.clear()

        logger1 = setup_logger(
            name="test_idempotent",
            log_dir=temp_dir,
        )
        handler_count = len(logger1.handlers)

        logger2 = setup_logger(
            name="test_idempotent",
            log_dir=temp_dir,
        )

        assert logger1 is logger2
        assert len(logger2.handlers) == handler_count  # No duplicate handlers

    def test_logger_writes_to_file(self, temp_dir: Path):
        """Test that logger actually writes to file."""
        logger = logging.getLogger("test_write")
        logger.handlers.clear()

        logger = setup_logger(
            name="test_write",
            log_dir=temp_dir,
            console_output=False,
            file_output=True,
        )

        logger.info("Test log message")

        # Flush handlers
        for handler in logger.handlers:
            handler.flush()

        log_file = temp_dir / "monitor.log"
        assert log_file.exists()

        content = log_file.read_text()
        assert "Test log message" in content


class TestGetLogger:
    """Test cases for get_logger function."""

    def test_get_default_logger(self):
        """Test getting default logger."""
        logger = get_logger()
        assert logger.name == "amex_monitor"

    def test_get_named_logger(self):
        """Test getting named logger."""
        logger = get_logger("custom_name")
        assert logger.name == "custom_name"


class TestGetModuleLogger:
    """Test cases for get_module_logger function."""

    def test_get_module_logger(self):
        """Test getting module logger."""
        logger = get_module_logger("scheduler")
        assert logger.name == "amex_monitor.scheduler"

    def test_module_logger_hierarchy(self):
        """Test module logger is child of main logger."""
        parent = get_logger()
        child = get_module_logger("browser")

        assert child.parent.name == parent.name


class TestLoggerMixin:
    """Test cases for LoggerMixin class."""

    def test_mixin_provides_logger(self):
        """Test that mixin provides logger property."""

        class TestClass(LoggerMixin):
            pass

        obj = TestClass()
        logger = obj.logger

        assert isinstance(logger, logging.Logger)
        assert "testclass" in logger.name.lower()

    def test_mixin_caches_logger(self):
        """Test that logger is cached."""

        class TestClass(LoggerMixin):
            pass

        obj = TestClass()
        logger1 = obj.logger
        logger2 = obj.logger

        assert logger1 is logger2


class TestConfigureFromDict:
    """Test cases for configure_from_dict function."""

    def test_configure_with_defaults(self):
        """Test configuration with empty dict uses defaults."""
        # Clear existing handlers
        logger = logging.getLogger("amex_monitor")
        logger.handlers.clear()

        logger = configure_from_dict({})

        assert logger.level == logging.INFO

    def test_configure_with_custom_level(self):
        """Test configuration with custom level."""
        logger = logging.getLogger("amex_monitor")
        logger.handlers.clear()

        logger = configure_from_dict({"level": "DEBUG"})

        assert logger.level == logging.DEBUG

    def test_configure_with_full_config(self, temp_dir: Path, monkeypatch):
        """Test configuration with full config dict."""
        # Change to temp directory so logs are created there
        monkeypatch.chdir(temp_dir)

        logger = logging.getLogger("amex_monitor")
        logger.handlers.clear()

        config = {
            "level": "WARNING",
            "max_file_size": "5MB",
            "backup_count": 3,
        }

        logger = configure_from_dict(config)

        assert logger.level == logging.WARNING
