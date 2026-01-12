# AmEx US Welcome Bonus Monitor - Complete Project Documentation

This document provides a comprehensive overview of the **AmEx US Welcome Bonus Monitor** project, covering its architecture, design details, implementation strategies, and development history.

---

## 1. Architecture Overview

The system is built with a modular architecture, where each module focuses on a specific aspect of the monitoring process. Coordination is handled by a sophisticated state-machine-driven `Scheduler`.

### High-Level Component Interaction

```mermaid
graph TD
    Main[stealth_main.py] --> Config[Config]
    Main --> Scheduler[Scheduler]
    Main --> Browser[BrowserManager]
    Main --> Parser[OfferParser]
    Main --> Notifier[TelegramNotifier]
    Main --> Evidence[EvidenceCollector]
    Main --> Network[NetworkManager]
    Main --> Cookie[CookieManager]
    Main --> Session[SessionKeeper]

    Scheduler -- "Controls Loop" --> Main
    Browser -- "Undetected ChromeDriver" --> Amex[AmEx URL]
    Amex -- "HTML" --> Parser
    Parser -- "Offer Value" --> Main
    Main -- "If High Value" --> Notifier
    Main -- "If High Value" --> Evidence
    Main -- "If Blocked" --> Network
    
    subgraph "Anti-Detection"
        Browser
        Network
        Cookie
    end

    subgraph "Preservation"
        Evidence
        Session
    end
```

### Core Components Summary

| Component | Description | Key Features |
| :--- | :--- | :--- |
| **`stealth_main.py`** | Entry Point | Orchestrates all modules; handles startup/shutdown; coordinates the monitoring loop. |
| **`Scheduler`** | State Machine | Manages states: `IDLE`, `CHECKING`, `WAITING`, `BURST`, `JACKPOT`, `COOLDOWN`. Handles time-aware intervals. |
| **`BrowserManager`** | Stealth Control | Uses `undetected_chromedriver`; simulates human behavior (Bezier-curve mouse moves, smooth scrolling). |
| **`OfferParser`** | Layered Parsing | Multi-layer strategy: Regex → CSS → XPath → Full-text. Includes context-based validation. |
| **`TelegramNotifier`** | Alerts | Sends Telegram messages and screenshots. Handles rate limits and retries. |
| **`NetworkManager`**| IP Rotation | macOS-specific network interface switching and DNS cache flushing to bypass IP blocks. |

---

## 2. Operational Workflow & States

The monitoring process follows a well-defined cycle managed by the `Scheduler` state machine.

### The Monitoring Cycle

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> WAITING
    WAITING --> CHECKING: Interval Due
    CHECKING --> WAITING: No Offer / Normal Offer
    CHECKING --> BURST: High Offer Found
    CHECKING --> JACKPOT: Jackpot (250k+) Found
    CHECKING --> COOLDOWN: Blocked / Error
    BURST --> CHECKING: Faster Interval
    BURST --> WAITING: Timeout
    JACKPOT --> WAITING: Manual / Timeout
    COOLDOWN --> WAITING: Recovery Period
    WAITING --> [*]: Shutdown
```

### Scheduler States Description

| State | Description |
| :--- | :--- |
| `IDLE` | Waiting for next check. |
| `CHECKING` | Performing page check. |
| `WAITING` | Short wait between checks. |
| `BURST` | Rapid checking mode (triggered by IP change or high offer). |
| `JACKPOT` | 250k+ detected, keeping session alive. |
| `COOLDOWN` | Recovery after error/block. |
| `PAUSED` | Manually paused. |
| `STOPPED` | Shutdown. |

---

## 3. Module Deep Dive

### 3.1 Browser Manager (Anti-Detection)
**Responsibility**: Manage Chrome lifecycle and simulate human behavior.
- **`undetected-chromedriver`**: Bypasses many basic bot-detection scripts.
- **Human Simulation**: Non-linear mouse movements (`BezierCurve`) and smooth scrolling (`ScrollSimulator`).
- **Randomization**: Randomized User-Agents, window sizes, and wait times.
- **Profile Lock Cleanup**: Automatically removes `SingletonLock` and other stale files before startup.

### 3.2 Offer Parser (Extraction & Validation)
**Responsibility**: Extract point values and verify context.
- **Layered Strategy**: Regex → CSS Selector → XPath → Full-text search with context validation.
- **Validation**:
    - **Positive Keywords**: "welcome bonus", "earn", "membership rewards".
    - **Negative Keywords**: "spend", "refer", "purchase" (to avoid capturing spending requirements or referrals).
    - **Value Range**: Normally 50k to 400k points.

### 3.3 Network Manager (IP Rotation)
**Responsibility**: Interface management and IP rotation.
- **Interface Detection**: Detects Wi-Fi, Ethernet, Hotspot, and VPN interfaces on macOS.
- **Rotation**: Round-robin or random switching between active interfaces.
- **Cleanup**: Flushes DNS cache (`dscacheutil -flushcache`) after switching to ensure routing takes effect.

### 3.4 Evidence Collector (Data Preservation)
**Responsibility**: Store proof of high-value offers.
- **Evidence Package**: Saves screenshot, full HTML source, cookies (JSON), and metadata.
- **Cleanup**: Automatic management of old evidence to save space.

---

## 4. Technical Gotchas & Implementation Tips

| Issue | Module | Consequence | Solution |
| :--- | :--- | :--- | :--- |
| **DNS Cache Pollution** | Network Manager | IP doesn't actually switch. | Execute `dscacheutil -flushcache` after switch. |
| **SingletonLock** | Browser Manager | Chrome fails to start. | Delete lock files (`SingletonLock`, etc.) before start. |
| **Cookie Validation Risks** | Session Keeper | Session might be kicked. | Validate in the same browser using a new Tab. |
| **Parser False Positives** | Parser | Wrong numbers captured as offers. | Use context constraints (regex lookarounds) + value range filtering. |
| **Version Mismatch** | Browser Manager | Chrome fails to start. | Use `undetected-chromedriver` auto-download feature. |

---

## 5. Development Tracker & History

### Development Phases

- **Phase 1: Foundation**: Config loader, logging system. ✅
- **Phase 2: Output Layer**: Telegram notifier, evidence collector. ✅
- **Phase 3: Processing Layer**: Offer parser, cookie manager. ✅
- **Phase 4: Browser Layer**: Browser manager, session keeper. ✅
- **Phase 5: Control Layer**: Network manager, scheduler. ✅
- **Phase 6: Integration**: Main entry point and final loop orchestration. ✅

### Key Milestones
- **M1**: Config + Logging system functional.
- **M2**: Telegram notifications working.
- **M3**: Multi-layer parsing validated.
- **M4**: Stealth browser control operational.
- **M5**: Full scheduler pulse and state machine working.
- **M6**: Integrated monitor running with 85% test coverage.

### Git Norms
- **Branching**: `feature/<module>`, `fix/<issue>`, `hotfix/<issue>`.
- **Commits**: Follow logical types (`feat`, `fix`, `test`, `docs`, `refactor`).

---

## 6. How to Use & Maintenance

### Quick Start
1. Configure `config.yaml` with Telegram bot token and chat ID.
2. Ensure Google Chrome is installed.
3. Run `python stealth_main.py`.

### Troubleshooting
- **Chrome not found**: Ensure Chrome is in the standard location or path.
- **Blocked/Captcha**: Wait for the cooldown period or rotate IP manually.
- **Logs**: Check `logs/monitor.log` for detailed execution history.
