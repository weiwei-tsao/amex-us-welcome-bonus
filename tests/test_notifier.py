"""Tests for notification module."""

import asyncio
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from telegram.error import NetworkError, RetryAfter, TelegramError

from modules.exceptions import TelegramError as CustomTelegramError
from modules.exceptions import TelegramRateLimitError
from modules.notifier import (
    NotificationMessage,
    NotificationType,
    TelegramNotifier,
    create_notifier,
)


class TestNotificationMessage:
    """Test cases for NotificationMessage dataclass."""

    def test_create_message(self):
        """Test creating a notification message."""
        message = NotificationMessage(
            type=NotificationType.NORMAL,
            title="Test Title",
            body="Test Body",
        )

        assert message.type == NotificationType.NORMAL
        assert message.title == "Test Title"
        assert message.body == "Test Body"
        assert message.timestamp is not None

    def test_message_with_all_fields(self, temp_dir: Path):
        """Test message with all optional fields."""
        screenshot = temp_dir / "test.png"
        screenshot.touch()

        message = NotificationMessage(
            type=NotificationType.JACKPOT,
            title="Jackpot",
            body="Found offer",
            screenshot_path=screenshot,
            url="https://example.com",
            offer_value=250000,
            timestamp=datetime(2024, 12, 27, 14, 30, 0),
        )

        assert message.screenshot_path == screenshot
        assert message.url == "https://example.com"
        assert message.offer_value == 250000
        assert message.timestamp.year == 2024


class TestNotificationType:
    """Test cases for NotificationType enum."""

    def test_all_types_defined(self):
        """Test that all notification types are defined."""
        assert NotificationType.STARTUP.value == "startup"
        assert NotificationType.NORMAL.value == "normal"
        assert NotificationType.HIGH_OFFER.value == "high_offer"
        assert NotificationType.JACKPOT.value == "jackpot"
        assert NotificationType.WARNING.value == "warning"
        assert NotificationType.ERROR.value == "error"


class TestTelegramNotifier:
    """Test cases for TelegramNotifier class."""

    @pytest.fixture
    def notifier(self):
        """Create a notifier instance."""
        return TelegramNotifier(
            bot_token="test_token",
            chat_id="test_chat_id",
            max_retries=3,
            retry_delay=0.1,
        )

    def test_init(self, notifier):
        """Test notifier initialization."""
        assert notifier.bot_token == "test_token"
        assert notifier.chat_id == "test_chat_id"
        assert notifier.max_retries == 3
        assert notifier.retry_delay == 0.1

    def test_bot_property(self, notifier):
        """Test bot property creates bot instance."""
        with patch("modules.notifier.Bot") as mock_bot:
            bot = notifier.bot
            mock_bot.assert_called_once_with(token="test_token")

    def test_format_message_startup(self, notifier):
        """Test formatting startup message."""
        message = NotificationMessage(
            type=NotificationType.STARTUP,
            title="",
            body="",
            timestamp=datetime(2024, 12, 27, 14, 30, 0),
        )

        formatted = notifier._format_message(message)

        assert "AmEx Monitor 已启动" in formatted
        assert "2024-12-27 14:30:00" in formatted

    def test_format_message_jackpot(self, notifier):
        """Test formatting jackpot message."""
        message = NotificationMessage(
            type=NotificationType.JACKPOT,
            title="",
            body="",
            offer_value=250000,
            url="https://amex.com/apply",
            timestamp=datetime(2024, 12, 27, 14, 30, 0),
        )

        formatted = notifier._format_message(message)

        assert "JACKPOT" in formatted
        assert "250,000" in formatted
        assert "https://amex.com/apply" in formatted
        assert "15 分钟内操作" in formatted

    def test_format_message_high_offer(self, notifier):
        """Test formatting high offer message."""
        message = NotificationMessage(
            type=NotificationType.HIGH_OFFER,
            title="",
            body="",
            offer_value=200000,
            url="https://amex.com/apply",
            timestamp=datetime(2024, 12, 27, 14, 30, 0),
        )

        formatted = notifier._format_message(message)

        assert "发现高额 Offer" in formatted
        assert "200,000" in formatted

    def test_format_message_warning(self, notifier):
        """Test formatting warning message."""
        message = NotificationMessage(
            type=NotificationType.WARNING,
            title="Warning",
            body="Test warning message",
            timestamp=datetime(2024, 12, 27, 14, 30, 0),
        )

        formatted = notifier._format_message(message)

        assert "警告" in formatted
        assert "Test warning message" in formatted

    def test_format_message_error(self, notifier):
        """Test formatting error message."""
        message = NotificationMessage(
            type=NotificationType.ERROR,
            title="Error",
            body="Test error message",
            timestamp=datetime(2024, 12, 27, 14, 30, 0),
        )

        formatted = notifier._format_message(message)

        assert "错误" in formatted
        assert "Test error message" in formatted


class TestTelegramNotifierAsync:
    """Async test cases for TelegramNotifier."""

    @pytest.fixture
    def notifier(self):
        """Create a notifier instance with mocked bot."""
        notifier = TelegramNotifier(
            bot_token="test_token",
            chat_id="test_chat_id",
            max_retries=3,
            retry_delay=0.01,  # Short delay for tests
        )
        return notifier

    @pytest.mark.asyncio
    async def test_send_text_async_success(self, notifier):
        """Test successful text message sending."""
        mock_bot = MagicMock()
        mock_bot.send_message = AsyncMock()
        notifier._bot = mock_bot

        result = await notifier._send_text_async("Test message")

        assert result is True
        mock_bot.send_message.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_text_async_retry_on_network_error(self, notifier):
        """Test retry on network error."""
        mock_bot = MagicMock()
        # Fail twice, then succeed
        mock_bot.send_message = AsyncMock(
            side_effect=[NetworkError("Connection failed"), NetworkError("Connection failed"), None]
        )
        notifier._bot = mock_bot

        result = await notifier._send_text_async("Test message")

        assert result is True
        assert mock_bot.send_message.call_count == 3

    @pytest.mark.asyncio
    async def test_send_text_async_rate_limit(self, notifier):
        """Test handling rate limit."""
        mock_bot = MagicMock()
        mock_bot.send_message = AsyncMock(
            side_effect=[RetryAfter(0.1), None]  # Short wait for test
        )
        notifier._bot = mock_bot

        result = await notifier._send_text_async("Test message")

        assert result is True
        assert mock_bot.send_message.call_count == 2

    @pytest.mark.asyncio
    async def test_send_text_async_max_retries_exceeded(self, notifier):
        """Test max retries exceeded."""
        mock_bot = MagicMock()
        mock_bot.send_message = AsyncMock(
            side_effect=NetworkError("Connection failed")
        )
        notifier._bot = mock_bot

        with pytest.raises(CustomTelegramError):
            await notifier._send_text_async("Test message")

        assert mock_bot.send_message.call_count == 3

    @pytest.mark.asyncio
    async def test_send_photo_async_success(self, notifier, temp_dir: Path):
        """Test successful photo sending."""
        # Create test image
        screenshot = temp_dir / "test.png"
        screenshot.write_bytes(b"fake image data")

        mock_bot = MagicMock()
        mock_bot.send_photo = AsyncMock()
        notifier._bot = mock_bot

        result = await notifier._send_photo_async("Test caption", screenshot)

        assert result is True
        mock_bot.send_photo.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_message_async_with_screenshot(self, notifier, temp_dir: Path):
        """Test sending message with screenshot."""
        screenshot = temp_dir / "test.png"
        screenshot.write_bytes(b"fake image data")

        mock_bot = MagicMock()
        mock_bot.send_photo = AsyncMock()
        notifier._bot = mock_bot

        message = NotificationMessage(
            type=NotificationType.JACKPOT,
            title="",
            body="",
            offer_value=250000,
            screenshot_path=screenshot,
        )

        result = await notifier.send_message_async(message)

        assert result is True
        mock_bot.send_photo.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_message_async_without_screenshot(self, notifier):
        """Test sending message without screenshot."""
        mock_bot = MagicMock()
        mock_bot.send_message = AsyncMock()
        notifier._bot = mock_bot

        message = NotificationMessage(
            type=NotificationType.NORMAL,
            title="",
            body="",
            offer_value=150000,
        )

        result = await notifier.send_message_async(message)

        assert result is True
        mock_bot.send_message.assert_called_once()


class TestTelegramNotifierSync:
    """Synchronous test cases for TelegramNotifier."""

    @pytest.fixture
    def notifier(self):
        """Create a notifier instance with mocked bot."""
        notifier = TelegramNotifier(
            bot_token="test_token",
            chat_id="test_chat_id",
        )
        mock_bot = MagicMock()
        mock_bot.send_message = AsyncMock()
        mock_bot.send_photo = AsyncMock()
        notifier._bot = mock_bot
        return notifier

    def test_send_message_sync(self, notifier):
        """Test synchronous message sending."""
        message = NotificationMessage(
            type=NotificationType.NORMAL,
            title="",
            body="Test",
        )

        result = notifier.send_message(message)

        assert result is True

    def test_send_text(self, notifier):
        """Test send_text helper method."""
        result = notifier.send_text("Hello world")

        assert result is True

    def test_send_startup_notification(self, notifier):
        """Test startup notification."""
        result = notifier.send_startup_notification()

        assert result is True

    def test_send_offer_notification_normal(self, notifier):
        """Test normal offer notification."""
        result = notifier.send_offer_notification(
            offer_value=150000,
            url="https://amex.com",
        )

        assert result is True

    def test_send_offer_notification_high(self, notifier):
        """Test high offer notification."""
        result = notifier.send_offer_notification(
            offer_value=200000,
            url="https://amex.com",
        )

        assert result is True

    def test_send_offer_notification_jackpot(self, notifier):
        """Test jackpot notification."""
        result = notifier.send_offer_notification(
            offer_value=250000,
            url="https://amex.com",
        )

        assert result is True

    def test_send_warning(self, notifier):
        """Test warning notification."""
        result = notifier.send_warning("This is a warning")

        assert result is True

    def test_send_error(self, notifier):
        """Test error notification."""
        result = notifier.send_error("This is an error")

        assert result is True


class TestCreateNotifier:
    """Test cases for create_notifier factory function."""

    def test_create_from_config(self, sample_config):
        """Test creating notifier from config."""
        notifier = create_notifier(sample_config)

        assert isinstance(notifier, TelegramNotifier)
        assert notifier.bot_token == sample_config["telegram"]["bot_token"]
        assert notifier.chat_id == sample_config["telegram"]["chat_id"]

    def test_create_with_empty_config(self):
        """Test creating notifier with empty config."""
        notifier = create_notifier({})

        assert isinstance(notifier, TelegramNotifier)
        assert notifier.bot_token == ""
        assert notifier.chat_id == ""
