"""Cookie management for AmEx Welcome Bonus Monitor."""

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Union

from modules.logger import LoggerMixin


@dataclass
class Cookie:
    """Represents a browser cookie."""

    name: str
    value: str
    domain: str
    path: str = "/"
    secure: bool = False
    http_only: bool = False
    same_site: str = "Lax"
    expiry: Optional[int] = None
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary format compatible with Selenium."""
        cookie_dict = {
            "name": self.name,
            "value": self.value,
            "domain": self.domain,
            "path": self.path,
            "secure": self.secure,
            "httpOnly": self.http_only,
            "sameSite": self.same_site,
        }
        if self.expiry is not None:
            cookie_dict["expiry"] = self.expiry
        return cookie_dict

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Cookie":
        """Create Cookie from dictionary."""
        return cls(
            name=data.get("name", ""),
            value=data.get("value", ""),
            domain=data.get("domain", ""),
            path=data.get("path", "/"),
            secure=data.get("secure", False),
            http_only=data.get("httpOnly", False),
            same_site=data.get("sameSite", "Lax"),
            expiry=data.get("expiry"),
            extra={k: v for k, v in data.items() if k not in [
                "name", "value", "domain", "path", "secure", "httpOnly", "sameSite", "expiry"
            ]},
        )

    def matches_domain(self, domain: str) -> bool:
        """Check if cookie matches a domain pattern."""
        cookie_domain = self.domain.lstrip(".")
        check_domain = domain.lstrip(".")

        # Exact match
        if cookie_domain == check_domain:
            return True

        # Subdomain match (cookie domain is suffix of check domain)
        if check_domain.endswith("." + cookie_domain):
            return True

        return False


class CookieManager(LoggerMixin):
    """
    Manages browser cookies with selective clearing capabilities.

    Features:
    - Selective cookie clearing by domain patterns
    - AmEx-specific domain filtering
    - Cookie import/export in JSON format
    - LocalStorage/SessionStorage clearing support
    """

    # AmEx related domains to clear
    AMEX_DOMAINS = [
        "americanexpress.com",
        ".americanexpress.com",
        "amex.com",
        ".amex.com",
        "aexp.com",
        ".aexp.com",
        "amexgbt.com",
        ".amexgbt.com",
    ]

    # Domains to preserve (third-party essentials)
    PRESERVE_DOMAINS = [
        "google.com",
        ".google.com",
        "gstatic.com",
        ".gstatic.com",
        "googleapis.com",
        ".googleapis.com",
    ]

    # Cookie names that should always be cleared for AmEx
    AMEX_SESSION_COOKIES = [
        "JSESSIONID",
        "AWSALB",
        "AWSALBCORS",
        "dtCookie",
        "rxvt",
        "amexJwt",
        "custProfile",
    ]

    def __init__(
        self,
        amex_domains: Optional[List[str]] = None,
        preserve_domains: Optional[List[str]] = None,
    ):
        """
        Initialize the cookie manager.

        Args:
            amex_domains: List of AmEx domain patterns to clear
            preserve_domains: List of domain patterns to preserve
        """
        self.amex_domains = set(amex_domains or self.AMEX_DOMAINS)
        self.preserve_domains = set(preserve_domains or self.PRESERVE_DOMAINS)
        self._driver = None

    def set_driver(self, driver: Any) -> None:
        """
        Set the WebDriver instance.

        Args:
            driver: Selenium WebDriver instance
        """
        self._driver = driver

    def get_all_cookies(self, driver: Optional[Any] = None) -> List[Cookie]:
        """
        Get all cookies from the browser.

        Args:
            driver: Optional WebDriver instance (uses stored driver if not provided)

        Returns:
            List of Cookie objects
        """
        drv = driver or self._driver
        if drv is None:
            raise ValueError("No WebDriver instance available")

        raw_cookies = drv.get_cookies()
        return [Cookie.from_dict(c) for c in raw_cookies]

    def get_amex_cookies(self, driver: Optional[Any] = None) -> List[Cookie]:
        """
        Get only AmEx-related cookies.

        Args:
            driver: Optional WebDriver instance

        Returns:
            List of AmEx cookies
        """
        cookies = self.get_all_cookies(driver)
        return [c for c in cookies if self._is_amex_cookie(c)]

    def get_non_amex_cookies(self, driver: Optional[Any] = None) -> List[Cookie]:
        """
        Get cookies that are NOT AmEx-related.

        Args:
            driver: Optional WebDriver instance

        Returns:
            List of non-AmEx cookies
        """
        cookies = self.get_all_cookies(driver)
        return [c for c in cookies if not self._is_amex_cookie(c)]

    def _is_amex_cookie(self, cookie: Cookie) -> bool:
        """Check if a cookie belongs to AmEx domains."""
        for domain in self.amex_domains:
            if cookie.matches_domain(domain):
                return True
        return False

    def _is_preserved_cookie(self, cookie: Cookie) -> bool:
        """Check if a cookie should be preserved."""
        for domain in self.preserve_domains:
            if cookie.matches_domain(domain):
                return True
        return False

    def clear_amex_cookies(self, driver: Optional[Any] = None) -> int:
        """
        Clear all AmEx-related cookies.

        Args:
            driver: Optional WebDriver instance

        Returns:
            Number of cookies cleared
        """
        drv = driver or self._driver
        if drv is None:
            raise ValueError("No WebDriver instance available")

        amex_cookies = self.get_amex_cookies(drv)
        cleared = 0

        for cookie in amex_cookies:
            try:
                drv.delete_cookie(cookie.name)
                cleared += 1
                self.logger.debug(f"Cleared cookie: {cookie.name} ({cookie.domain})")
            except Exception as e:
                self.logger.warning(f"Failed to clear cookie {cookie.name}: {e}")

        self.logger.info(f"Cleared {cleared} AmEx cookies")
        return cleared

    def clear_cookies_by_domain(
        self, domain: str, driver: Optional[Any] = None
    ) -> int:
        """
        Clear cookies matching a specific domain.

        Args:
            domain: Domain pattern to match
            driver: Optional WebDriver instance

        Returns:
            Number of cookies cleared
        """
        drv = driver or self._driver
        if drv is None:
            raise ValueError("No WebDriver instance available")

        cookies = self.get_all_cookies(drv)
        cleared = 0

        for cookie in cookies:
            if cookie.matches_domain(domain):
                try:
                    drv.delete_cookie(cookie.name)
                    cleared += 1
                except Exception as e:
                    self.logger.warning(f"Failed to clear cookie {cookie.name}: {e}")

        self.logger.info(f"Cleared {cleared} cookies for domain: {domain}")
        return cleared

    def clear_cookies_by_name(
        self, name_pattern: str, driver: Optional[Any] = None
    ) -> int:
        """
        Clear cookies matching a name pattern.

        Args:
            name_pattern: Regex pattern to match cookie names
            driver: Optional WebDriver instance

        Returns:
            Number of cookies cleared
        """
        drv = driver or self._driver
        if drv is None:
            raise ValueError("No WebDriver instance available")

        pattern = re.compile(name_pattern, re.IGNORECASE)
        cookies = self.get_all_cookies(drv)
        cleared = 0

        for cookie in cookies:
            if pattern.search(cookie.name):
                try:
                    drv.delete_cookie(cookie.name)
                    cleared += 1
                except Exception as e:
                    self.logger.warning(f"Failed to clear cookie {cookie.name}: {e}")

        self.logger.info(f"Cleared {cleared} cookies matching pattern: {name_pattern}")
        return cleared

    def clear_session_cookies(self, driver: Optional[Any] = None) -> int:
        """
        Clear known AmEx session cookies.

        Args:
            driver: Optional WebDriver instance

        Returns:
            Number of cookies cleared
        """
        drv = driver or self._driver
        if drv is None:
            raise ValueError("No WebDriver instance available")

        cleared = 0
        for cookie_name in self.AMEX_SESSION_COOKIES:
            try:
                drv.delete_cookie(cookie_name)
                cleared += 1
            except Exception:
                pass  # Cookie might not exist

        self.logger.info(f"Cleared {cleared} session cookies")
        return cleared

    def clear_all_cookies(self, driver: Optional[Any] = None) -> int:
        """
        Clear all cookies.

        Args:
            driver: Optional WebDriver instance

        Returns:
            Number of cookies cleared
        """
        drv = driver or self._driver
        if drv is None:
            raise ValueError("No WebDriver instance available")

        count = len(drv.get_cookies())
        drv.delete_all_cookies()
        self.logger.info(f"Cleared all {count} cookies")
        return count

    def selective_clear(
        self,
        driver: Optional[Any] = None,
        clear_amex: bool = True,
        preserve_third_party: bool = True,
        custom_filter: Optional[Callable[[Cookie], bool]] = None,
    ) -> int:
        """
        Selectively clear cookies based on rules.

        Args:
            driver: Optional WebDriver instance
            clear_amex: Whether to clear AmEx cookies
            preserve_third_party: Whether to preserve non-AmEx cookies
            custom_filter: Optional function returning True for cookies to clear

        Returns:
            Number of cookies cleared
        """
        drv = driver or self._driver
        if drv is None:
            raise ValueError("No WebDriver instance available")

        cookies = self.get_all_cookies(drv)
        cleared = 0

        for cookie in cookies:
            should_clear = False

            # Apply custom filter if provided
            if custom_filter is not None:
                should_clear = custom_filter(cookie)
            elif clear_amex and self._is_amex_cookie(cookie):
                should_clear = True

            # Check if should be preserved
            if preserve_third_party and self._is_preserved_cookie(cookie):
                should_clear = False

            if should_clear:
                try:
                    drv.delete_cookie(cookie.name)
                    cleared += 1
                except Exception as e:
                    self.logger.warning(f"Failed to clear cookie {cookie.name}: {e}")

        self.logger.info(f"Selectively cleared {cleared} cookies")
        return cleared

    def export_cookies(
        self,
        filepath: Union[str, Path],
        driver: Optional[Any] = None,
        amex_only: bool = False,
    ) -> Path:
        """
        Export cookies to JSON file.

        Args:
            filepath: Path to save cookies
            driver: Optional WebDriver instance
            amex_only: Only export AmEx cookies

        Returns:
            Path to saved file
        """
        filepath = Path(filepath)

        if amex_only:
            cookies = self.get_amex_cookies(driver)
        else:
            cookies = self.get_all_cookies(driver)

        data = {
            "exported_at": datetime.now().isoformat(),
            "count": len(cookies),
            "cookies": [c.to_dict() for c in cookies],
        }

        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_text(json.dumps(data, indent=2))

        self.logger.info(f"Exported {len(cookies)} cookies to {filepath}")
        return filepath

    def import_cookies(
        self,
        filepath: Union[str, Path],
        driver: Optional[Any] = None,
        filter_domains: Optional[List[str]] = None,
    ) -> int:
        """
        Import cookies from JSON file.

        Args:
            filepath: Path to cookies file
            driver: Optional WebDriver instance
            filter_domains: Only import cookies for these domains

        Returns:
            Number of cookies imported
        """
        drv = driver or self._driver
        if drv is None:
            raise ValueError("No WebDriver instance available")

        filepath = Path(filepath)
        if not filepath.exists():
            raise FileNotFoundError(f"Cookie file not found: {filepath}")

        data = json.loads(filepath.read_text())
        cookies_data = data.get("cookies", [])

        imported = 0
        for cookie_data in cookies_data:
            cookie = Cookie.from_dict(cookie_data)

            # Apply domain filter if specified
            if filter_domains:
                matches = any(
                    cookie.matches_domain(d) for d in filter_domains
                )
                if not matches:
                    continue

            try:
                drv.add_cookie(cookie.to_dict())
                imported += 1
            except Exception as e:
                self.logger.warning(f"Failed to import cookie {cookie.name}: {e}")

        self.logger.info(f"Imported {imported} cookies from {filepath}")
        return imported

    def clear_local_storage(self, driver: Optional[Any] = None) -> bool:
        """
        Clear browser localStorage.

        Args:
            driver: Optional WebDriver instance

        Returns:
            True if successful
        """
        drv = driver or self._driver
        if drv is None:
            raise ValueError("No WebDriver instance available")

        try:
            drv.execute_script("window.localStorage.clear();")
            self.logger.info("Cleared localStorage")
            return True
        except Exception as e:
            self.logger.warning(f"Failed to clear localStorage: {e}")
            return False

    def clear_session_storage(self, driver: Optional[Any] = None) -> bool:
        """
        Clear browser sessionStorage.

        Args:
            driver: Optional WebDriver instance

        Returns:
            True if successful
        """
        drv = driver or self._driver
        if drv is None:
            raise ValueError("No WebDriver instance available")

        try:
            drv.execute_script("window.sessionStorage.clear();")
            self.logger.info("Cleared sessionStorage")
            return True
        except Exception as e:
            self.logger.warning(f"Failed to clear sessionStorage: {e}")
            return False

    def clear_all_storage(self, driver: Optional[Any] = None) -> bool:
        """
        Clear all browser storage (cookies, localStorage, sessionStorage).

        Args:
            driver: Optional WebDriver instance

        Returns:
            True if all clearing operations succeeded
        """
        drv = driver or self._driver

        success = True
        self.clear_all_cookies(drv)

        if not self.clear_local_storage(drv):
            success = False

        if not self.clear_session_storage(drv):
            success = False

        return success

    def get_storage_item(
        self, key: str, storage_type: str = "local", driver: Optional[Any] = None
    ) -> Optional[str]:
        """
        Get an item from browser storage.

        Args:
            key: Storage key
            storage_type: "local" or "session"
            driver: Optional WebDriver instance

        Returns:
            Storage value or None
        """
        drv = driver or self._driver
        if drv is None:
            raise ValueError("No WebDriver instance available")

        storage = "localStorage" if storage_type == "local" else "sessionStorage"
        try:
            return drv.execute_script(f"return window.{storage}.getItem('{key}');")
        except Exception:
            return None

    def set_storage_item(
        self,
        key: str,
        value: str,
        storage_type: str = "local",
        driver: Optional[Any] = None,
    ) -> bool:
        """
        Set an item in browser storage.

        Args:
            key: Storage key
            value: Storage value
            storage_type: "local" or "session"
            driver: Optional WebDriver instance

        Returns:
            True if successful
        """
        drv = driver or self._driver
        if drv is None:
            raise ValueError("No WebDriver instance available")

        storage = "localStorage" if storage_type == "local" else "sessionStorage"
        try:
            # Escape the value for JavaScript
            escaped_value = json.dumps(value)
            drv.execute_script(f"window.{storage}.setItem('{key}', {escaped_value});")
            return True
        except Exception as e:
            self.logger.warning(f"Failed to set storage item: {e}")
            return False


def create_cookie_manager(
    config: Optional[Dict[str, Any]] = None
) -> CookieManager:
    """
    Factory function to create a CookieManager instance.

    Args:
        config: Optional configuration dictionary

    Returns:
        Configured CookieManager instance
    """
    if config is None:
        return CookieManager()

    cookie_config = config.get("cookie_management", {})
    amex_domains = cookie_config.get("amex_domains")
    preserve_domains = cookie_config.get("preserve_domains")

    return CookieManager(
        amex_domains=amex_domains,
        preserve_domains=preserve_domains,
    )
