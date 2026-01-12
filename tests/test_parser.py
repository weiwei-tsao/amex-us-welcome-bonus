"""Tests for page parser module."""

from pathlib import Path
from typing import Dict

import pytest

from modules.parser import (
    OfferParser,
    ParseResult,
    ParseStatus,
    create_parser,
)


@pytest.fixture
def parser() -> OfferParser:
    """Create a parser instance."""
    return OfferParser()


@pytest.fixture
def fixtures_dir() -> Path:
    """Get the fixtures directory path."""
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def sample_150k(fixtures_dir: Path) -> str:
    """Load 150k offer sample HTML."""
    return (fixtures_dir / "sample_150k.html").read_text()


@pytest.fixture
def sample_200k(fixtures_dir: Path) -> str:
    """Load 200k offer sample HTML."""
    return (fixtures_dir / "sample_200k.html").read_text()


@pytest.fixture
def sample_250k(fixtures_dir: Path) -> str:
    """Load 250k offer sample HTML."""
    return (fixtures_dir / "sample_250k.html").read_text()


@pytest.fixture
def sample_blocked(fixtures_dir: Path) -> str:
    """Load blocked page sample HTML."""
    return (fixtures_dir / "sample_blocked.html").read_text()


@pytest.fixture
def sample_error(fixtures_dir: Path) -> str:
    """Load error page sample HTML."""
    return (fixtures_dir / "sample_error.html").read_text()


@pytest.fixture
def sample_captcha(fixtures_dir: Path) -> str:
    """Load captcha page sample HTML."""
    return (fixtures_dir / "sample_captcha.html").read_text()


@pytest.fixture
def sample_no_offer(fixtures_dir: Path) -> str:
    """Load page without offer sample HTML."""
    return (fixtures_dir / "sample_no_offer.html").read_text()


@pytest.fixture
def sample_multiple_offers(fixtures_dir: Path) -> str:
    """Load multiple offers sample HTML."""
    return (fixtures_dir / "sample_multiple_offers.html").read_text()


class TestParseResult:
    """Test cases for ParseResult dataclass."""

    def test_create_minimal(self):
        """Test creating minimal parse result."""
        result = ParseResult(status=ParseStatus.SUCCESS)

        assert result.status == ParseStatus.SUCCESS
        assert result.offers == []
        assert result.max_offer is None

    def test_create_with_offers(self):
        """Test creating result with offers."""
        result = ParseResult(
            status=ParseStatus.SUCCESS,
            offers=[150000, 200000, 100000],
        )

        assert result.max_offer == 200000
        assert len(result.offers) == 3

    def test_to_dict(self):
        """Test converting to dictionary."""
        result = ParseResult(
            status=ParseStatus.SUCCESS,
            offers=[250000],
            card_type="business_platinum",
            parse_method="regex",
            confidence=0.9,
        )

        data = result.to_dict()

        assert data["status"] == "success"
        assert data["offers"] == [250000]
        assert data["max_offer"] == 250000
        assert data["card_type"] == "business_platinum"


class TestOfferParser:
    """Test cases for OfferParser class."""

    def test_init_default_config(self):
        """Test initialization with default config."""
        parser = OfferParser()

        assert parser.config["min_offer"] == 50000
        assert parser.config["max_offer"] == 400000
        assert parser.config["alert_level_1"] == 200000
        assert parser.config["alert_level_2"] == 250000

    def test_init_custom_config(self):
        """Test initialization with custom config."""
        config = {
            "min_offer": 100000,
            "alert_level_1": 180000,
        }
        parser = OfferParser(config)

        assert parser.config["min_offer"] == 100000
        assert parser.config["alert_level_1"] == 180000
        # Default values should still be present
        assert parser.config["max_offer"] == 400000


class TestParsingOffers:
    """Test cases for offer parsing."""

    def test_parse_150k_offer(self, parser: OfferParser, sample_150k: str):
        """Test parsing 150k offer page."""
        result = parser.parse(sample_150k)

        assert result.status == ParseStatus.SUCCESS
        assert 150000 in result.offers
        assert result.max_offer == 150000
        assert result.card_type == "business_platinum"

    def test_parse_200k_offer(self, parser: OfferParser, sample_200k: str):
        """Test parsing 200k offer page."""
        result = parser.parse(sample_200k)

        assert result.status == ParseStatus.SUCCESS
        assert 200000 in result.offers
        assert result.max_offer == 200000

    def test_parse_250k_offer(self, parser: OfferParser, sample_250k: str):
        """Test parsing 250k offer page."""
        result = parser.parse(sample_250k)

        assert result.status == ParseStatus.SUCCESS
        assert 250000 in result.offers
        assert result.max_offer == 250000

    def test_parse_multiple_offers(
        self, parser: OfferParser, sample_multiple_offers: str
    ):
        """Test parsing page with multiple offers."""
        result = parser.parse(sample_multiple_offers)

        assert result.status == ParseStatus.SUCCESS
        assert len(result.offers) >= 2
        # Should find 200k, 100k, and 75k offers
        assert 200000 in result.offers
        assert 100000 in result.offers

    def test_parse_no_offer(self, parser: OfferParser, sample_no_offer: str):
        """Test parsing page without offers."""
        result = parser.parse(sample_no_offer)

        assert result.status == ParseStatus.NO_OFFER_FOUND
        assert result.offers == []


class TestErrorDetection:
    """Test cases for error page detection."""

    def test_detect_blocked_page(self, parser: OfferParser, sample_blocked: str):
        """Test detecting blocked page."""
        result = parser.parse(sample_blocked)

        assert result.status == ParseStatus.BLOCKED

    def test_no_false_positive_on_legitimate_page(self, parser: OfferParser):
        """Test that legitimate AMEX pages with incidental 'blocked' words don't trigger false positive."""
        # Simulate a real AMEX page that contains "blocked" in cookie/privacy text
        html_with_blocked_word = """
        <html>
        <head><title>American Express Business Platinum Card</title></head>
        <body>
            <h1>The Business Platinum Card from American Express</h1>
            <p>Welcome Bonus: Earn 150,000 Membership Rewards points</p>
            <p>after you spend $20,000 within the first 3 months.</p>
            <p>Annual Fee: $695</p>
            <button>Apply Now</button>
            <div class="cookie-notice">
                Some cookies may be blocked by your browser settings.
            </div>
            <p>Card benefits include travel rewards and more.</p>
        </body>
        </html>
        """
        result = parser.parse(html_with_blocked_word)

        # Should NOT be blocked - it's a legitimate page
        assert result.status != ParseStatus.BLOCKED
        assert result.status == ParseStatus.SUCCESS
        assert 150000 in result.offers

    def test_detect_error_page(self, parser: OfferParser, sample_error: str):
        """Test detecting error page."""
        result = parser.parse(sample_error)

        assert result.status == ParseStatus.ERROR_PAGE

    def test_detect_captcha(self, parser: OfferParser, sample_captcha: str):
        """Test detecting captcha page."""
        result = parser.parse(sample_captcha)

        assert result.status == ParseStatus.CAPTCHA

    def test_empty_content(self, parser: OfferParser):
        """Test handling empty content."""
        result = parser.parse("")

        assert result.status == ParseStatus.PARSE_ERROR
        assert "Empty" in result.error_message


class TestOfferLevelClassification:
    """Test cases for offer level classification."""

    def test_get_offer_level_normal(self, parser: OfferParser):
        """Test normal offer level."""
        level = parser.get_offer_level(150000)
        assert level == "normal"

    def test_get_offer_level_high(self, parser: OfferParser):
        """Test high offer level."""
        level = parser.get_offer_level(200000)
        assert level == "high"

        level = parser.get_offer_level(220000)
        assert level == "high"

    def test_get_offer_level_jackpot(self, parser: OfferParser):
        """Test jackpot offer level."""
        level = parser.get_offer_level(250000)
        assert level == "jackpot"

        level = parser.get_offer_level(300000)
        assert level == "jackpot"

    def test_is_high_offer(self, parser: OfferParser):
        """Test is_high_offer method."""
        assert parser.is_high_offer(200000) is True
        assert parser.is_high_offer(150000) is False

    def test_is_jackpot(self, parser: OfferParser):
        """Test is_jackpot method."""
        assert parser.is_jackpot(250000) is True
        assert parser.is_jackpot(200000) is False


class TestCardTypeDetection:
    """Test cases for card type detection."""

    def test_detect_business_platinum(self, parser: OfferParser, sample_250k: str):
        """Test detecting Business Platinum card."""
        result = parser.parse(sample_250k)
        assert result.card_type == "business_platinum"

    def test_detect_card_from_text(self, parser: OfferParser):
        """Test card detection from various text."""
        html = """
        <html>
        <body>
            <h1>The Platinum Card</h1>
            <p>American Express personal platinum card offer.</p>
            <p>Earn 150,000 points</p>
            <p>Terms and Conditions apply.</p>
        </body>
        </html>
        """
        result = parser.parse(html)
        assert result.card_type == "personal_platinum"


class TestRegexPatterns:
    """Test cases for regex pattern matching."""

    def test_pattern_earn_points(self, parser: OfferParser):
        """Test 'Earn X points' pattern."""
        html = """
        <html>
        <body>
            <p>American Express Card</p>
            <p>Earn 175,000 Membership Rewards points</p>
            <p>Terms and conditions apply.</p>
        </body>
        </html>
        """
        result = parser.parse(html)
        assert 175000 in result.offers

    def test_pattern_welcome_offer(self, parser: OfferParser):
        """Test 'Welcome offer: X points' pattern."""
        html = """
        <html>
        <body>
            <p>American Express</p>
            <p>Welcome Offer: 180,000 Points</p>
            <p>Apply now. Terms apply.</p>
        </body>
        </html>
        """
        result = parser.parse(html)
        assert 180000 in result.offers

    def test_pattern_bonus_of(self, parser: OfferParser):
        """Test 'bonus of X points' pattern."""
        html = """
        <html>
        <body>
            <p>American Express</p>
            <p>Get a bonus of 160,000 points after spending.</p>
            <p>Terms and conditions. Apply.</p>
        </body>
        </html>
        """
        result = parser.parse(html)
        assert 160000 in result.offers


class TestValueValidation:
    """Test cases for offer value validation."""

    def test_filter_too_low_values(self, parser: OfferParser):
        """Test that values below minimum are filtered."""
        html = """
        <html>
        <body>
            <p>American Express</p>
            <p>Earn 5,000 points on everyday purchases.</p>
            <p>Terms and conditions apply.</p>
        </body>
        </html>
        """
        result = parser.parse(html)
        assert 5000 not in result.offers

    def test_filter_too_high_values(self, parser: OfferParser):
        """Test that values above maximum are filtered."""
        html = """
        <html>
        <body>
            <p>American Express</p>
            <p>Account balance: 500,000 points</p>
            <p>Terms and conditions apply.</p>
        </body>
        </html>
        """
        result = parser.parse(html)
        assert 500000 not in result.offers


class TestContextValidation:
    """Test cases for context validation."""

    def test_positive_keywords_increase_confidence(
        self, parser: OfferParser, sample_250k: str
    ):
        """Test that positive keywords increase confidence."""
        result = parser.parse(sample_250k)

        # Page has positive keywords like "welcome bonus", "apply now"
        assert result.confidence >= 0.7
        assert result.context_validated is True

    def test_negative_keywords_in_context(self, parser: OfferParser):
        """Test handling of negative keywords (account balance context)."""
        html = """
        <html>
        <body>
            <h1>Account Summary - American Express</h1>
            <p>Your current balance: 150,000 points</p>
            <p>Available points: 150,000</p>
            <p>Redeem your points today.</p>
            <p>Terms apply.</p>
        </body>
        </html>
        """
        result = parser.parse(html)

        # Should either not find offers or have low confidence
        # because of negative keywords like "current balance", "redeem"
        if result.offers:
            assert result.confidence < 0.7


class TestCreateParser:
    """Test cases for factory function."""

    def test_create_with_empty_config(self):
        """Test creating parser with empty config."""
        parser = create_parser({})
        assert isinstance(parser, OfferParser)

    def test_create_with_thresholds(self):
        """Test creating parser with threshold config."""
        config = {
            "thresholds": {
                "min_offer": 100000,
                "max_offer": 350000,
                "alert_level_1": 180000,
                "alert_level_2": 230000,
            }
        }
        parser = create_parser(config)

        assert parser.config["min_offer"] == 100000
        assert parser.config["max_offer"] == 350000
        assert parser.config["alert_level_1"] == 180000
        assert parser.config["alert_level_2"] == 230000


class TestParseMethodTracking:
    """Test cases for parse method tracking."""

    def test_parse_method_recorded(self, parser: OfferParser, sample_150k: str):
        """Test that parse method is recorded."""
        result = parser.parse(sample_150k)

        assert result.parse_method is not None
        assert result.parse_method in ["regex", "css_selector", "xpath", "fulltext"]

    def test_raw_matches_recorded(self, parser: OfferParser, sample_200k: str):
        """Test that raw matches are recorded."""
        result = parser.parse(sample_200k)

        assert len(result.raw_matches) > 0


class TestIncompletePageDetection:
    """Test cases for incomplete page detection."""

    def test_incomplete_page(self, parser: OfferParser):
        """Test detecting incomplete page."""
        html = """
        <html>
        <body>
            <div class="loading">Loading...</div>
        </body>
        </html>
        """
        result = parser.parse(html)

        assert result.status == ParseStatus.INCOMPLETE_PAGE

    def test_complete_page_detected(self, parser: OfferParser, sample_150k: str):
        """Test that complete page passes check."""
        result = parser.parse(sample_150k)

        # Should not be incomplete
        assert result.status != ParseStatus.INCOMPLETE_PAGE
