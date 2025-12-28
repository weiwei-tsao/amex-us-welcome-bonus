"""Telegram notification module for AmEx Welcome Bonus Monitor."""

import asyncio
import logging
import tempfile
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional, Union

from telegram import Bot
from telegram.error import NetworkError, RetryAfter, TelegramError

from .exceptions import TelegramError as CustomTelegramError
from .exceptions import TelegramRateLimitError

logger = logging.getLogger("amex_monitor.notifier")


class NotificationType(Enum):
    """Types of notifications."""

    STARTUP = "startup"
    NORMAL = "normal"
    HIGH_OFFER = "high_offer"
    JACKPOT = "jackpot"
    WARNING = "warning"
    ERROR = "error"


@dataclass
class NotificationMessage:
    """Notification message structure."""

    type: NotificationType
    title: str
    body: str
    screenshot_path: Optional[Path] = None
    url: Optional[str] = None
    offer_value: Optional[int] = None
    timestamp: Optional[datetime] = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


class TelegramNotifier:
    """Telegram notification sender with retry mechanism."""

    # Message templates
    TEMPLATES = {
        NotificationType.STARTUP: """
🚀 *AmEx Monitor 已启动*

⏰ 时间: {timestamp}
📊 状态: 运行中
🔧 配置: 已加载
""",
        NotificationType.NORMAL: """
📊 *检测报告*

💰 当前 Offer: {offer_value:,} 积分
🕐 时间: {timestamp}
📈 状态: 正常
""",
        NotificationType.HIGH_OFFER: """
🎯 *发现高额 Offer!*

💰 积分: *{offer_value:,}*
💳 卡片: Business Platinum
🕐 时间: {timestamp}
🔗 链接: [点击查看]({url})

_建议关注，可能还会更高_
""",
        NotificationType.JACKPOT: """
🎰 *JACKPOT! 发现超高额 Offer!*

💰 积分: *{offer_value:,}*
💳 卡片: Business Platinum
🕐 时间: {timestamp}
🔗 链接: [立即申请]({url})

⚠️ *请在 15 分钟内操作!*
🖥️ 远程桌面已就绪，请立即连接

_浏览器已保持打开状态_
""",
        NotificationType.WARNING: """
⚠️ *警告*

{body}

🕐 时间: {timestamp}
""",
        NotificationType.ERROR: """
❌ *错误*

{body}

🕐 时间: {timestamp}
""",
    }

    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        max_retries: int = 3,
        retry_delay: float = 5.0,
    ):
        """
        Initialize Telegram notifier.

        Args:
            bot_token: Telegram bot token
            chat_id: Target chat ID
            max_retries: Maximum retry attempts
            retry_delay: Base delay between retries (seconds)
        """
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self._bot: Optional[Bot] = None

    @property
    def bot(self) -> Bot:
        """Get or create bot instance."""
        if self._bot is None:
            self._bot = Bot(token=self.bot_token)
        return self._bot

    def _format_message(self, message: NotificationMessage) -> str:
        """Format notification message using template."""
        template = self.TEMPLATES.get(message.type, "{body}")

        timestamp_str = message.timestamp.strftime("%Y-%m-%d %H:%M:%S")

        return template.format(
            title=message.title,
            body=message.body,
            timestamp=timestamp_str,
            offer_value=message.offer_value or 0,
            url=message.url or "",
        ).strip()

    def _is_event_loop_closed_error(self, error: Exception) -> bool:
        """Check if error is due to event loop being closed."""
        error_str = str(error).lower()
        return "event loop is closed" in error_str or "loop is closed" in error_str

    async def _send_with_retry(
        self,
        send_func,
        *args,
        **kwargs,
    ) -> bool:
        """
        Send message with retry mechanism.

        Args:
            send_func: Async function to call
            *args: Positional arguments
            **kwargs: Keyword arguments

        Returns:
            True if sent successfully
        """
        last_error = None

        for attempt in range(self.max_retries):
            try:
                await send_func(*args, **kwargs)
                logger.info(f"Message sent successfully (attempt {attempt + 1})")
                return True

            except RetryAfter as e:
                # Rate limit - wait the specified time
                wait_time = e.retry_after
                logger.warning(f"Rate limited, waiting {wait_time}s")
                try:
                    await asyncio.sleep(wait_time)
                except RuntimeError as re:
                    if self._is_event_loop_closed_error(re):
                        logger.debug("Event loop closed during shutdown, stopping retry")
                        return False
                    raise
                last_error = e

            except NetworkError as e:
                # Check if this is an event loop closed error (wrapped in NetworkError)
                if self._is_event_loop_closed_error(e):
                    logger.debug("Event loop closed during shutdown, stopping retry")
                    return False

                # Network error - retry with backoff
                wait_time = self.retry_delay * (2**attempt)
                logger.warning(f"Network error, retrying in {wait_time}s: {e}")
                try:
                    await asyncio.sleep(wait_time)
                except RuntimeError as re:
                    if self._is_event_loop_closed_error(re):
                        logger.debug("Event loop closed during shutdown, stopping retry")
                        return False
                    raise
                last_error = e

            except TelegramError as e:
                logger.error(f"Telegram error: {e}")
                last_error = e
                break

        if last_error:
            if isinstance(last_error, RetryAfter):
                raise TelegramRateLimitError(f"Rate limit exceeded: {last_error}")
            raise CustomTelegramError(f"Failed to send message: {last_error}")

        return False

    async def send_message_async(
        self,
        message: NotificationMessage,
    ) -> bool:
        """
        Send notification message asynchronously.

        Args:
            message: Notification message to send

        Returns:
            True if sent successfully
        """
        text = self._format_message(message)

        # Send with screenshot if available
        if message.screenshot_path and message.screenshot_path.exists():
            return await self._send_photo_async(text, message.screenshot_path)
        else:
            return await self._send_text_async(text)

    async def _send_text_async(self, text: str) -> bool:
        """Send text message."""

        async def send():
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=text,
                parse_mode="Markdown",
                disable_web_page_preview=True,
            )

        return await self._send_with_retry(send)

    async def _send_photo_async(self, caption: str, photo_path: Path) -> bool:
        """Send photo with caption."""

        async def send():
            with open(photo_path, "rb") as photo:
                await self.bot.send_photo(
                    chat_id=self.chat_id,
                    photo=photo,
                    caption=caption,
                    parse_mode="Markdown",
                )

        return await self._send_with_retry(send)

    def send_message(self, message: Union[NotificationMessage, str]) -> bool:
        """
        Send notification message (synchronous wrapper).

        Args:
            message: Notification message or plain text string to send

        Returns:
            True if sent successfully
        """
        if isinstance(message, str):
            # Plain text string - send directly
            return asyncio.run(self._send_text_async(message))
        else:
            # NotificationMessage object
            return asyncio.run(self.send_message_async(message))

    def send_text(self, text: str, notification_type: NotificationType = NotificationType.NORMAL) -> bool:
        """
        Send simple text message.

        Args:
            text: Text to send
            notification_type: Type of notification

        Returns:
            True if sent successfully
        """
        message = NotificationMessage(
            type=notification_type,
            title="",
            body=text,
        )
        return self.send_message(message)

    def send_startup_notification(self) -> bool:
        """Send startup notification."""
        message = NotificationMessage(
            type=NotificationType.STARTUP,
            title="Monitor Started",
            body="",
        )
        return self.send_message(message)

    def send_offer_notification(
        self,
        offer_value: int,
        url: str,
        screenshot_path: Optional[Path] = None,
    ) -> bool:
        """
        Send offer notification.

        Args:
            offer_value: Offer value in points
            url: URL to the offer page
            screenshot_path: Optional path to screenshot

        Returns:
            True if sent successfully
        """
        # Determine notification type based on value
        if offer_value >= 250000:
            notification_type = NotificationType.JACKPOT
        elif offer_value >= 200000:
            notification_type = NotificationType.HIGH_OFFER
        else:
            notification_type = NotificationType.NORMAL

        message = NotificationMessage(
            type=notification_type,
            title=f"Offer: {offer_value:,}",
            body="",
            offer_value=offer_value,
            url=url,
            screenshot_path=screenshot_path,
        )
        return self.send_message(message)

    def send_warning(self, warning_text: str) -> bool:
        """Send warning notification."""
        message = NotificationMessage(
            type=NotificationType.WARNING,
            title="Warning",
            body=warning_text,
        )
        return self.send_message(message)

    def send_error(self, error_text: str) -> bool:
        """Send error notification."""
        message = NotificationMessage(
            type=NotificationType.ERROR,
            title="Error",
            body=error_text,
        )
        return self.send_message(message)

    def send_photo(
        self,
        photo_data: bytes,
        caption: str = "",
    ) -> bool:
        """
        Send photo with caption (synchronous).

        Args:
            photo_data: Photo bytes (PNG/JPEG)
            caption: Optional caption text

        Returns:
            True if sent successfully
        """
        # Save bytes to temp file and send
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(photo_data)
            temp_path = Path(f.name)

        try:
            return asyncio.run(self._send_photo_async(caption, temp_path))
        finally:
            # Clean up temp file
            try:
                temp_path.unlink()
            except Exception:
                pass

    def send_simple_message(self, text: str) -> bool:
        """
        Send a simple text message (synchronous).

        Args:
            text: Text message to send

        Returns:
            True if sent successfully
        """
        return asyncio.run(self._send_text_async(text))


def create_notifier(config: dict) -> TelegramNotifier:
    """
    Create notifier from configuration.

    Args:
        config: Configuration dictionary with telegram section

    Returns:
        Configured TelegramNotifier instance
    """
    telegram_config = config.get("telegram", {})

    return TelegramNotifier(
        bot_token=telegram_config.get("bot_token", ""),
        chat_id=telegram_config.get("chat_id", ""),
    )
