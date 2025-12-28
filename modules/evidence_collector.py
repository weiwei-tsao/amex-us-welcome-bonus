"""Evidence collector module for AmEx Welcome Bonus Monitor."""

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("amex_monitor.evidence_collector")


@dataclass
class EvidenceMetadata:
    """Metadata for collected evidence."""

    timestamp: str
    offer_value: Optional[int] = None
    url: Optional[str] = None
    user_agent: Optional[str] = None
    window_size: Optional[List[int]] = None
    ip_address: Optional[str] = None
    network_interface: Optional[str] = None
    page_title: Optional[str] = None
    status: str = "success"
    error_message: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {k: v for k, v in asdict(self).items() if v is not None}


class EvidenceCollector:
    """Collects and stores evidence from monitoring sessions."""

    def __init__(
        self,
        base_dir: Optional[Path] = None,
        screenshots_dir: Optional[Path] = None,
        evidence_dir: Optional[Path] = None,
    ):
        """
        Initialize evidence collector.

        Args:
            base_dir: Base directory for all data
            screenshots_dir: Directory for screenshots
            evidence_dir: Directory for evidence packages
        """
        if base_dir is None:
            base_dir = Path.cwd() / "data"

        self.base_dir = Path(base_dir)
        self.screenshots_dir = screenshots_dir or self.base_dir / "screenshots"
        self.evidence_dir = evidence_dir or self.base_dir / "evidence"

        # Ensure directories exist
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)
        self.evidence_dir.mkdir(parents=True, exist_ok=True)

    def _generate_timestamp_id(self) -> str:
        """Generate timestamp-based ID."""
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    def _generate_screenshot_filename(
        self,
        offer_value: Optional[int] = None,
        suffix: str = "",
    ) -> str:
        """
        Generate screenshot filename.

        Args:
            offer_value: Optional offer value to include in filename
            suffix: Optional suffix (e.g., "_region")

        Returns:
            Filename string
        """
        timestamp = self._generate_timestamp_id()

        if offer_value:
            return f"{timestamp}_{offer_value:d}{suffix}.png"
        else:
            return f"{timestamp}{suffix}.png"

    def save_screenshot_from_driver(
        self,
        driver,
        offer_value: Optional[int] = None,
    ) -> Path:
        """
        Save screenshot from Selenium WebDriver.

        Args:
            driver: Selenium WebDriver instance
            offer_value: Optional offer value

        Returns:
            Path to saved screenshot
        """
        screenshot_data = driver.get_screenshot_as_png()
        return self.save_screenshot(screenshot_data, offer_value=offer_value)

    def create_evidence_package(
        self,
        offer_value: Optional[int] = None,
        url: Optional[str] = None,
        cookies: Optional[List[Dict]] = None,
        page_source: Optional[str] = None,
        screenshot_data: Optional[bytes] = None,
        metadata: Optional[EvidenceMetadata] = None,
    ) -> Path:
        """
        Create a complete evidence package.

        Args:
            offer_value: Offer value in points
            url: Page URL
            cookies: Browser cookies
            page_source: HTML source
            screenshot_data: Screenshot bytes
            metadata: Additional metadata

        Returns:
            Path to evidence package directory
        """
        # Create timestamped directory
        timestamp_id = self._generate_timestamp_id()
        if offer_value:
            package_dir = self.evidence_dir / f"{timestamp_id}_{offer_value}"
        else:
            package_dir = self.evidence_dir / timestamp_id

        package_dir.mkdir(parents=True, exist_ok=True)

        # Save screenshot
        if screenshot_data:
            screenshot_path = package_dir / "screenshot.png"
            screenshot_path.write_bytes(screenshot_data)
            logger.debug(f"Saved screenshot: {screenshot_path}")

        # Save cookies
        if cookies:
            cookies_path = package_dir / "cookies.json"
            cookies_path.write_text(
                json.dumps(cookies, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            logger.debug(f"Saved cookies: {cookies_path}")

        # Save HTML source
        if page_source:
            html_path = package_dir / "page_source.html"
            html_path.write_text(page_source, encoding="utf-8")
            logger.debug(f"Saved HTML: {html_path}")

        # Save URL
        if url:
            url_path = package_dir / "url.txt"
            url_path.write_text(url, encoding="utf-8")
            logger.debug(f"Saved URL: {url_path}")

        # Save metadata
        if metadata is None:
            metadata = EvidenceMetadata(
                timestamp=datetime.now().isoformat(),
                offer_value=offer_value,
                url=url,
            )
        else:
            # Update timestamp if not set
            if not metadata.timestamp:
                metadata.timestamp = datetime.now().isoformat()

        metadata_path = package_dir / "metadata.json"
        metadata_path.write_text(
            json.dumps(metadata.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        logger.debug(f"Saved metadata: {metadata_path}")

        logger.info(f"Evidence package created: {package_dir}")

        return package_dir

    def create_evidence_from_driver(
        self,
        driver,
        offer_value: Optional[int] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> Path:
        """
        Create evidence package from Selenium WebDriver.

        Args:
            driver: Selenium WebDriver instance
            offer_value: Optional offer value
            extra_metadata: Additional metadata fields

        Returns:
            Path to evidence package directory
        """
        # Collect data from driver
        url = driver.current_url
        cookies = driver.get_cookies()
        page_source = driver.page_source
        screenshot_data = driver.get_screenshot_as_png()

        # Get page title
        page_title = driver.title

        # Build metadata
        metadata = EvidenceMetadata(
            timestamp=datetime.now().isoformat(),
            offer_value=offer_value,
            url=url,
            page_title=page_title,
        )

        if extra_metadata:
            metadata.extra = extra_metadata

        return self.create_evidence_package(
            offer_value=offer_value,
            url=url,
            cookies=cookies,
            page_source=page_source,
            screenshot_data=screenshot_data,
            metadata=metadata,
        )

    def list_evidence_packages(self) -> List[Path]:
        """
        List all evidence packages.

        Returns:
            List of evidence package directories, sorted by date descending
        """
        if not self.evidence_dir.exists():
            return []

        packages = [d for d in self.evidence_dir.iterdir() if d.is_dir()]
        return sorted(packages, reverse=True)

    def list_screenshots(self) -> List[Path]:
        """
        List all screenshots.

        Returns:
            List of screenshot files, sorted by date descending
        """
        if not self.screenshots_dir.exists():
            return []

        screenshots = list(self.screenshots_dir.glob("*.png"))
        return sorted(screenshots, reverse=True)

    def get_evidence_metadata(self, package_path: Path) -> Optional[EvidenceMetadata]:
        """
        Get metadata from evidence package.

        Args:
            package_path: Path to evidence package directory

        Returns:
            EvidenceMetadata or None if not found
        """
        metadata_path = package_path / "metadata.json"

        if not metadata_path.exists():
            return None

        try:
            data = json.loads(metadata_path.read_text(encoding="utf-8"))
            return EvidenceMetadata(**data)
        except (json.JSONDecodeError, TypeError) as e:
            logger.error(f"Failed to load metadata from {metadata_path}: {e}")
            return None

    def cleanup_old_evidence(
        self,
        max_age_days: int = 30,
        keep_min: int = 10,
    ) -> int:
        """
        Clean up old evidence packages.

        Args:
            max_age_days: Maximum age in days
            keep_min: Minimum number of packages to keep

        Returns:
            Number of packages deleted
        """
        packages = self.list_evidence_packages()

        if len(packages) <= keep_min:
            return 0

        # Keep minimum number
        packages_to_check = packages[keep_min:]

        deleted = 0
        cutoff = datetime.now().timestamp() - (max_age_days * 24 * 60 * 60)

        for package in packages_to_check:
            if package.stat().st_mtime < cutoff:
                # Delete package
                import shutil

                shutil.rmtree(package)
                logger.info(f"Deleted old evidence: {package}")
                deleted += 1

        return deleted

    def create_evidence_session(self, session_name: str) -> Path:
        """
        Create a new evidence session directory.

        Args:
            session_name: Name/identifier for the session

        Returns:
            Path to the created session directory
        """
        timestamp_id = self._generate_timestamp_id()
        session_dir = self.evidence_dir / f"{timestamp_id}_{session_name}"
        session_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Evidence session created: {session_dir}")
        return session_dir

    def save_screenshot(
        self,
        screenshot_data: bytes,
        evidence_dir: Optional[Path] = None,
        filename: str = "screenshot.png",
        offer_value: Optional[int] = None,
        suffix: str = "",
    ) -> Path:
        """
        Save screenshot to file.

        Args:
            screenshot_data: PNG image bytes
            evidence_dir: Directory to save in (if None, uses screenshots_dir)
            filename: Filename to use (if evidence_dir provided)
            offer_value: Optional offer value (used if evidence_dir is None)
            suffix: Optional filename suffix (used if evidence_dir is None)

        Returns:
            Path to saved screenshot
        """
        if evidence_dir is not None:
            # Save to specific evidence directory
            filepath = evidence_dir / filename
            filepath.write_bytes(screenshot_data)
            logger.debug(f"Screenshot saved: {filepath}")
            return filepath
        else:
            # Save to general screenshots directory with generated name
            gen_filename = self._generate_screenshot_filename(offer_value, suffix)
            filepath = self.screenshots_dir / gen_filename
            filepath.write_bytes(screenshot_data)
            logger.info(f"Screenshot saved: {filepath}")
            return filepath

    def save_html(
        self,
        html_content: str,
        evidence_dir: Path,
        filename: str = "page_source.html",
    ) -> Path:
        """
        Save HTML content to file.

        Args:
            html_content: HTML source string
            evidence_dir: Directory to save in
            filename: Filename to use

        Returns:
            Path to saved file
        """
        filepath = evidence_dir / filename
        filepath.write_text(html_content, encoding="utf-8")
        logger.debug(f"HTML saved: {filepath}")
        return filepath

    def save_cookies(
        self,
        cookies: List[Dict],
        evidence_dir: Path,
        filename: str = "cookies.json",
    ) -> Path:
        """
        Save cookies to JSON file.

        Args:
            cookies: List of cookie dictionaries
            evidence_dir: Directory to save in
            filename: Filename to use

        Returns:
            Path to saved file
        """
        filepath = evidence_dir / filename
        filepath.write_text(
            json.dumps(cookies, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        logger.debug(f"Cookies saved: {filepath}")
        return filepath

    def save_metadata(
        self,
        evidence_dir: Path,
        metadata: Dict[str, Any],
    ) -> Path:
        """
        Save metadata to JSON file.

        Args:
            evidence_dir: Directory to save in
            metadata: Metadata dictionary

        Returns:
            Path to saved file
        """
        filepath = evidence_dir / "metadata.json"
        filepath.write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        logger.debug(f"Metadata saved: {filepath}")
        return filepath

    def cleanup_old_screenshots(
        self,
        max_age_days: int = 7,
        keep_min: int = 50,
    ) -> int:
        """
        Clean up old screenshots.

        Args:
            max_age_days: Maximum age in days
            keep_min: Minimum number of screenshots to keep

        Returns:
            Number of screenshots deleted
        """
        screenshots = self.list_screenshots()

        if len(screenshots) <= keep_min:
            return 0

        screenshots_to_check = screenshots[keep_min:]

        deleted = 0
        cutoff = datetime.now().timestamp() - (max_age_days * 24 * 60 * 60)

        for screenshot in screenshots_to_check:
            if screenshot.stat().st_mtime < cutoff:
                screenshot.unlink()
                logger.info(f"Deleted old screenshot: {screenshot}")
                deleted += 1

        return deleted


def create_evidence_collector(config: dict) -> EvidenceCollector:
    """
    Create evidence collector from configuration.

    Args:
        config: Configuration dictionary

    Returns:
        Configured EvidenceCollector instance
    """
    browser_config = config.get("browser", {})
    base_dir = Path(browser_config.get("profile_path", "./data")).parent

    return EvidenceCollector(base_dir=base_dir)
