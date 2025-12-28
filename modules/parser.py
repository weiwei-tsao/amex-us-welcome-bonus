"""Page parser for extracting AmEx welcome bonus offers."""

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from modules.logger import LoggerMixin


class ParseStatus(Enum):
    """Status of parsing operation."""

    SUCCESS = "success"
    NO_OFFER_FOUND = "no_offer_found"
    BLOCKED = "blocked"
    ERROR_PAGE = "error_page"
    CAPTCHA = "captcha"
    INCOMPLETE_PAGE = "incomplete_page"
    PARSE_ERROR = "parse_error"


@dataclass
class ParseResult:
    """Result of parsing a page for offers."""

    status: ParseStatus
    offers: List[int] = field(default_factory=list)
    max_offer: Optional[int] = None
    card_type: Optional[str] = None
    parse_method: Optional[str] = None
    confidence: float = 0.0
    error_message: Optional[str] = None
    raw_matches: List[str] = field(default_factory=list)
    context_validated: bool = False
    extra: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        """Calculate max_offer from offers list."""
        if self.offers and self.max_offer is None:
            self.max_offer = max(self.offers)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "status": self.status.value,
            "offers": self.offers,
            "max_offer": self.max_offer,
            "card_type": self.card_type,
            "parse_method": self.parse_method,
            "confidence": self.confidence,
            "error_message": self.error_message,
            "raw_matches": self.raw_matches,
            "context_validated": self.context_validated,
            "extra": self.extra,
        }


class OfferParser(LoggerMixin):
    """
    Multi-layer parser for extracting AmEx welcome bonus offers.

    Parsing strategy:
    - Layer 1: Regex pattern matching
    - Layer 2: CSS selector parsing (requires BeautifulSoup)
    - Layer 3: XPath parsing (requires lxml)
    - Layer 4: Full-text search with context validation
    """

    # Default configuration
    DEFAULT_CONFIG = {
        "min_offer": 50000,
        "max_offer": 400000,
        "alert_level_1": 200000,
        "alert_level_2": 250000,
    }

    # Regex patterns for offer extraction
    OFFER_PATTERNS = [
        # Pattern 1: "Earn X points" or "Earn X,XXX points"
        r"[Ee]arn\s+([\d,]+)\s*(?:Membership\s*Rewards?|MR)?\s*[Pp]oints?",
        # Pattern 2: "X points" or "X,XXX points" with optional comma
        r"([\d,]+)\s*(?:Membership\s*Rewards?)?\s*[Pp]oints?",
        # Pattern 3: "Welcome offer: X points"
        r"[Ww]elcome\s+[Oo]ffer[:\s]+([\d,]+)\s*[Pp]oints?",
        # Pattern 4: "bonus of X points"
        r"[Bb]onus\s+of\s+([\d,]+)\s*[Pp]oints?",
        # Pattern 5: "X Membership Rewards points"
        r"([\d,]+)\s+Membership\s+Rewards?\s+[Pp]oints?",
        # Pattern 6: Simple number followed by "points"
        r"\b(\d{2,3},?\d{3})\s*[Pp]oints?\b",
    ]

    # Positive keywords that increase confidence
    POSITIVE_KEYWORDS = [
        "welcome bonus",
        "welcome offer",
        "earn",
        "membership rewards",
        "after you spend",
        "within the first",
        "limited time",
        "business platinum",
        "platinum card",
        "gold card",
        "apply now",
        "new card member",
    ]

    # Negative keywords that indicate wrong context
    NEGATIVE_KEYWORDS = [
        "current balance",
        "available points",
        "your points",
        "redeem",
        "transfer points",
        "point value",
        "points earned",
        "total points",
        "account summary",
    ]

    # Block detection patterns - must be specific to avoid false positives
    # These patterns indicate the PAGE ITSELF is blocked, not just containing the word
    BLOCK_PATTERNS = [
        r"access\s+denied",
        r"403\s+forbidden",
        r"access.{0,20}blocked",  # "access has been blocked", "access is blocked"
        r"blocked.{0,20}access",  # "blocked your access"
        r"request\s+blocked",
        r"you.{0,10}been\s+blocked",  # "you have been blocked"
        r"unusual\s+activity",
        r"verify\s+you.?re\s+human",
        r"automated\s+access",
        r"sorry.{0,30}can.?t\s+access",  # "sorry, you can't access"
    ]

    # Strong block indicators - if ANY of these match, it's definitely blocked
    STRONG_BLOCK_PATTERNS = [
        r"<title>[^<]*access\s*denied[^<]*</title>",
        r"<title>[^<]*blocked[^<]*</title>",
        r"<title>[^<]*403[^<]*</title>",
        r"<h1>[^<]*access\s*denied[^<]*</h1>",
        r"cloudflare.{0,50}blocked",
        r"pardon\s+our\s+interruption",  # Common Imperva/Incapsula message
    ]

    # Error page patterns
    ERROR_PATTERNS = [
        r"page\s+not\s+found",
        r"404\s+error",
        r"something\s+went\s+wrong",
        r"temporarily\s+unavailable",
        r"service\s+unavailable",
        r"500\s+error",
        r"internal\s+server\s+error",
    ]

    # Card type patterns
    CARD_PATTERNS = {
        "business_platinum": [
            r"business\s+platinum",
            r"platinum\s+card.*business",
        ],
        "personal_platinum": [
            r"the\s+platinum\s+card",
            r"platinum\s+card(?!\s*for\s*business)",
        ],
        "business_gold": [
            r"business\s+gold",
            r"gold\s+card.*business",
        ],
        "personal_gold": [
            r"gold\s+card(?!\s*for\s*business)",
        ],
    }

    # Page completeness indicators
    COMPLETENESS_INDICATORS = [
        "american express",
        "amex",
        "terms and conditions",
        "apply",
        "card",
    ]

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Initialize the parser.

        Args:
            config: Parser configuration dictionary
        """
        self.config = {**self.DEFAULT_CONFIG, **(config or {})}
        self._compiled_patterns: List[re.Pattern] = []
        self._compile_patterns()

    def _compile_patterns(self) -> None:
        """Pre-compile regex patterns for performance."""
        self._compiled_patterns = [
            re.compile(pattern, re.IGNORECASE) for pattern in self.OFFER_PATTERNS
        ]
        self._block_patterns = [
            re.compile(pattern, re.IGNORECASE) for pattern in self.BLOCK_PATTERNS
        ]
        self._strong_block_patterns = [
            re.compile(pattern, re.IGNORECASE) for pattern in self.STRONG_BLOCK_PATTERNS
        ]
        self._error_patterns = [
            re.compile(pattern, re.IGNORECASE) for pattern in self.ERROR_PATTERNS
        ]

    def parse(self, html_content: str) -> ParseResult:
        """
        Parse HTML content to extract offer information.

        Uses multi-layer strategy:
        1. Check for blocked/error pages
        2. Verify page completeness
        3. Try each parsing layer in order
        4. Validate results with context

        Args:
            html_content: HTML page content

        Returns:
            ParseResult with extracted offers and status
        """
        if not html_content:
            return ParseResult(
                status=ParseStatus.PARSE_ERROR,
                error_message="Empty HTML content",
            )

        # Normalize content for matching
        content_lower = html_content.lower()

        # Check for captcha first (captcha pages may contain "verify" keywords that match block patterns)
        if self._has_captcha(content_lower):
            self.logger.warning("Detected captcha")
            return ParseResult(status=ParseStatus.CAPTCHA)

        # Check for blocked page
        if self._is_blocked(content_lower):
            self.logger.warning("Detected blocked page")
            return ParseResult(status=ParseStatus.BLOCKED)

        # Check for error page
        if self._is_error_page(content_lower):
            self.logger.warning("Detected error page")
            return ParseResult(status=ParseStatus.ERROR_PAGE)

        # Check page completeness
        if not self._is_page_complete(content_lower):
            self.logger.warning("Page appears incomplete")
            return ParseResult(status=ParseStatus.INCOMPLETE_PAGE)

        # Try parsing layers
        result = self._try_all_layers(html_content)

        # Detect card type
        result.card_type = self._detect_card_type(content_lower)

        return result

    def _is_blocked(self, content: str) -> bool:
        """
        Check if page indicates blocked access.

        Uses two-tier detection:
        1. Strong patterns (in title, h1, or known WAF messages) = definite block
        2. Regular patterns = only block if page lacks normal AMEX content
        """
        # Tier 1: Strong block indicators - if any match, definitely blocked
        for pattern in self._strong_block_patterns:
            if pattern.search(content):
                self.logger.debug("Strong block pattern matched")
                return True

        # Tier 2: Regular patterns - need additional validation
        block_matches = []
        for pattern in self._block_patterns:
            match = pattern.search(content)
            if match:
                block_matches.append(match.group(0))

        if not block_matches:
            return False

        # If we have block pattern matches, verify it's not a false positive
        # by checking if the page has normal AMEX credit card content
        amex_content_indicators = [
            "membership rewards",
            "welcome bonus",
            "annual fee",
            "apply now",
            "card benefits",
            "earn points",
        ]

        amex_content_count = sum(1 for ind in amex_content_indicators if ind in content)

        # If page has 2+ AMEX content indicators, it's likely a real page
        # with incidental use of block-related words
        if amex_content_count >= 2:
            self.logger.debug(
                f"Block patterns found ({block_matches}) but page has AMEX content "
                f"({amex_content_count} indicators) - treating as false positive"
            )
            return False

        self.logger.debug(f"Block patterns matched: {block_matches}")
        return True

    def _is_error_page(self, content: str) -> bool:
        """Check if page is an error page."""
        for pattern in self._error_patterns:
            if pattern.search(content):
                return True
        return False

    def _has_captcha(self, content: str) -> bool:
        """Check if page has captcha."""
        captcha_indicators = ["captcha", "recaptcha", "hcaptcha", "verify you're human"]
        return any(indicator in content for indicator in captcha_indicators)

    def _is_page_complete(self, content: str) -> bool:
        """Check if page appears to have loaded completely."""
        matches = sum(
            1 for indicator in self.COMPLETENESS_INDICATORS if indicator in content
        )
        # Require at least 2 indicators
        return matches >= 2

    def _try_all_layers(self, html_content: str) -> ParseResult:
        """Try all parsing layers in order."""
        # Layer 1: Regex
        result = self._parse_with_regex(html_content)
        if result.offers:
            result.parse_method = "regex"
            result = self._validate_with_context(result, html_content)
            if result.offers:
                return result

        # Layer 2: CSS Selector (if BeautifulSoup available)
        try:
            result = self._parse_with_css(html_content)
            if result.offers:
                result.parse_method = "css_selector"
                result = self._validate_with_context(result, html_content)
                if result.offers:
                    return result
        except ImportError:
            self.logger.debug("BeautifulSoup not available, skipping CSS parsing")

        # Layer 3: XPath (if lxml available)
        try:
            result = self._parse_with_xpath(html_content)
            if result.offers:
                result.parse_method = "xpath"
                result = self._validate_with_context(result, html_content)
                if result.offers:
                    return result
        except ImportError:
            self.logger.debug("lxml not available, skipping XPath parsing")

        # Layer 4: Full-text search
        result = self._parse_with_fulltext(html_content)
        if result.offers:
            result.parse_method = "fulltext"
            result = self._validate_with_context(result, html_content)
            if result.offers:
                return result

        # No offers found
        return ParseResult(status=ParseStatus.NO_OFFER_FOUND)

    def _parse_with_regex(self, html_content: str) -> ParseResult:
        """Layer 1: Parse using regex patterns."""
        offers = []
        raw_matches = []

        for pattern in self._compiled_patterns:
            for match in pattern.finditer(html_content):
                raw_match = match.group(0)
                raw_matches.append(raw_match)

                # Extract the number group
                number_str = match.group(1).replace(",", "")
                try:
                    value = int(number_str)
                    if self._is_valid_offer_value(value):
                        offers.append(value)
                except ValueError:
                    continue

        # Remove duplicates while preserving order
        offers = list(dict.fromkeys(offers))

        if offers:
            return ParseResult(
                status=ParseStatus.SUCCESS,
                offers=offers,
                raw_matches=raw_matches,
                confidence=0.7,
            )

        return ParseResult(status=ParseStatus.NO_OFFER_FOUND)

    def _parse_with_css(self, html_content: str) -> ParseResult:
        """Layer 2: Parse using CSS selectors."""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html_content, "html.parser")
        offers = []
        raw_matches = []

        # Common CSS selectors for offer elements
        selectors = [
            "[class*='offer']",
            "[class*='points']",
            "[class*='reward']",
            "[class*='bonus']",
            "[data-points]",
            ".welcome-offer",
            ".card-offer",
            "h1, h2, h3",
        ]

        for selector in selectors:
            try:
                elements = soup.select(selector)
                for elem in elements:
                    text = elem.get_text()
                    raw_matches.append(text[:100])  # Limit length

                    # Extract numbers from element text
                    numbers = re.findall(r"(\d{2,3},?\d{3})", text)
                    for num_str in numbers:
                        try:
                            value = int(num_str.replace(",", ""))
                            if self._is_valid_offer_value(value):
                                offers.append(value)
                        except ValueError:
                            continue
            except Exception:
                continue

        offers = list(dict.fromkeys(offers))

        if offers:
            return ParseResult(
                status=ParseStatus.SUCCESS,
                offers=offers,
                raw_matches=raw_matches,
                confidence=0.8,
            )

        return ParseResult(status=ParseStatus.NO_OFFER_FOUND)

    def _parse_with_xpath(self, html_content: str) -> ParseResult:
        """Layer 3: Parse using XPath."""
        from lxml import html

        tree = html.fromstring(html_content)
        offers = []
        raw_matches = []

        # XPath expressions for offer elements
        xpaths = [
            "//*[contains(@class, 'offer')]//text()",
            "//*[contains(@class, 'points')]//text()",
            "//*[contains(@class, 'reward')]//text()",
            "//*[contains(text(), 'points')]",
            "//*[contains(text(), 'Points')]",
            "//h1//text() | //h2//text() | //h3//text()",
        ]

        for xpath in xpaths:
            try:
                results = tree.xpath(xpath)
                for result in results:
                    text = str(result).strip() if not isinstance(result, str) else result.strip()
                    if text:
                        raw_matches.append(text[:100])

                        numbers = re.findall(r"(\d{2,3},?\d{3})", text)
                        for num_str in numbers:
                            try:
                                value = int(num_str.replace(",", ""))
                                if self._is_valid_offer_value(value):
                                    offers.append(value)
                            except ValueError:
                                continue
            except Exception:
                continue

        offers = list(dict.fromkeys(offers))

        if offers:
            return ParseResult(
                status=ParseStatus.SUCCESS,
                offers=offers,
                raw_matches=raw_matches,
                confidence=0.75,
            )

        return ParseResult(status=ParseStatus.NO_OFFER_FOUND)

    def _parse_with_fulltext(self, html_content: str) -> ParseResult:
        """Layer 4: Full-text search with context validation."""
        # Strip HTML tags for text analysis
        text_only = re.sub(r"<[^>]+>", " ", html_content)
        text_only = re.sub(r"\s+", " ", text_only)

        offers = []
        raw_matches = []

        # Find all large numbers that could be point values
        for match in re.finditer(r"(\d{2,3},?\d{3})", text_only):
            start = max(0, match.start() - 50)
            end = min(len(text_only), match.end() + 50)
            context = text_only[start:end].lower()

            raw_matches.append(context)

            # Check if context contains point-related keywords
            if any(kw in context for kw in ["point", "bonus", "earn", "reward", "offer"]):
                try:
                    value = int(match.group(1).replace(",", ""))
                    if self._is_valid_offer_value(value):
                        offers.append(value)
                except ValueError:
                    continue

        offers = list(dict.fromkeys(offers))

        if offers:
            return ParseResult(
                status=ParseStatus.SUCCESS,
                offers=offers,
                raw_matches=raw_matches,
                confidence=0.5,  # Lower confidence for fulltext
            )

        return ParseResult(status=ParseStatus.NO_OFFER_FOUND)

    def _validate_with_context(
        self, result: ParseResult, html_content: str
    ) -> ParseResult:
        """Validate parsed offers with context analysis."""
        content_lower = html_content.lower()

        # Count positive and negative keyword matches
        positive_count = sum(
            1 for kw in self.POSITIVE_KEYWORDS if kw in content_lower
        )
        negative_count = sum(
            1 for kw in self.NEGATIVE_KEYWORDS if kw in content_lower
        )

        # Adjust confidence based on context
        if positive_count >= 3 and negative_count == 0:
            result.confidence = min(1.0, result.confidence + 0.2)
            result.context_validated = True
        elif negative_count > positive_count:
            result.confidence = max(0.0, result.confidence - 0.3)
            # Filter out offers that might be account balances
            result.offers = [
                o for o in result.offers
                if o >= self.config.get("alert_level_1", 200000)
            ]

        # Recalculate max_offer after filtering
        if result.offers:
            result.max_offer = max(result.offers)
        else:
            result.max_offer = None
            result.status = ParseStatus.NO_OFFER_FOUND

        return result

    def _is_valid_offer_value(self, value: int) -> bool:
        """Check if value is within valid offer range."""
        min_offer = self.config.get("min_offer", 50000)
        max_offer = self.config.get("max_offer", 400000)
        return min_offer <= value <= max_offer

    def _detect_card_type(self, content: str) -> Optional[str]:
        """Detect card type from page content."""
        for card_type, patterns in self.CARD_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, content, re.IGNORECASE):
                    return card_type
        return None

    def get_offer_level(self, offer_value: int) -> str:
        """
        Determine offer level based on value.

        Args:
            offer_value: Point value of the offer

        Returns:
            Level string: "normal", "high", or "jackpot"
        """
        alert_level_2 = self.config.get("alert_level_2", 250000)
        alert_level_1 = self.config.get("alert_level_1", 200000)

        if offer_value >= alert_level_2:
            return "jackpot"
        elif offer_value >= alert_level_1:
            return "high"
        else:
            return "normal"

    def is_high_offer(self, offer_value: int) -> bool:
        """Check if offer value qualifies as high."""
        return offer_value >= self.config.get("alert_level_1", 200000)

    def is_jackpot(self, offer_value: int) -> bool:
        """Check if offer value qualifies as jackpot."""
        return offer_value >= self.config.get("alert_level_2", 250000)


def create_parser(config: Optional[Dict[str, Any]] = None) -> OfferParser:
    """
    Factory function to create a parser instance.

    Args:
        config: Optional configuration dictionary

    Returns:
        Configured OfferParser instance
    """
    parser_config = {}

    if config:
        # Extract threshold config
        thresholds = config.get("thresholds", {})
        parser_config["min_offer"] = thresholds.get("min_offer", 50000)
        parser_config["max_offer"] = thresholds.get("max_offer", 400000)
        parser_config["alert_level_1"] = thresholds.get("alert_level_1", 200000)
        parser_config["alert_level_2"] = thresholds.get("alert_level_2", 250000)

    return OfferParser(parser_config)
