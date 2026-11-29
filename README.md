# X-Growth Studio

[![Release](https://img.shields.io/github/v/release/alqnOffical/x-growth-studio?color=1d9bf0&label=Release)](https://github.com/alqnOffical/x-growth-studio/releases)
[![Python Version](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

An automated creator growth toolkit and management studio for 𝕏 (formerly Twitter), powered by dual-mode reasoning (Local Heuristic Engine & Large Language Model APIs) and Playwright CDP browser automation.

---

## Downloads & Releases

- **Recommended: Run from Source (Most Transparent & Auditable)**:
  ```bash
  git clone https://github.com/alqnOffical/x-growth-studio.git
  cd x-growth-studio
  pip install -r requirements.txt
  python app.py
  ```
- **Windows Portable Release**: Download the automated release bundle and verification checksums directly from [GitHub Releases](https://github.com/alqnOffical/x-growth-studio/releases). Unzip and run `Launch-Studio.bat`.
- **Python Package (Pip)**:
  ```bash
  pip install git+https://github.com/alqnOffical/x-growth-studio.git
  ```

---

## Security & Architecture

For detailed threat modeling, local-only CDP automation guarantees, and safe usage guidelines, read our [Security Policy (SECURITY.md)](SECURITY.md).
- **Zero Remote Account Transmission**: Browser control executes strictly via local CDP (`127.0.0.1`). Cookies and login credentials never leave your local machine.
- **Master Password**: Always configure a strong `MASTER_PASSWORD` in `.env` before production use to safeguard your local encrypted API vault.

---

## Features

- **Timeline Interaction**: Context-aware replies based on post semantics and peer commentary consensus.
- **Original Content Publisher**: Auto-generation, queue management, and human-like typing simulation.
- **Profile Comment Engagement**: Automated scanning and replying to comments under your original posts.
- **Notification Responder**: Smart mention processing with deduplication protection.
- **Automated Scheduler**: Daily time and interval task execution with conflict-prevention locks.
- **Security & Multi-Provider Vault**: AES-256 encrypted storage for API keys (DeepSeek, OpenAI, Qwen, SiliconFlow, etc.).
- **Interactive Onboarding Guide**: Built-in visual walkthrough for first-time setup and navigation.

---

## Quick Start

### 1. Requirements

- Python 3.10+
- AdsPower Browser (with Local API enabled)

### 2. Installation

```bash
git clone https://github.com/alqnOffical/x-growth-studio.git
cd x-growth-studio
pip install -r requirements.txt
playwright install chromium
```

### 3. Configuration

Copy `.env.example` to `.env` and fill in your settings:

```bash
cp .env.example .env
```

Configuration parameters:
- `ADSPOWER_API_BASE`: Address of AdsPower local API (default: `http://127.0.0.1:50325`)
- `ADSPOWER_PROFILE_ID`: Your browser profile ID
- `X_SELF_HANDLE`: Your handle on 𝕏 (e.g. `@YourAccount`)
- `MASTER_PASSWORD`: Console master password (default: `admin123`)

### 4. Running the Studio

**Web Console Mode**:
```bash
python app.py
```
Open `http://127.0.0.1:8765` in your browser.

**Desktop Controller Mode**:
```bash
python launcher.py
```

---

## Architecture

```
x-growth-studio/
├── core/
│   ├── config.py             # Environment configurations
│   ├── db.py                 # SQLite storage layer
│   ├── security.py           # AES-256 / PBKDF2 encryption
│   ├── thinker.py            # Dual reasoning engine (Local + LLM)
│   ├── worker.py             # Timeline reply worker
│   ├── post_worker.py        # Post publishing worker
│   ├── profile_worker.py     # Profile comments worker
│   ├── notification_worker.py# Mentions & notifications worker
│   ├── schedule_manager.py   # Multi-task scheduler & mutex
│   └── limitation_detector.py# Account rate-limit detector
├── ui/
│   ├── index.html            # Web interface (𝕏 dark aesthetic)
│   └── assets/               # Icons & graphic resources
├── app.py                    # HTTP API server & web entry
├── launcher.py               # Tkinter dark desktop controller
├── requirements.txt          # Python dependencies
└── .env.example              # Environment template
```

---

## Disclaimer

This software is developed strictly for research, educational, and personal account management purposes. Users are responsible for complying with the terms of service of any third-party platforms.
