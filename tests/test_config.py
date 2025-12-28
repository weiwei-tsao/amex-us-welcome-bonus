"""Tests for configuration module."""

from pathlib import Path
from typing import Any, Dict

import pytest
import yaml

from modules.config import Config, load_config
from modules.exceptions import ConfigNotFoundError, ConfigValidationError


class TestConfig:
    """Test cases for Config class."""

    def test_load_config_from_file(
        self, config_file: Path, sample_config: Dict[str, Any]
    ):
        """Test loading configuration from file."""
        config = Config(config_file)

        assert config.telegram["bot_token"] == sample_config["telegram"]["bot_token"]
        assert config.telegram["chat_id"] == sample_config["telegram"]["chat_id"]
        assert (
            config.monitoring["target_url"] == sample_config["monitoring"]["target_url"]
        )

    def test_config_not_found(self, temp_dir: Path):
        """Test error when config file not found."""
        with pytest.raises(ConfigNotFoundError):
            Config(temp_dir / "nonexistent.yaml")

    def test_invalid_yaml(self, temp_dir: Path):
        """Test error on invalid YAML."""
        invalid_yaml = temp_dir / "invalid.yaml"
        invalid_yaml.write_text("invalid: yaml: content: [")

        with pytest.raises(ConfigValidationError):
            Config(invalid_yaml)

    def test_missing_required_keys(self, temp_dir: Path):
        """Test validation error for missing required keys."""
        incomplete_config = temp_dir / "incomplete.yaml"
        incomplete_config.write_text(
            yaml.dump(
                {
                    "telegram": {"bot_token": "test"},
                    # Missing chat_id and monitoring.target_url
                }
            )
        )

        with pytest.raises(ConfigValidationError) as exc_info:
            Config(incomplete_config)

        assert "telegram.chat_id" in str(exc_info.value)
        assert "monitoring.target_url" in str(exc_info.value)

    def test_default_values_merged(
        self, config_file: Path, sample_config: Dict[str, Any]
    ):
        """Test that default values are properly merged."""
        # Create config with minimal values
        minimal_config = {
            "telegram": {
                "bot_token": "test_token",
                "chat_id": "test_chat",
            },
            "monitoring": {
                "target_url": "https://test.com",
            },
        }

        minimal_file = config_file.parent / "minimal.yaml"
        with open(minimal_file, "w") as f:
            yaml.dump(minimal_config, f)

        config = Config(minimal_file)

        # Check defaults are applied
        assert config.thresholds["alert_level_1"] == 200000
        assert config.thresholds["alert_level_2"] == 250000
        assert config.browser["headless"] is False
        assert config.logging_config["level"] == "INFO"

    def test_get_nested_value(self, config_file: Path):
        """Test getting nested configuration values."""
        config = Config(config_file)

        assert config.get("telegram.bot_token") == "test_bot_token_123"
        assert config.get("monitoring.schedule.night.interval") == 7200
        assert config.get("nonexistent.key", "default") == "default"

    def test_threshold_validation(self, temp_dir: Path):
        """Test validation of threshold values."""
        invalid_thresholds = {
            "telegram": {"bot_token": "test", "chat_id": "test"},
            "monitoring": {"target_url": "https://test.com"},
            "thresholds": {
                "alert_level_1": 300000,  # Greater than level_2
                "alert_level_2": 250000,
            },
        }

        config_path = temp_dir / "invalid_thresholds.yaml"
        with open(config_path, "w") as f:
            yaml.dump(invalid_thresholds, f)

        with pytest.raises(ConfigValidationError) as exc_info:
            Config(config_path)

        assert "alert_level_1 must be less than alert_level_2" in str(exc_info.value)

    def test_logging_level_validation(self, temp_dir: Path):
        """Test validation of logging level."""
        invalid_logging = {
            "telegram": {"bot_token": "test", "chat_id": "test"},
            "monitoring": {"target_url": "https://test.com"},
            "logging": {"level": "INVALID_LEVEL"},
        }

        config_path = temp_dir / "invalid_logging.yaml"
        with open(config_path, "w") as f:
            yaml.dump(invalid_logging, f)

        with pytest.raises(ConfigValidationError) as exc_info:
            Config(config_path)

        assert "logging.level must be one of" in str(exc_info.value)

    def test_property_accessors(self, config_file: Path):
        """Test property accessors for configuration sections."""
        config = Config(config_file)

        assert isinstance(config.telegram, dict)
        assert isinstance(config.monitoring, dict)
        assert isinstance(config.thresholds, dict)
        assert isinstance(config.jackpot_mode, dict)
        assert isinstance(config.cookie_management, dict)
        assert isinstance(config.network, dict)
        assert isinstance(config.browser, dict)
        assert isinstance(config.remote_access, dict)
        assert isinstance(config.logging_config, dict)

    def test_to_dict(self, config_file: Path, sample_config: Dict[str, Any]):
        """Test converting config to dictionary."""
        config = Config(config_file)
        config_dict = config.to_dict()

        assert isinstance(config_dict, dict)
        assert config_dict["telegram"]["bot_token"] == sample_config["telegram"]["bot_token"]

    def test_getitem(self, config_file: Path):
        """Test dictionary-style access."""
        config = Config(config_file)

        assert config["telegram"]["bot_token"] == "test_bot_token_123"
        assert config["nonexistent"] == {}

    def test_config_path_property(self, config_file: Path):
        """Test config_path property."""
        config = Config(config_file)
        assert config.config_path == config_file


class TestLoadConfig:
    """Test cases for load_config function."""

    def test_load_config_function(self, config_file: Path):
        """Test the load_config helper function."""
        config = load_config(config_file)

        assert isinstance(config, Config)
        assert config.telegram["bot_token"] == "test_bot_token_123"

    def test_load_config_with_path_string(self, config_file: Path):
        """Test load_config with string path."""
        config = load_config(str(config_file))

        assert isinstance(config, Config)


class TestConfigDefaults:
    """Test cases for default configuration values."""

    def test_default_schedule_intervals(self, config_file: Path):
        """Test default schedule intervals."""
        config = Config(config_file)

        schedule = config.monitoring["schedule"]
        assert schedule["night"]["interval"] == 7200
        assert schedule["morning"]["interval"] == 1800
        assert schedule["daytime"]["interval"] == 3600
        assert schedule["evening"]["interval"] == 1800

    def test_default_burst_mode(self, config_file: Path):
        """Test default burst mode settings."""
        config = Config(config_file)

        burst = config.monitoring["burst_mode"]
        assert burst["enabled"] is True
        assert burst["trigger"] == "ip_change"
        assert burst["check_count"] == 3
        assert burst["interval_seconds"] == 90

    def test_default_browser_settings(self, config_file: Path):
        """Test default browser settings."""
        config = Config(config_file)

        browser = config.browser
        assert browser["headless"] is False
        assert browser["use_profile"] is True
        assert [1920, 1080] in browser["window_sizes"]
