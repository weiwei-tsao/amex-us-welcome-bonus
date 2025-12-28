"""Tests for cookie manager module."""

import json
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import pytest

from modules.cookie_manager import (
    Cookie,
    CookieManager,
    create_cookie_manager,
)


class TestCookie:
    """Test cases for Cookie dataclass."""

    def test_create_minimal(self):
        """Test creating cookie with minimal fields."""
        cookie = Cookie(name="test", value="123", domain=".example.com")

        assert cookie.name == "test"
        assert cookie.value == "123"
        assert cookie.domain == ".example.com"
        assert cookie.path == "/"
        assert cookie.secure is False

    def test_create_full(self):
        """Test creating cookie with all fields."""
        cookie = Cookie(
            name="session",
            value="abc123",
            domain=".americanexpress.com",
            path="/",
            secure=True,
            http_only=True,
            same_site="Strict",
            expiry=1735689600,
        )

        assert cookie.secure is True
        assert cookie.http_only is True
        assert cookie.same_site == "Strict"
        assert cookie.expiry == 1735689600

    def test_to_dict(self):
        """Test converting to dictionary."""
        cookie = Cookie(
            name="test",
            value="value",
            domain=".amex.com",
            secure=True,
            http_only=True,
        )

        data = cookie.to_dict()

        assert data["name"] == "test"
        assert data["value"] == "value"
        assert data["domain"] == ".amex.com"
        assert data["secure"] is True
        assert data["httpOnly"] is True

    def test_from_dict(self):
        """Test creating from dictionary."""
        data = {
            "name": "JSESSIONID",
            "value": "xyz789",
            "domain": ".americanexpress.com",
            "path": "/",
            "secure": True,
            "httpOnly": True,
            "sameSite": "Lax",
            "expiry": 1735689600,
        }

        cookie = Cookie.from_dict(data)

        assert cookie.name == "JSESSIONID"
        assert cookie.value == "xyz789"
        assert cookie.domain == ".americanexpress.com"
        assert cookie.expiry == 1735689600

    def test_matches_domain_exact(self):
        """Test exact domain matching."""
        cookie = Cookie(name="test", value="val", domain="americanexpress.com")

        assert cookie.matches_domain("americanexpress.com") is True
        assert cookie.matches_domain("other.com") is False

    def test_matches_domain_with_dot(self):
        """Test domain matching with leading dot."""
        cookie = Cookie(name="test", value="val", domain=".americanexpress.com")

        assert cookie.matches_domain("americanexpress.com") is True
        assert cookie.matches_domain("www.americanexpress.com") is True
        assert cookie.matches_domain("sub.americanexpress.com") is True

    def test_matches_domain_subdomain(self):
        """Test subdomain matching."""
        cookie = Cookie(name="test", value="val", domain="americanexpress.com")

        assert cookie.matches_domain("www.americanexpress.com") is True
        assert cookie.matches_domain("api.americanexpress.com") is True


class TestCookieManager:
    """Test cases for CookieManager class."""

    @pytest.fixture
    def manager(self) -> CookieManager:
        """Create a cookie manager instance."""
        return CookieManager()

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver."""
        driver = MagicMock()
        driver.get_cookies.return_value = [
            {
                "name": "JSESSIONID",
                "value": "abc123",
                "domain": ".americanexpress.com",
                "path": "/",
                "secure": True,
                "httpOnly": True,
            },
            {
                "name": "session",
                "value": "xyz789",
                "domain": ".amex.com",
                "path": "/",
                "secure": True,
            },
            {
                "name": "_ga",
                "value": "GA1.2.123",
                "domain": ".google.com",
                "path": "/",
            },
            {
                "name": "other",
                "value": "value",
                "domain": ".otherdomain.com",
                "path": "/",
            },
        ]
        return driver

    def test_init_default_domains(self, manager: CookieManager):
        """Test initialization with default domains."""
        assert "americanexpress.com" in manager.amex_domains
        assert ".amex.com" in manager.amex_domains
        assert ".google.com" in manager.preserve_domains

    def test_init_custom_domains(self):
        """Test initialization with custom domains."""
        manager = CookieManager(
            amex_domains=["custom.amex.com"],
            preserve_domains=["keep.com"],
        )

        assert "custom.amex.com" in manager.amex_domains
        assert "keep.com" in manager.preserve_domains

    def test_set_driver(self, manager: CookieManager, mock_driver: MagicMock):
        """Test setting WebDriver instance."""
        manager.set_driver(mock_driver)
        assert manager._driver is mock_driver

    def test_get_all_cookies(self, manager: CookieManager, mock_driver: MagicMock):
        """Test getting all cookies."""
        cookies = manager.get_all_cookies(mock_driver)

        assert len(cookies) == 4
        assert all(isinstance(c, Cookie) for c in cookies)

    def test_get_amex_cookies(self, manager: CookieManager, mock_driver: MagicMock):
        """Test getting only AmEx cookies."""
        cookies = manager.get_amex_cookies(mock_driver)

        assert len(cookies) == 2
        # Check for both "amex" and "americanexpress" domains
        for cookie in cookies:
            domain = cookie.domain.lower()
            assert "amex" in domain or "americanexpress" in domain

    def test_get_non_amex_cookies(self, manager: CookieManager, mock_driver: MagicMock):
        """Test getting non-AmEx cookies."""
        cookies = manager.get_non_amex_cookies(mock_driver)

        assert len(cookies) == 2
        for cookie in cookies:
            domain = cookie.domain.lower()
            assert "amex" not in domain and "americanexpress" not in domain


class TestCookieClearing:
    """Test cases for cookie clearing operations."""

    @pytest.fixture
    def manager(self) -> CookieManager:
        """Create a cookie manager instance."""
        return CookieManager()

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver with AmEx cookies."""
        driver = MagicMock()
        driver.get_cookies.return_value = [
            {"name": "amex_cookie", "value": "1", "domain": ".americanexpress.com"},
            {"name": "session", "value": "2", "domain": ".amex.com"},
            {"name": "_ga", "value": "3", "domain": ".google.com"},
        ]
        return driver

    def test_clear_amex_cookies(self, manager: CookieManager, mock_driver: MagicMock):
        """Test clearing AmEx cookies."""
        cleared = manager.clear_amex_cookies(mock_driver)

        assert cleared == 2
        assert mock_driver.delete_cookie.call_count == 2

    def test_clear_cookies_by_domain(
        self, manager: CookieManager, mock_driver: MagicMock
    ):
        """Test clearing cookies by domain."""
        cleared = manager.clear_cookies_by_domain("americanexpress.com", mock_driver)

        assert cleared == 1
        mock_driver.delete_cookie.assert_called_with("amex_cookie")

    def test_clear_cookies_by_name(
        self, manager: CookieManager, mock_driver: MagicMock
    ):
        """Test clearing cookies by name pattern."""
        cleared = manager.clear_cookies_by_name("session", mock_driver)

        assert cleared == 1
        mock_driver.delete_cookie.assert_called_with("session")

    def test_clear_all_cookies(self, manager: CookieManager, mock_driver: MagicMock):
        """Test clearing all cookies."""
        cleared = manager.clear_all_cookies(mock_driver)

        assert cleared == 3
        mock_driver.delete_all_cookies.assert_called_once()

    def test_clear_session_cookies(
        self, manager: CookieManager, mock_driver: MagicMock
    ):
        """Test clearing session cookies."""
        cleared = manager.clear_session_cookies(mock_driver)

        # Should attempt to clear known session cookie names
        assert mock_driver.delete_cookie.call_count > 0


class TestSelectiveClearing:
    """Test cases for selective cookie clearing."""

    @pytest.fixture
    def manager(self) -> CookieManager:
        """Create a cookie manager instance."""
        return CookieManager()

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver."""
        driver = MagicMock()
        driver.get_cookies.return_value = [
            {"name": "amex1", "value": "1", "domain": ".americanexpress.com"},
            {"name": "google", "value": "2", "domain": ".google.com"},
            {"name": "other", "value": "3", "domain": ".other.com"},
        ]
        return driver

    def test_selective_clear_amex_only(
        self, manager: CookieManager, mock_driver: MagicMock
    ):
        """Test selective clearing of AmEx cookies only."""
        cleared = manager.selective_clear(
            mock_driver,
            clear_amex=True,
            preserve_third_party=True,
        )

        assert cleared == 1  # Only AmEx cookie cleared
        mock_driver.delete_cookie.assert_called_with("amex1")

    def test_selective_clear_with_custom_filter(
        self, manager: CookieManager, mock_driver: MagicMock
    ):
        """Test selective clearing with custom filter."""
        # Filter that clears cookies starting with "a"
        custom_filter = lambda c: c.name.startswith("a")

        cleared = manager.selective_clear(
            mock_driver,
            clear_amex=False,
            preserve_third_party=False,
            custom_filter=custom_filter,
        )

        assert cleared == 1
        mock_driver.delete_cookie.assert_called_with("amex1")


class TestCookieImportExport:
    """Test cases for cookie import/export."""

    @pytest.fixture
    def manager(self) -> CookieManager:
        """Create a cookie manager instance."""
        return CookieManager()

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver."""
        driver = MagicMock()
        driver.get_cookies.return_value = [
            {"name": "test", "value": "123", "domain": ".amex.com"},
        ]
        return driver

    def test_export_cookies(
        self, manager: CookieManager, mock_driver: MagicMock, temp_dir: Path
    ):
        """Test exporting cookies to file."""
        filepath = temp_dir / "cookies.json"

        result = manager.export_cookies(filepath, mock_driver)

        assert result == filepath
        assert filepath.exists()

        data = json.loads(filepath.read_text())
        assert "cookies" in data
        assert len(data["cookies"]) == 1

    def test_export_amex_only(
        self, manager: CookieManager, mock_driver: MagicMock, temp_dir: Path
    ):
        """Test exporting AmEx cookies only."""
        mock_driver.get_cookies.return_value = [
            {"name": "amex", "value": "1", "domain": ".amex.com"},
            {"name": "other", "value": "2", "domain": ".other.com"},
        ]

        filepath = temp_dir / "amex_cookies.json"
        result = manager.export_cookies(filepath, mock_driver, amex_only=True)

        data = json.loads(filepath.read_text())
        assert len(data["cookies"]) == 1
        assert data["cookies"][0]["name"] == "amex"

    def test_import_cookies(
        self, manager: CookieManager, mock_driver: MagicMock, temp_dir: Path
    ):
        """Test importing cookies from file."""
        filepath = temp_dir / "cookies.json"
        data = {
            "exported_at": "2024-12-27T00:00:00",
            "count": 1,
            "cookies": [
                {"name": "imported", "value": "val", "domain": ".test.com"},
            ],
        }
        filepath.write_text(json.dumps(data))

        imported = manager.import_cookies(filepath, mock_driver)

        assert imported == 1
        mock_driver.add_cookie.assert_called_once()

    def test_import_cookies_with_filter(
        self, manager: CookieManager, mock_driver: MagicMock, temp_dir: Path
    ):
        """Test importing cookies with domain filter."""
        filepath = temp_dir / "cookies.json"
        data = {
            "cookies": [
                {"name": "keep", "value": "1", "domain": ".amex.com"},
                {"name": "skip", "value": "2", "domain": ".other.com"},
            ],
        }
        filepath.write_text(json.dumps(data))

        imported = manager.import_cookies(
            filepath, mock_driver, filter_domains=["amex.com"]
        )

        assert imported == 1

    def test_import_nonexistent_file(
        self, manager: CookieManager, mock_driver: MagicMock, temp_dir: Path
    ):
        """Test importing from nonexistent file."""
        with pytest.raises(FileNotFoundError):
            manager.import_cookies(temp_dir / "nonexistent.json", mock_driver)


class TestStorageOperations:
    """Test cases for localStorage/sessionStorage operations."""

    @pytest.fixture
    def manager(self) -> CookieManager:
        """Create a cookie manager instance."""
        return CookieManager()

    @pytest.fixture
    def mock_driver(self) -> MagicMock:
        """Create a mock WebDriver."""
        driver = MagicMock()
        driver.execute_script.return_value = None
        return driver

    def test_clear_local_storage(
        self, manager: CookieManager, mock_driver: MagicMock
    ):
        """Test clearing localStorage."""
        result = manager.clear_local_storage(mock_driver)

        assert result is True
        mock_driver.execute_script.assert_called_with(
            "window.localStorage.clear();"
        )

    def test_clear_session_storage(
        self, manager: CookieManager, mock_driver: MagicMock
    ):
        """Test clearing sessionStorage."""
        result = manager.clear_session_storage(mock_driver)

        assert result is True
        mock_driver.execute_script.assert_called_with(
            "window.sessionStorage.clear();"
        )

    def test_clear_all_storage(
        self, manager: CookieManager, mock_driver: MagicMock
    ):
        """Test clearing all storage."""
        mock_driver.get_cookies.return_value = []

        result = manager.clear_all_storage(mock_driver)

        assert result is True
        assert mock_driver.delete_all_cookies.called
        assert mock_driver.execute_script.call_count == 2

    def test_get_storage_item(
        self, manager: CookieManager, mock_driver: MagicMock
    ):
        """Test getting storage item."""
        mock_driver.execute_script.return_value = "stored_value"

        value = manager.get_storage_item("key", "local", mock_driver)

        assert value == "stored_value"
        mock_driver.execute_script.assert_called_with(
            "return window.localStorage.getItem('key');"
        )

    def test_set_storage_item(
        self, manager: CookieManager, mock_driver: MagicMock
    ):
        """Test setting storage item."""
        result = manager.set_storage_item("key", "value", "local", mock_driver)

        assert result is True
        mock_driver.execute_script.assert_called()


class TestNoDriverError:
    """Test cases for operations without WebDriver."""

    @pytest.fixture
    def manager(self) -> CookieManager:
        """Create a cookie manager instance."""
        return CookieManager()

    def test_get_all_cookies_no_driver(self, manager: CookieManager):
        """Test error when no driver available."""
        with pytest.raises(ValueError, match="No WebDriver"):
            manager.get_all_cookies()

    def test_clear_amex_cookies_no_driver(self, manager: CookieManager):
        """Test error when no driver available."""
        with pytest.raises(ValueError, match="No WebDriver"):
            manager.clear_amex_cookies()

    def test_clear_local_storage_no_driver(self, manager: CookieManager):
        """Test error when no driver available."""
        with pytest.raises(ValueError, match="No WebDriver"):
            manager.clear_local_storage()


class TestCreateCookieManager:
    """Test cases for factory function."""

    def test_create_with_empty_config(self):
        """Test creating with empty config."""
        manager = create_cookie_manager({})

        assert isinstance(manager, CookieManager)
        assert len(manager.amex_domains) > 0

    def test_create_with_config(self):
        """Test creating with config."""
        config = {
            "cookie_management": {
                "amex_domains": ["custom.amex.com"],
                "preserve_domains": ["keep.com"],
            }
        }

        manager = create_cookie_manager(config)

        assert "custom.amex.com" in manager.amex_domains
        assert "keep.com" in manager.preserve_domains

    def test_create_with_none_config(self):
        """Test creating with None config."""
        manager = create_cookie_manager(None)

        assert isinstance(manager, CookieManager)
