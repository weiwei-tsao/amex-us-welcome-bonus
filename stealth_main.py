#!/usr/bin/env python3
"""
AmEx Welcome Bonus Monitor - Main Entry Point

Monitors American Express credit card pages for high-value welcome bonus offers.
Integrates all modules for a complete monitoring solution.
"""

import argparse
import signal
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from modules.browser_manager import BrowserManager, create_browser_manager
from modules.config import Config, load_config
from modules.cookie_manager import CookieManager, create_cookie_manager
from modules.evidence_collector import EvidenceCollector, create_evidence_collector
from modules.exceptions import ConfigError
from modules.logger import LoggerMixin, log_session_end, log_session_start, setup_logger
from modules.network_manager import NetworkManager, create_network_manager
from modules.notifier import TelegramNotifier, create_notifier
from modules.parser import OfferParser, ParseResult, ParseStatus, create_parser
from modules.scheduler import (
    CooldownReason,
    Scheduler,
    SchedulerState,
    create_scheduler,
)
from modules.session_keeper import SessionKeeper, create_session_keeper


class StartupChecker(LoggerMixin):
    """Performs startup self-checks."""

    def __init__(self, config: Dict[str, Any]):
        """Initialize startup checker."""
        self.config = config
        self._checks_passed = True

    def check_config(self) -> bool:
        """Check configuration validity."""
        required_keys = [
            "monitoring.target_url",
            "telegram.bot_token",
            "telegram.chat_id",
        ]

        missing = []
        for key in required_keys:
            parts = key.split(".")
            current = self.config
            for part in parts:
                if isinstance(current, dict) and part in current:
                    current = current[part]
                else:
                    missing.append(key)
                    break

        if missing:
            self.logger.error(f"Missing config keys: {missing}")
            return False

        return True

    def check_directories(self) -> bool:
        """Check required directories exist."""
        dirs = [
            Path("data/screenshots"),
            Path("data/evidence"),
            Path("logs"),
        ]

        for d in dirs:
            if not d.exists():
                try:
                    d.mkdir(parents=True, exist_ok=True)
                    self.logger.info(f"Created directory: {d}")
                except Exception as e:
                    self.logger.error(f"Failed to create {d}: {e}")
                    return False

        return True

    def check_network(self) -> bool:
        """Check network connectivity."""
        try:
            import socket

            socket.create_connection(("www.google.com", 80), timeout=5)
            return True
        except OSError:
            self.logger.warning("Network connectivity check failed")
            return False

    def run_all_checks(self) -> bool:
        """Run all startup checks."""
        self.logger.info("Running startup checks...")

        checks = [
            ("Configuration", self.check_config),
            ("Directories", self.check_directories),
            ("Network", self.check_network),
        ]

        all_passed = True
        for name, check_fn in checks:
            try:
                passed = check_fn()
                status = "✓" if passed else "✗"
                self.logger.info(f"  {status} {name}")
                if not passed:
                    all_passed = False
            except Exception as e:
                self.logger.error(f"  ✗ {name}: {e}")
                all_passed = False

        return all_passed


class AmExMonitor(LoggerMixin):
    """
    Main AmEx Welcome Bonus Monitor.

    Orchestrates all modules to monitor for high-value offers.
    """

    def __init__(self, config_path: str = "config.yaml"):
        """
        Initialize the monitor.

        Args:
            config_path: Path to configuration file
        """
        self.config_path = config_path
        self.config: Dict[str, Any] = {}

        # Module instances (initialized in setup)
        self._browser: Optional[BrowserManager] = None
        self._parser: Optional[OfferParser] = None
        self._notifier: Optional[TelegramNotifier] = None
        self._scheduler: Optional[Scheduler] = None
        self._session_keeper: Optional[SessionKeeper] = None
        self._cookie_manager: Optional[CookieManager] = None
        self._evidence_collector: Optional[EvidenceCollector] = None
        self._network_manager: Optional[NetworkManager] = None

        # State
        self._running = False
        self._shutdown_requested = False
        self._last_offer_value: Optional[int] = None

    def setup(self) -> bool:
        """
        Set up all modules.

        Returns:
            True if setup successful
        """
        try:
            # Load configuration
            self.logger.info(f"Loading configuration from {self.config_path}")
            config_obj = Config(self.config_path)
            self.config = config_obj.to_dict()

            # Set up logging
            log_config = self.config.get("logging", {})
            setup_logger(
                level=log_config.get("level", "INFO"),
                max_file_size=log_config.get("max_file_size", "10MB"),
                backup_count=log_config.get("backup_count", 5),
            )

            # Log session start with visible separator
            log_session_start()

            # Run startup checks
            checker = StartupChecker(self.config)
            if not checker.run_all_checks():
                self.logger.warning("Some startup checks failed, continuing anyway...")

            # Initialize modules
            self._init_modules()

            # Register signal handlers
            self._register_signals()

            self.logger.info("Monitor setup complete")
            return True

        except ConfigError as e:
            self.logger.error(f"Configuration error: {e}")
            return False
        except Exception as e:
            self.logger.error(f"Setup failed: {e}")
            return False

    def _init_modules(self) -> None:
        """Initialize all module instances."""
        self.logger.info("Initializing modules...")

        # Browser manager
        self._browser = create_browser_manager(self.config)
        self.logger.debug("  Browser manager initialized")

        # Parser
        self._parser = create_parser(self.config)
        self.logger.debug("  Parser initialized")

        # Notifier (may fail if credentials missing)
        try:
            self._notifier = create_notifier(self.config)
            self.logger.debug("  Notifier initialized")
        except Exception as e:
            self.logger.warning(f"  Notifier failed to initialize: {e}")
            self._notifier = None

        # Scheduler
        self._scheduler = create_scheduler(self.config)
        self._setup_scheduler_callbacks()
        self.logger.debug("  Scheduler initialized")

        # Cookie manager
        self._cookie_manager = create_cookie_manager(self.config)
        self.logger.debug("  Cookie manager initialized")

        # Evidence collector
        self._evidence_collector = create_evidence_collector(self.config)
        self.logger.debug("  Evidence collector initialized")

        # Network manager
        self._network_manager = create_network_manager(self.config)
        self.logger.debug("  Network manager initialized")

    def _setup_scheduler_callbacks(self) -> None:
        """Set up scheduler event callbacks."""
        if not self._scheduler:
            return

        self._scheduler.on("on_jackpot_enter", self._on_jackpot)
        self._scheduler.on("on_cooldown_enter", self._on_cooldown)
        self._scheduler.on("on_burst_enter", self._on_burst_enter)

    def _on_jackpot(self, value: int) -> None:
        """Handle jackpot mode entry."""
        self.logger.info(f"JACKPOT MODE: {value:,} points detected!")
        if self._notifier:
            try:
                self._notifier.send_urgent(
                    f"🎯 AmEx 高额 Offer 发现!\n\n"
                    f"💰 积分: {value:,}\n"
                    f"🕐 时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
                    f"浏览器保持打开状态，请立即查看！"
                )
            except Exception as e:
                self.logger.error(f"Failed to send jackpot notification: {e}")

    def _on_cooldown(self, reason: CooldownReason, duration: int) -> None:
        """Handle cooldown entry."""
        self.logger.warning(f"Entering cooldown: {reason.value} for {duration}s")
        if self._notifier and reason == CooldownReason.BLOCK:
            try:
                self._notifier.send_warning(
                    f"⚠️ 检测到访问限制\n\n"
                    f"原因: {reason.value}\n"
                    f"冷却时间: {duration // 60} 分钟"
                )
            except Exception as e:
                self.logger.error(f"Failed to send cooldown notification: {e}")

    def _on_burst_enter(self) -> None:
        """Handle burst mode entry."""
        self.logger.info("Entering BURST mode - high-value offer detected")

    def _register_signals(self) -> None:
        """Register signal handlers for graceful shutdown."""

        def signal_handler(signum, frame):
            sig_name = signal.Signals(signum).name
            self.logger.info(f"Received {sig_name}, initiating shutdown...")
            self._shutdown_requested = True

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

    def _perform_check(self) -> Optional[int]:
        """
        Perform a single offer check.

        Returns:
            Offer value if found, None otherwise
        """
        target_url = self.config.get("monitoring", {}).get("target_url", "")
        if not target_url:
            self.logger.error("No target URL configured")
            return None

        try:
            # Start browser if needed
            if not self._browser.is_running():
                self.logger.info("Starting browser...")
                self._browser.start()

                # Initialize session keeper
                if self._session_keeper is None:
                    self._session_keeper = create_session_keeper(
                        self._browser.driver, self.config
                    )
                    self._session_keeper.start()

            # Check if we should rotate IP (on burst mode or periodically)
            if self._should_rotate_ip():
                self._rotate_ip()

            # Clear cookies if configured
            if self.config.get("cookie_management", {}).get("clear_before_check", False):
                self._cookie_manager.clear_amex_cookies(self._browser.driver)

            # Navigate to target
            self.logger.info(f"Navigating to {target_url}")
            if not self._browser.navigate(target_url, wait_time=2):
                raise Exception("Navigation failed")

            # Simulate human behavior
            self._browser.simulate_human_behavior()

            # Wait for page to load
            time.sleep(3)

            # Get page source
            page_source = self._browser.get_page_source()
            current_url = self._browser.get_current_url()

            # Parse offers
            result: ParseResult = self._parser.parse(page_source)

            if result.status == ParseStatus.BLOCKED:
                self.logger.warning("Page appears to be blocked")
                raise Exception("Page blocked")

            if result.status == ParseStatus.CAPTCHA:
                self.logger.warning("Captcha detected")
                raise Exception("Captcha detected")

            if not result.offers:
                self.logger.info("No offers found on page")
                return None

            # Get highest offer
            max_offer = max(result.offers)
            self._last_offer_value = max_offer
            self.logger.info(f"Found offers: {result.offers}, highest: {max_offer:,}")

            # Collect evidence for high-value offers
            if max_offer >= self.config.get("thresholds", {}).get("evidence", 150000):
                self._collect_evidence(max_offer, result)

            # Send notification for notable offers
            threshold_notify = self.config.get("thresholds", {}).get("notify", 200000)
            if max_offer >= threshold_notify and self._notifier:
                self._send_offer_notification(max_offer, result)

            return max_offer

        except Exception as e:
            self.logger.error(f"Check failed: {e}")
            # Re-raise to let scheduler handle it
            raise

    def _should_rotate_ip(self) -> bool:
        """Check if IP rotation is needed."""
        if not self._network_manager:
            return False

        burst_config = self.config.get("schedule", {}).get("burst_mode", {})
        if burst_config.get("ip_change", False):
            if self._scheduler and self._scheduler.state == SchedulerState.BURST:
                return True

        return False

    def _rotate_ip(self) -> None:
        """Rotate to a different IP address."""
        if not self._network_manager:
            return

        self.logger.info("Rotating IP address...")
        try:
            old_ip = self._network_manager.get_current_ip()
            if self._network_manager.rotate_interface():
                new_ip = self._network_manager.get_current_ip()
                if old_ip != new_ip:
                    self.logger.info(f"IP rotated: {old_ip} -> {new_ip}")
                else:
                    self.logger.warning("IP rotation may not have changed the address")
        except Exception as e:
            self.logger.error(f"IP rotation failed: {e}")

    def _collect_evidence(self, offer_value: int, result: ParseResult) -> None:
        """Collect evidence for an offer."""
        if not self._evidence_collector:
            return

        try:
            evidence_dir = self._evidence_collector.create_evidence_session(
                f"offer_{offer_value}"
            )

            # Screenshot
            screenshot = self._browser.get_screenshot_as_png()
            if screenshot:
                self._evidence_collector.save_screenshot(
                    screenshot, evidence_dir, "full_page.png"
                )

            # Page source
            self._evidence_collector.save_html(
                self._browser.get_page_source(),
                evidence_dir,
                "page_source.html"
            )

            # Cookies
            self._evidence_collector.save_cookies(
                self._browser.get_cookies(),
                evidence_dir,
                "cookies.json"
            )

            # Metadata
            self._evidence_collector.save_metadata(
                evidence_dir,
                {
                    "offer_value": offer_value,
                    "url": self._browser.get_current_url(),
                    "timestamp": datetime.now().isoformat(),
                    "all_offers": result.offers,
                }
            )

            self.logger.info(f"Evidence collected: {evidence_dir}")

        except Exception as e:
            self.logger.error(f"Failed to collect evidence: {e}")

    def _send_offer_notification(self, offer_value: int, result: ParseResult) -> None:
        """Send notification for an offer."""
        if not self._notifier:
            return

        try:
            message = (
                f"💰 AmEx Offer 发现!\n\n"
                f"积分: {offer_value:,}\n"
                f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"URL: {self._browser.get_current_url()}"
            )

            # Get screenshot
            screenshot = self._browser.get_screenshot_as_png()

            if screenshot:
                self._notifier.send_photo(screenshot, caption=message)
            else:
                self._notifier.send_message(message)

        except Exception as e:
            self.logger.error(f"Failed to send notification: {e}")

    def run(self) -> None:
        """Run the monitor."""
        if not self.setup():
            self.logger.error("Setup failed, exiting")
            sys.exit(1)

        self._running = True
        self.logger.info("AmEx Welcome Bonus Monitor Started")

        # Send startup notification
        if self._notifier:
            try:
                self._notifier.send_message(
                    "🚀 AmEx 监控已启动\n\n"
                    f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                )
            except Exception as e:
                self.logger.warning(f"Failed to send startup notification: {e}")

        # Run the scheduler loop
        try:
            self._scheduler.run_loop(
                check_callback=self._perform_check,
                stop_callback=lambda: self._shutdown_requested,
            )
        except KeyboardInterrupt:
            self.logger.info("Interrupted by user")
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        """Gracefully shutdown the monitor."""
        self.logger.info("Shutting down...")
        self._running = False

        # Stop session keeper
        if self._session_keeper:
            try:
                self._session_keeper.stop()
            except Exception:
                pass

        # Stop browser
        if self._browser:
            try:
                self._browser.stop()
            except Exception:
                pass

        # Send shutdown notification
        if self._notifier:
            try:
                self._notifier.send_message(
                    "🛑 AmEx 监控已停止\n\n"
                    f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                )
            except Exception:
                pass

        self.logger.info("Shutdown complete")

        # Log session end with visible separator
        log_session_end()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="AmEx Welcome Bonus Monitor",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-c", "--config",
        default="config.yaml",
        help="Path to configuration file (default: config.yaml)"
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose logging"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run a single check and exit"
    )

    args = parser.parse_args()

    # Set up basic logging for startup
    import logging
    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # Create and run monitor
    monitor = AmExMonitor(config_path=args.config)

    if args.dry_run:
        # Dry run mode - single check
        if not monitor.setup():
            sys.exit(1)
        try:
            result = monitor._perform_check()
            if result:
                print(f"Offer found: {result:,} points")
            else:
                print("No offers found")
        except Exception as e:
            print(f"Check failed: {e}")
            sys.exit(1)
        finally:
            monitor.shutdown()
    else:
        # Normal operation
        monitor.run()


if __name__ == "__main__":
    main()
