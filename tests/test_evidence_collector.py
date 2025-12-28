"""Tests for evidence collector module."""

import json
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from modules.evidence_collector import (
    EvidenceCollector,
    EvidenceMetadata,
    create_evidence_collector,
)


class TestEvidenceMetadata:
    """Test cases for EvidenceMetadata dataclass."""

    def test_create_minimal(self):
        """Test creating metadata with minimal fields."""
        metadata = EvidenceMetadata(
            timestamp="2024-12-27T14:30:00",
        )

        assert metadata.timestamp == "2024-12-27T14:30:00"
        assert metadata.offer_value is None
        assert metadata.status == "success"

    def test_create_full(self):
        """Test creating metadata with all fields."""
        metadata = EvidenceMetadata(
            timestamp="2024-12-27T14:30:00",
            offer_value=250000,
            url="https://amex.com",
            user_agent="Mozilla/5.0",
            window_size=[1920, 1080],
            ip_address="192.168.1.1",
            network_interface="en0",
            page_title="Business Platinum",
            status="success",
            extra={"custom_field": "value"},
        )

        assert metadata.offer_value == 250000
        assert metadata.window_size == [1920, 1080]
        assert metadata.extra["custom_field"] == "value"

    def test_to_dict(self):
        """Test converting to dictionary."""
        metadata = EvidenceMetadata(
            timestamp="2024-12-27T14:30:00",
            offer_value=250000,
        )

        data = metadata.to_dict()

        assert isinstance(data, dict)
        assert data["timestamp"] == "2024-12-27T14:30:00"
        assert data["offer_value"] == 250000
        # None values should be excluded
        assert "user_agent" not in data or data["user_agent"] is not None


class TestEvidenceCollector:
    """Test cases for EvidenceCollector class."""

    @pytest.fixture
    def collector(self, temp_dir: Path):
        """Create an evidence collector instance."""
        return EvidenceCollector(base_dir=temp_dir)

    def test_init_creates_directories(self, temp_dir: Path):
        """Test that initialization creates required directories."""
        collector = EvidenceCollector(base_dir=temp_dir)

        assert collector.screenshots_dir.exists()
        assert collector.evidence_dir.exists()

    def test_init_with_custom_dirs(self, temp_dir: Path):
        """Test initialization with custom directories."""
        screenshots_dir = temp_dir / "custom_screenshots"
        evidence_dir = temp_dir / "custom_evidence"

        collector = EvidenceCollector(
            base_dir=temp_dir,
            screenshots_dir=screenshots_dir,
            evidence_dir=evidence_dir,
        )

        assert collector.screenshots_dir == screenshots_dir
        assert collector.evidence_dir == evidence_dir
        assert screenshots_dir.exists()
        assert evidence_dir.exists()

    def test_generate_timestamp_id(self, collector):
        """Test timestamp ID generation."""
        timestamp_id = collector._generate_timestamp_id()

        # Should be in format YYYYMMDD_HHMMSS
        assert len(timestamp_id) == 15
        assert "_" in timestamp_id

    def test_generate_screenshot_filename(self, collector):
        """Test screenshot filename generation."""
        filename = collector._generate_screenshot_filename()

        assert filename.endswith(".png")
        assert "_" in filename

    def test_generate_screenshot_filename_with_offer(self, collector):
        """Test screenshot filename with offer value."""
        filename = collector._generate_screenshot_filename(offer_value=250000)

        assert "250000" in filename
        assert filename.endswith(".png")

    def test_generate_screenshot_filename_with_suffix(self, collector):
        """Test screenshot filename with suffix."""
        filename = collector._generate_screenshot_filename(suffix="_region")

        assert filename.endswith("_region.png")

    def test_save_screenshot(self, collector):
        """Test saving screenshot."""
        fake_image = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100

        filepath = collector.save_screenshot(fake_image)

        assert filepath.exists()
        assert filepath.suffix == ".png"
        assert filepath.read_bytes() == fake_image

    def test_save_screenshot_with_offer_value(self, collector):
        """Test saving screenshot with offer value."""
        fake_image = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100

        filepath = collector.save_screenshot(fake_image, offer_value=200000)

        assert filepath.exists()
        assert "200000" in filepath.name


class TestEvidencePackage:
    """Test cases for evidence package creation."""

    @pytest.fixture
    def collector(self, temp_dir: Path):
        """Create an evidence collector instance."""
        return EvidenceCollector(base_dir=temp_dir)

    def test_create_evidence_package_minimal(self, collector):
        """Test creating minimal evidence package."""
        package_dir = collector.create_evidence_package()

        assert package_dir.exists()
        assert (package_dir / "metadata.json").exists()

    def test_create_evidence_package_with_screenshot(self, collector):
        """Test creating package with screenshot."""
        fake_image = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100

        package_dir = collector.create_evidence_package(
            screenshot_data=fake_image,
        )

        assert (package_dir / "screenshot.png").exists()
        assert (package_dir / "screenshot.png").read_bytes() == fake_image

    def test_create_evidence_package_with_cookies(self, collector):
        """Test creating package with cookies."""
        cookies = [
            {"name": "session", "value": "abc123", "domain": ".amex.com"},
        ]

        package_dir = collector.create_evidence_package(
            cookies=cookies,
        )

        cookies_path = package_dir / "cookies.json"
        assert cookies_path.exists()

        saved_cookies = json.loads(cookies_path.read_text())
        assert saved_cookies == cookies

    def test_create_evidence_package_with_html(self, collector):
        """Test creating package with HTML source."""
        html = "<html><body>Test</body></html>"

        package_dir = collector.create_evidence_package(
            page_source=html,
        )

        html_path = package_dir / "page_source.html"
        assert html_path.exists()
        assert html_path.read_text() == html

    def test_create_evidence_package_with_url(self, collector):
        """Test creating package with URL."""
        url = "https://www.americanexpress.com/test"

        package_dir = collector.create_evidence_package(
            url=url,
        )

        url_path = package_dir / "url.txt"
        assert url_path.exists()
        assert url_path.read_text() == url

    def test_create_evidence_package_full(self, collector):
        """Test creating complete evidence package."""
        fake_image = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
        cookies = [{"name": "session", "value": "xyz"}]
        html = "<html><body>Offer: 250,000</body></html>"
        url = "https://amex.com/apply"
        metadata = EvidenceMetadata(
            timestamp=datetime.now().isoformat(),
            offer_value=250000,
            user_agent="Test UA",
            window_size=[1920, 1080],
        )

        package_dir = collector.create_evidence_package(
            offer_value=250000,
            url=url,
            cookies=cookies,
            page_source=html,
            screenshot_data=fake_image,
            metadata=metadata,
        )

        # Check all files exist
        assert (package_dir / "screenshot.png").exists()
        assert (package_dir / "cookies.json").exists()
        assert (package_dir / "page_source.html").exists()
        assert (package_dir / "url.txt").exists()
        assert (package_dir / "metadata.json").exists()

        # Check package name contains offer value
        assert "250000" in package_dir.name

    def test_create_evidence_from_driver(self, collector):
        """Test creating evidence from mock driver."""
        mock_driver = MagicMock()
        mock_driver.current_url = "https://amex.com"
        mock_driver.get_cookies.return_value = [{"name": "test", "value": "123"}]
        mock_driver.page_source = "<html></html>"
        mock_driver.get_screenshot_as_png.return_value = b"PNG DATA"
        mock_driver.title = "Test Page"

        package_dir = collector.create_evidence_from_driver(
            mock_driver,
            offer_value=200000,
        )

        assert package_dir.exists()
        assert (package_dir / "screenshot.png").exists()
        assert (package_dir / "cookies.json").exists()
        assert (package_dir / "page_source.html").exists()


class TestEvidenceListing:
    """Test cases for listing evidence."""

    @pytest.fixture
    def collector_with_data(self, temp_dir: Path):
        """Create collector with some test data."""
        collector = EvidenceCollector(base_dir=temp_dir)

        # Create some evidence packages
        for i in range(3):
            package_dir = collector.evidence_dir / f"2024120{i}_120000"
            package_dir.mkdir()
            (package_dir / "metadata.json").write_text("{}")
            time.sleep(0.01)  # Ensure different timestamps

        # Create some screenshots
        for i in range(3):
            screenshot = collector.screenshots_dir / f"test_{i}.png"
            screenshot.write_bytes(b"PNG")
            time.sleep(0.01)

        return collector

    def test_list_evidence_packages(self, collector_with_data):
        """Test listing evidence packages."""
        packages = collector_with_data.list_evidence_packages()

        assert len(packages) == 3
        # Should be sorted in reverse order
        assert packages[0].name > packages[1].name

    def test_list_screenshots(self, collector_with_data):
        """Test listing screenshots."""
        screenshots = collector_with_data.list_screenshots()

        assert len(screenshots) == 3

    def test_list_empty(self, temp_dir: Path):
        """Test listing when empty."""
        collector = EvidenceCollector(base_dir=temp_dir)
        packages = collector.list_evidence_packages()
        screenshots = collector.list_screenshots()

        assert packages == []
        assert screenshots == []

    def test_get_evidence_metadata(self, collector_with_data):
        """Test getting metadata from package."""
        packages = collector_with_data.list_evidence_packages()

        # Create a package with real metadata
        metadata = EvidenceMetadata(
            timestamp="2024-12-27T14:30:00",
            offer_value=250000,
        )
        metadata_path = packages[0] / "metadata.json"
        metadata_path.write_text(json.dumps(metadata.to_dict()))

        loaded = collector_with_data.get_evidence_metadata(packages[0])

        assert loaded is not None
        assert loaded.offer_value == 250000


class TestEvidenceCleanup:
    """Test cases for evidence cleanup."""

    @pytest.fixture
    def collector(self, temp_dir: Path):
        """Create an evidence collector instance."""
        return EvidenceCollector(base_dir=temp_dir)

    def test_cleanup_old_evidence_keeps_minimum(self, collector):
        """Test that cleanup keeps minimum number."""
        # Create 5 packages
        for i in range(5):
            package_dir = collector.evidence_dir / f"package_{i}"
            package_dir.mkdir()
            (package_dir / "metadata.json").write_text("{}")

        deleted = collector.cleanup_old_evidence(max_age_days=0, keep_min=5)

        assert deleted == 0
        assert len(collector.list_evidence_packages()) == 5

    def test_cleanup_old_screenshots_keeps_minimum(self, collector):
        """Test that cleanup keeps minimum screenshots."""
        # Create 5 screenshots
        for i in range(5):
            screenshot = collector.screenshots_dir / f"test_{i}.png"
            screenshot.write_bytes(b"PNG")

        deleted = collector.cleanup_old_screenshots(max_age_days=0, keep_min=5)

        assert deleted == 0
        assert len(collector.list_screenshots()) == 5


class TestCreateEvidenceCollector:
    """Test cases for factory function."""

    def test_create_with_config(self, sample_config, temp_dir: Path):
        """Test creating collector from config."""
        sample_config["browser"]["profile_path"] = str(temp_dir / "profile")

        collector = create_evidence_collector(sample_config)

        assert isinstance(collector, EvidenceCollector)

    def test_create_with_empty_config(self):
        """Test creating collector with empty config."""
        collector = create_evidence_collector({})

        assert isinstance(collector, EvidenceCollector)
