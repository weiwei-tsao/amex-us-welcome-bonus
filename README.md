# AmEx Welcome Bonus Monitor

A Python-based monitoring tool that tracks American Express credit card welcome bonus offers and sends notifications when high-value offers are detected.

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://img.shields.io/badge/tests-398%20passed-brightgreen.svg)]()
[![Coverage](https://img.shields.io/badge/coverage-85%25-brightgreen.svg)]()
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

## Features

- **Smart Scheduling**: Time-aware monitoring with different intervals for night, morning, daytime, and evening
- **Offer Detection**: Multi-layer parsing (regex, CSS selectors, XPath) to extract bonus point values
- **Telegram Notifications**: Real-time alerts with screenshots when high-value offers are detected
- **Jackpot Mode**: Special handling for 250k+ offers with session preservation
- **Burst Mode**: Rapid re-checking when IP changes or high offers detected
- **Stealth Browsing**: Undetected Chrome driver with anti-detection measures
- **Network Rotation**: Support for multiple network interfaces and IP rotation
- **Evidence Collection**: Automatic screenshot, HTML, and cookie preservation

## Architecture

```
stealth_main.py              # Main entry point
├── modules/
│   ├── config.py            # Configuration loader
│   ├── logger.py            # Logging system
│   ├── notifier.py          # Telegram notifications
│   ├── parser.py            # Offer extraction
│   ├── browser_manager.py   # Chrome lifecycle
│   ├── cookie_manager.py    # Cookie management
│   ├── evidence_collector.py # Evidence preservation
│   ├── session_keeper.py    # Session keep-alive
│   ├── network_manager.py   # Network interface control
│   ├── scheduler.py         # Smart scheduling
│   └── exceptions.py        # Custom exceptions
└── tests/                   # Unit & integration tests
```

## Requirements

- Python 3.9+
- Google Chrome browser
- macOS (primary support) / Linux / Windows

## Installation

1. Clone the repository:

```bash
git clone https://github.com/yourusername/amex-us-welcome-bonus.git
cd amex-us-welcome-bonus
```

2. Create virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Copy and configure:

```bash
cp config.yaml.example config.yaml
# Edit config.yaml with your settings
```

## Configuration

### Telegram Setup

#### Step 1: Create a Bot and Get Token

1. Open Telegram and search for **@BotFather**
2. Send `/start` to begin
3. Send `/newbot` to create a new bot
4. Follow the prompts to set a name and username for your bot
5. BotFather will provide your **bot token** (format: `123456789:ABCdefGHI...`)
6. Copy and save this token securely

> **Tip**: If you need to reset your token later, send `/mybots` to BotFather, select your bot, then choose **API Token** → **Revoke current token**

#### Step 2: Get Your Chat ID

1. Search for **@userinfobot** on Telegram
2. Send it any message (e.g., `/start`)
3. It will reply with your **Id** (a numeric value like `5555555555`)
4. This is your `chat_id`

#### Step 3: Activate the Bot

**Important**: You must start a conversation with your bot before it can send you messages.

1. Search for your bot by its username in Telegram
2. Send `/start` to the bot
3. Now your bot can send you notifications

#### Step 4: Update Configuration

Update `config.yaml` with your credentials:

```yaml
telegram:
  bot_token: 'your_bot_token_here'
  chat_id: 'your_chat_id_here'
```

### Monitoring Settings

```yaml
monitoring:
  target_url: 'https://www.americanexpress.com/...'

  schedule:
    night: { interval: 7200 } # 2 hours (00:00-06:00)
    morning: { interval: 1800 } # 30 min (06:00-09:00)
    daytime: { interval: 3600 } # 1 hour (09:00-18:00)
    evening: { interval: 1800 } # 30 min (18:00-00:00)

thresholds:
  alert_level_1: 200000 # Normal notification
  alert_level_2: 250000 # Jackpot mode trigger
```

### Full Configuration Options

| Section      | Key                 | Description                | Default  |
| ------------ | ------------------- | -------------------------- | -------- |
| `telegram`   | `bot_token`         | Telegram bot token         | Required |
| `telegram`   | `chat_id`           | Target chat ID             | Required |
| `monitoring` | `target_url`        | AmEx page URL              | Required |
| `monitoring` | `cooldown_on_error` | Cooldown after error (sec) | 1800     |
| `monitoring` | `cooldown_on_block` | Cooldown after block (sec) | 7200     |
| `thresholds` | `alert_level_1`     | Normal alert threshold     | 200000   |
| `thresholds` | `alert_level_2`     | Jackpot threshold          | 250000   |
| `browser`    | `headless`          | Run headless mode          | false    |
| `browser`    | `use_profile`       | Use persistent profile     | true     |
| `network`    | `rotation_enabled`  | Enable IP rotation         | false    |
| `logging`    | `level`             | Log level                  | INFO     |

## Usage

### Basic Usage

```bash
# Run monitor
python stealth_main.py

# With custom config
python stealth_main.py -c /path/to/config.yaml

# Verbose mode
python stealth_main.py -v

# Single check (dry run)
python stealth_main.py --dry-run
```

### Command Line Options

| Option          | Description                                |
| --------------- | ------------------------------------------ |
| `-c, --config`  | Path to config file (default: config.yaml) |
| `-v, --verbose` | Enable verbose logging                     |
| `--dry-run`     | Run single check and exit                  |
| `-h, --help`    | Show help message                          |

### Running as Service

Using systemd (Linux):

```ini
# /etc/systemd/system/amex-monitor.service
[Unit]
Description=AmEx Welcome Bonus Monitor
After=network.target

[Service]
Type=simple
User=your_user
WorkingDirectory=/path/to/amex-us-welcome-bonus
ExecStart=/path/to/venv/bin/python stealth_main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Using launchd (macOS):

```xml
<!-- ~/Library/LaunchAgents/com.amex.monitor.plist -->
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.amex.monitor</string>
    <key>ProgramArguments</key>
    <array>
        <string>/path/to/venv/bin/python</string>
        <string>/path/to/stealth_main.py</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>WorkingDirectory</key>
    <string>/path/to/amex-us-welcome-bonus</string>
</dict>
</plist>
```

## Scheduler States

The monitor operates through these states:

| State      | Description                                |
| ---------- | ------------------------------------------ |
| `IDLE`     | Waiting for next check                     |
| `CHECKING` | Performing page check                      |
| `WAITING`  | Short wait between checks                  |
| `BURST`    | Rapid checking mode (IP change/high offer) |
| `JACKPOT`  | 250k+ detected, keeping session alive      |
| `COOLDOWN` | Recovery after error/block                 |
| `PAUSED`   | Manually paused                            |
| `STOPPED`  | Shutdown                                   |

## Development

### Setup Development Environment

```bash
# Install dev dependencies
pip install -r requirements-dev.txt

# Install pre-commit hooks
pre-commit install
```

### Running Tests

```bash
# Run all tests
pytest

# With coverage
pytest --cov=modules --cov-report=html

# Specific test file
pytest tests/test_parser.py -v

# Specific test class
pytest tests/test_scheduler.py::TestSchedulerStates -v
```

### Code Quality

```bash
# Format code
black .
isort .

# Lint
flake8

# Type check
mypy modules/
```

### Project Structure

```
amex-us-welcome-bonus/
├── stealth_main.py          # Main entry point
├── config.yaml.example      # Configuration template
├── requirements.txt         # Production dependencies
├── requirements-dev.txt     # Development dependencies
├── pyproject.toml           # Project configuration
├── .pre-commit-config.yaml  # Pre-commit hooks
├── modules/                 # Core modules
│   ├── __init__.py
│   ├── config.py
│   ├── logger.py
│   ├── exceptions.py
│   ├── notifier.py
│   ├── parser.py
│   ├── browser_manager.py
│   ├── cookie_manager.py
│   ├── evidence_collector.py
│   ├── session_keeper.py
│   ├── network_manager.py
│   └── scheduler.py
├── tests/                   # Test suite
│   ├── conftest.py
│   ├── fixtures/
│   └── test_*.py
├── data/                    # Runtime data
│   ├── screenshots/
│   └── evidence/
├── profile/                 # Chrome profile
├── logs/                    # Log files
└── docs/                    # Documentation
```

## Troubleshooting

### Common Issues

**Chrome not found**

```bash
# macOS
brew install --cask google-chrome

# Linux
sudo apt install google-chrome-stable
```

**Permission denied on profile**

```bash
# Remove stale lock files
rm -rf profile/SingletonLock profile/SingletonCookie profile/SingletonSocket
```

**Telegram not sending**

- Verify bot token and chat ID
- Ensure bot is added to chat/group
- Check network connectivity

**Page blocked/Captcha**

- Wait for cooldown period
- Consider using different network
- Reduce check frequency

### Logs

Logs are stored in `logs/monitor.log` with rotation:

```bash
# View live logs
tail -f logs/monitor.log

# Search for errors
grep ERROR logs/monitor.log
```

## License

This project is for educational and personal use only. Please respect American Express's terms of service.

## Disclaimer

This tool is provided as-is for educational purposes. The authors are not responsible for any misuse or violations of terms of service. Use responsibly and at your own risk.

## Contributing

1. Fork the repository
2. Create feature branch (`git checkout -b feature/amazing-feature`)
3. Commit changes (`git commit -m 'feat: add amazing feature'`)
4. Push to branch (`git push origin feature/amazing-feature`)
5. Open Pull Request

## Changelog

See [DEVELOPMENT_TRACKER.md](docs/DEVELOPMENT_TRACKER.md) for detailed development history.
