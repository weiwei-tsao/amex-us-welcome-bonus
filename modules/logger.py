"""Logging configuration for AmEx Welcome Bonus Monitor."""

import logging
import os
import sys
import uuid
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional, Union

# Global session ID for tracking
_session_id: Optional[str] = None

# ANSI color codes for terminal output
COLORS = {
    "DEBUG": "\033[36m",     # Cyan
    "INFO": "\033[32m",      # Green
    "WARNING": "\033[33m",   # Yellow
    "ERROR": "\033[31m",     # Red
    "CRITICAL": "\033[35m",  # Magenta
    "RESET": "\033[0m",      # Reset
}


class ColoredFormatter(logging.Formatter):
    """Custom formatter with colored output for terminal."""

    def __init__(
        self,
        fmt: Optional[str] = None,
        datefmt: Optional[str] = None,
        use_colors: bool = True,
    ):
        super().__init__(fmt, datefmt)
        self.use_colors = use_colors and sys.stdout.isatty()

    def format(self, record: logging.LogRecord) -> str:
        """Format the log record with optional colors."""
        # Save original levelname
        original_levelname = record.levelname

        if self.use_colors:
            color = COLORS.get(record.levelname, COLORS["RESET"])
            record.levelname = f"{color}{record.levelname}{COLORS['RESET']}"

        result = super().format(record)

        # Restore original levelname
        record.levelname = original_levelname

        return result


def parse_file_size(size_str: str) -> int:
    """
    Parse file size string to bytes.

    Args:
        size_str: Size string like "10MB", "1GB", "500KB"

    Returns:
        Size in bytes
    """
    size_str = size_str.upper().strip()

    units = {
        "B": 1,
        "KB": 1024,
        "MB": 1024 * 1024,
        "GB": 1024 * 1024 * 1024,
    }

    for unit, multiplier in units.items():
        if size_str.endswith(unit):
            try:
                value = float(size_str[: -len(unit)])
                return int(value * multiplier)
            except ValueError:
                pass

    # Default to 10MB if parsing fails
    return 10 * 1024 * 1024


def setup_logger(
    name: str = "amex_monitor",
    level: Union[str, int] = "INFO",
    log_dir: Optional[Union[str, Path]] = None,
    max_file_size: str = "10MB",
    backup_count: int = 5,
    console_output: bool = True,
    file_output: bool = True,
) -> logging.Logger:
    """
    Set up and configure the logger.

    Args:
        name: Logger name
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_dir: Directory for log files (default: ./logs)
        max_file_size: Maximum size per log file (e.g., "10MB")
        backup_count: Number of backup files to keep
        console_output: Enable console output
        file_output: Enable file output

    Returns:
        Configured logger instance
    """
    # Get or create logger
    logger = logging.getLogger(name)

    # If already configured, return existing logger
    if logger.handlers:
        return logger

    # Set level
    if isinstance(level, str):
        level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(level)

    # Log format
    log_format = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"

    # Console handler
    if console_output:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_formatter = ColoredFormatter(log_format, date_format, use_colors=True)
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)

    # File handler
    if file_output:
        # Determine log directory
        if log_dir is None:
            log_dir = Path.cwd() / "logs"
        else:
            log_dir = Path(log_dir)

        # Create log directory if it doesn't exist
        log_dir.mkdir(parents=True, exist_ok=True)

        log_file = log_dir / "monitor.log"
        max_bytes = parse_file_size(max_file_size)

        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_formatter = logging.Formatter(log_format, date_format)
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)

    # Prevent propagation to root logger
    logger.propagate = False

    return logger


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """
    Get a logger instance.

    Args:
        name: Logger name. If None, returns the main monitor logger.

    Returns:
        Logger instance
    """
    if name is None:
        name = "amex_monitor"
    return logging.getLogger(name)


def get_module_logger(module_name: str) -> logging.Logger:
    """
    Get a child logger for a specific module.

    Args:
        module_name: Name of the module (e.g., "scheduler", "browser")

    Returns:
        Child logger instance
    """
    return logging.getLogger(f"amex_monitor.{module_name}")


class LoggerMixin:
    """Mixin class to add logging capability to any class."""

    @property
    def logger(self) -> logging.Logger:
        """Get logger for this class."""
        if not hasattr(self, "_logger"):
            self._logger = get_module_logger(self.__class__.__name__.lower())
        return self._logger


def configure_from_dict(config: dict) -> logging.Logger:
    """
    Configure logger from configuration dictionary.

    Args:
        config: Dictionary with logging configuration:
            - level: Log level (DEBUG, INFO, etc.)
            - max_file_size: Max file size (e.g., "10MB")
            - backup_count: Number of backup files

    Returns:
        Configured logger
    """
    return setup_logger(
        level=config.get("level", "INFO"),
        max_file_size=config.get("max_file_size", "10MB"),
        backup_count=config.get("backup_count", 5),
    )


def get_session_id() -> str:
    """Get the current session ID, generating one if needed."""
    global _session_id
    if _session_id is None:
        _session_id = uuid.uuid4().hex[:8].upper()
    return _session_id


def log_session_start(logger: Optional[logging.Logger] = None) -> str:
    """
    Log a visible session start separator.

    This helps identify the beginning of each program run in the log file.

    Args:
        logger: Logger to use. If None, uses the main monitor logger.

    Returns:
        The session ID for this run.
    """
    if logger is None:
        logger = get_logger()

    session_id = get_session_id()
    now = datetime.now()

    # Create a visually distinct session header
    separator = "═" * 70
    header_lines = [
        "",
        separator,
        f"  SESSION START: {session_id}",
        f"  Time: {now.strftime('%Y-%m-%d %H:%M:%S')}",
        separator,
    ]

    for line in header_lines:
        logger.info(line)

    return session_id


def log_session_end(logger: Optional[logging.Logger] = None) -> None:
    """
    Log a visible session end separator.

    Args:
        logger: Logger to use. If None, uses the main monitor logger.
    """
    global _session_id

    if logger is None:
        logger = get_logger()

    session_id = _session_id or "UNKNOWN"
    now = datetime.now()

    separator = "─" * 70
    footer_lines = [
        separator,
        f"  SESSION END: {session_id}",
        f"  Time: {now.strftime('%Y-%m-%d %H:%M:%S')}",
        separator,
        "",
    ]

    for line in footer_lines:
        logger.info(line)

    # Reset session ID for next run
    _session_id = None
