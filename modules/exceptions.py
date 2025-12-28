"""Custom exceptions for AmEx Welcome Bonus Monitor."""


class MonitorException(Exception):
    """Base exception for all monitor-related errors."""

    pass


# Configuration Errors
class ConfigError(MonitorException):
    """Configuration related errors."""

    pass


class ConfigNotFoundError(ConfigError):
    """Configuration file not found."""

    pass


class ConfigValidationError(ConfigError):
    """Configuration validation failed."""

    pass


# Browser Errors
class BrowserError(MonitorException):
    """Browser related errors."""

    pass


class BrowserStartError(BrowserError):
    """Failed to start browser."""

    pass


class BrowserTimeoutError(BrowserError):
    """Browser operation timed out."""

    pass


class ProfileLockError(BrowserError):
    """Chrome profile is locked."""

    pass


# Network Errors
class NetworkError(MonitorException):
    """Network related errors."""

    pass


class NetworkSwitchError(NetworkError):
    """Failed to switch network interface."""

    pass


class IPVerificationError(NetworkError):
    """Failed to verify IP address change."""

    pass


# Parsing Errors
class ParseError(MonitorException):
    """Parsing related errors."""

    pass


class NoOfferFoundError(ParseError):
    """No offer found on page."""

    pass


class PageStructureChangedError(ParseError):
    """Page structure has changed, parsing failed."""

    pass


# Session Errors
class SessionError(MonitorException):
    """Session related errors."""

    pass


class SessionExpiredError(SessionError):
    """Session has expired."""

    pass


class SessionKeepaliveError(SessionError):
    """Failed to keep session alive."""

    pass


# Notification Errors
class NotificationError(MonitorException):
    """Notification related errors."""

    pass


class TelegramError(NotificationError):
    """Telegram API error."""

    pass


class TelegramRateLimitError(TelegramError):
    """Telegram rate limit exceeded."""

    pass


# Detection Errors
class DetectionError(MonitorException):
    """Anti-bot detection related errors."""

    pass


class BlockedError(DetectionError):
    """IP or session has been blocked (403)."""

    pass


class CaptchaError(DetectionError):
    """Captcha/human verification required."""

    pass
