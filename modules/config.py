"""Configuration loader and validator for AmEx Welcome Bonus Monitor."""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import yaml

from .exceptions import ConfigNotFoundError, ConfigValidationError


class Config:
    """Configuration manager with validation and default values."""

    # Default configuration values
    DEFAULTS: Dict[str, Any] = {
        "monitoring": {
            "schedule": {
                "night": {"interval": 7200},
                "morning": {"interval": 1800},
                "daytime": {"interval": 3600},
                "evening": {"interval": 1800},
            },
            "burst_mode": {
                "enabled": True,
                "trigger": "ip_change",
                "check_count": 3,
                "interval_seconds": 90,
            },
            "cooldown_on_error": 1800,
            "cooldown_on_block": 7200,
        },
        "thresholds": {
            "alert_level_1": 200000,
            "alert_level_2": 250000,
        },
        "jackpot_mode": {
            "keepalive_interval": 300,
            "max_keepalive_hours": 4,
            "save_cookies": True,
            "save_screenshot": True,
            "save_html": True,
            "verify_cookies": True,
        },
        "cookie_management": {
            "mode": "selective",
            "clear_domains": ["americanexpress.com", ".americanexpress.com"],
            "preserve_domains": ["google.com", "amazon.com"],
            "clear_localstorage": True,
            "clear_sessionstorage": True,
        },
        "network": {
            "rotation_enabled": False,
            "interfaces": [],
            "rotation_strategy": "round_robin",
        },
        "browser": {
            "headless": False,
            "use_profile": True,
            "profile_path": "./profile",
            "window_sizes": [[1920, 1080], [1440, 900], [1536, 864]],
        },
        "remote_access": {
            "check_on_startup": True,
            "check_interval": 3600,
            "chrome_remote_desktop": True,
            "alert_if_unavailable": True,
        },
        "logging": {
            "level": "INFO",
            "max_file_size": "10MB",
            "backup_count": 5,
        },
    }

    # Required configuration keys
    REQUIRED_KEYS: List[str] = [
        "telegram.bot_token",
        "telegram.chat_id",
        "monitoring.target_url",
    ]

    def __init__(self, config_path: Optional[Union[str, Path]] = None):
        """
        Initialize configuration.

        Args:
            config_path: Path to config.yaml file. If None, will search in
                        current directory and project root.
        """
        self._config: Dict[str, Any] = {}
        self._config_path: Optional[Path] = None

        if config_path:
            self._config_path = Path(config_path)
        else:
            self._config_path = self._find_config_file()

        if self._config_path:
            self._load()
            self._merge_defaults()
            self._validate()

    def _find_config_file(self) -> Optional[Path]:
        """Search for config.yaml in common locations."""
        search_paths = [
            Path.cwd() / "config.yaml",
            Path.cwd().parent / "config.yaml",
            Path(__file__).parent.parent / "config.yaml",
        ]

        for path in search_paths:
            if path.exists():
                return path

        return None

    def _load(self) -> None:
        """Load configuration from YAML file."""
        if not self._config_path or not self._config_path.exists():
            raise ConfigNotFoundError(
                f"Configuration file not found: {self._config_path}"
            )

        try:
            with open(self._config_path, "r", encoding="utf-8") as f:
                self._config = yaml.safe_load(f) or {}
        except yaml.YAMLError as e:
            raise ConfigValidationError(f"Invalid YAML format: {e}")

    def _merge_defaults(self) -> None:
        """Merge default values into configuration."""
        self._config = self._deep_merge(self.DEFAULTS, self._config)

    def _deep_merge(
        self, base: Dict[str, Any], override: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Deep merge two dictionaries.

        Args:
            base: Base dictionary with default values
            override: Dictionary with override values

        Returns:
            Merged dictionary
        """
        result = base.copy()

        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value

        return result

    def _validate(self) -> None:
        """Validate required configuration keys."""
        errors: List[str] = []

        for key_path in self.REQUIRED_KEYS:
            if not self._get_nested(key_path):
                errors.append(f"Missing required configuration: {key_path}")

        # Validate specific value constraints
        if self._config.get("thresholds"):
            level_1 = self._config["thresholds"].get("alert_level_1", 0)
            level_2 = self._config["thresholds"].get("alert_level_2", 0)
            if level_1 >= level_2:
                errors.append(
                    "thresholds.alert_level_1 must be less than alert_level_2"
                )

        if self._config.get("logging"):
            valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
            level = self._config["logging"].get("level", "INFO").upper()
            if level not in valid_levels:
                errors.append(
                    f"logging.level must be one of: {', '.join(valid_levels)}"
                )

        if errors:
            raise ConfigValidationError("\n".join(errors))

    def _get_nested(self, key_path: str) -> Any:
        """
        Get nested configuration value using dot notation.

        Args:
            key_path: Dot-separated path (e.g., "telegram.bot_token")

        Returns:
            Configuration value or None if not found
        """
        keys = key_path.split(".")
        value = self._config

        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return None

        return value

    def get(self, key_path: str, default: Any = None) -> Any:
        """
        Get configuration value using dot notation.

        Args:
            key_path: Dot-separated path (e.g., "telegram.bot_token")
            default: Default value if key not found

        Returns:
            Configuration value or default
        """
        value = self._get_nested(key_path)
        return value if value is not None else default

    def __getitem__(self, key: str) -> Any:
        """Get top-level configuration section."""
        return self._config.get(key, {})

    @property
    def telegram(self) -> Dict[str, Any]:
        """Get Telegram configuration."""
        return self._config.get("telegram", {})

    @property
    def monitoring(self) -> Dict[str, Any]:
        """Get monitoring configuration."""
        return self._config.get("monitoring", {})

    @property
    def thresholds(self) -> Dict[str, Any]:
        """Get thresholds configuration."""
        return self._config.get("thresholds", {})

    @property
    def jackpot_mode(self) -> Dict[str, Any]:
        """Get jackpot mode configuration."""
        return self._config.get("jackpot_mode", {})

    @property
    def cookie_management(self) -> Dict[str, Any]:
        """Get cookie management configuration."""
        return self._config.get("cookie_management", {})

    @property
    def network(self) -> Dict[str, Any]:
        """Get network configuration."""
        return self._config.get("network", {})

    @property
    def browser(self) -> Dict[str, Any]:
        """Get browser configuration."""
        return self._config.get("browser", {})

    @property
    def remote_access(self) -> Dict[str, Any]:
        """Get remote access configuration."""
        return self._config.get("remote_access", {})

    @property
    def logging_config(self) -> Dict[str, Any]:
        """Get logging configuration."""
        return self._config.get("logging", {})

    @property
    def config_path(self) -> Optional[Path]:
        """Get the loaded configuration file path."""
        return self._config_path

    def to_dict(self) -> Dict[str, Any]:
        """Return configuration as dictionary."""
        return self._config.copy()


def load_config(config_path: Optional[Union[str, Path]] = None) -> Config:
    """
    Load configuration from file.

    Args:
        config_path: Optional path to config.yaml

    Returns:
        Config instance
    """
    return Config(config_path)
