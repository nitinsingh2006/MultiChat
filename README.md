<p align="center">
  <img src="assets/icon.png" alt="MultiChat logo" width="96" height="96">
</p>

<h1 align="center">MultiChat</h1>

<p align="center">
  <a href="https://github.com/nitinsingh2006/MultiChat/actions/workflows/tests.yml"><img src="https://github.com/nitinsingh2006/MultiChat/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="#requirements"><img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-blue" alt="Platform"></a>
  <a href="#requirements"><img src="https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white" alt="Python"></a>
  <a href="#features"><img src="https://img.shields.io/badge/dependencies-zero%20pip-brightgreen" alt="Zero Dependencies"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-yellow.svg" alt="License: MIT"></a>
</p>

A lightweight, cross-platform desktop launcher for running multiple isolated **Claude.ai** and **ChatGPT.com** accounts side-by-side without logging in and out. Each profile opens in its own clean app-style Chromium window with a separate local session directory under `~/.multichat-profiles/`.

---

## Features

- **Isolated Sessions:** Stay permanently signed into separate Personal, College, Project, or Team accounts for both **Claude.ai** and **ChatGPT.com**.
- **Zero External Dependencies:** Built with Python 3.9+ standard library (`tkinter`, `json`, `subprocess`, `pathlib`, `shutil`, `dataclasses`, `unittest`).
- **Auto Browser Detection:** Finds **Google Chrome**, **Brave**, **Chromium**, or **Microsoft Edge** automatically (with a manual file picker fallback).
- **Custom Profile Labels:** Create 1–20 profiles and rename them anytime (saved atomically to `config.json`).
- **Clean Controls:** Launch `Claude` or `ChatGPT`, graceful `Stop` / `Stop All`, `Clear Cache` (keeps logins intact), and confirmation-gated `Reset` (only affects that single profile).
- **Safety & Reliability:** Automatic stale `Singleton*` lock cleanup, exit protection when profiles are running, and a RAM warning above 4 concurrent profiles.
- **Local Prompt Scratchpad:** Built-in `Notes` panel for quickly copying context or prompts across profiles (stored locally only).

> **Transparency:** MultiChat only isolates local browser profiles. Cloud-stored chats on Claude.ai and ChatGPT.com remain strictly separate per account.

---

## Requirements

- **Python 3.9+** with **Tkinter**
  - Linux (Ubuntu/Debian): `sudo apt install python3-tk`
  - Linux (Fedora): `sudo dnf install python3-tkinter`
  - Linux (Arch): `sudo pacman -S tk`
  - macOS: `brew install python-tk` (or the python.org installer)
  - Windows: official Python installer (enable **tcl/tk and IDLE**)
- At least one Chromium-based browser: **Google Chrome**, **Brave**, **Chromium**, or **Microsoft Edge**.

---

## Quick Start (One-Command Clone + Setup + Run)

### Linux
```bash
git clone https://github.com/nitinsingh2006/MultiChat.git && cd MultiChat && bash setup.sh && ./run.sh
```

### macOS
```bash
git clone https://github.com/nitinsingh2006/MultiChat.git && cd MultiChat && bash setup.sh && ./run.sh
```

### Windows (PowerShell)
```powershell
git clone https://github.com/nitinsingh2006/MultiChat.git; cd MultiChat; .\setup.ps1; .\run.bat
```

---

## How to Use

1. Launch **MultiChat** from your Desktop shortcut (or run `./run.sh` / `.\run.bat`).
2. Set the number of profiles (`1–20`) and click **Sync**.
3. Give each profile a clear label (e.g., `Personal`, `College`, `Project A`).
4. Click **Claude** or **ChatGPT** to open that profile's isolated window and sign in once.
5. Use **Stop** (or **Stop All**) to close windows cleanly so sessions flush to disk.

---

## Tips

- **RAM Usage:** Each running browser profile uses its own memory. Keep unused profiles stopped when working on lower-RAM machines.
- **Clear Cache Safely:** Click **Clear Cache** on a stopped profile to free disk space without losing your logins.
- **Responsible Use:** Use MultiChat legitimately for your own accounts (personal, college, work, or team) in accordance with **Anthropic** and **OpenAI** Terms of Service.
- **Credentials:** MultiChat never stores passwords, tokens, or API keys in `config.json` or the repository.

---

## License

[MIT](LICENSE)
