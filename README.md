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

<p align="center">
  A lightweight, zero-dependency desktop launcher for managing multiple isolated <strong>Claude.ai</strong> and <strong>ChatGPT.com</strong> accounts side-by-side without logging in and out. Each profile opens in its own app-style Chromium window backed by a separate local directory under <code>~/.multichat-profiles/</code>.
</p>

<p align="center">
  <img src="assets/screenshot.png" alt="MultiChat launcher window" width="760">
</p>
<p align="center">
  <img src="assets/demo.gif" alt="MultiChat quick demo" width="760">
</p>

---

## Quick Start

### 1. Linux
```bash
curl -fsSL https://raw.githubusercontent.com/nitinsingh2006/MultiChat/main/install.sh | bash
```
([view `install.sh`](install.sh))

### 2. macOS
```bash
curl -fsSL https://raw.githubusercontent.com/nitinsingh2006/MultiChat/main/install.sh | bash
```
([view `install.sh`](install.sh))

### 3. Windows (PowerShell)
```powershell
irm https://raw.githubusercontent.com/nitinsingh2006/MultiChat/main/install.ps1 | iex
```
([view `install.ps1`](install.ps1))

<details>
<summary>Manual clone + setup</summary>

- **Linux / macOS:** `git clone https://github.com/nitinsingh2006/MultiChat.git && cd MultiChat && bash setup.sh && ./run.sh`
- **Windows (PowerShell):** `git clone https://github.com/nitinsingh2006/MultiChat.git; cd MultiChat; .\setup.ps1; .\run.bat`

</details>

> **Disclaimer:** *Unofficial tool, not affiliated with Anthropic or OpenAI. Intended for separate legitimate accounts (personal, college, project) — do not use for quota pooling, sharing, or bypassing rate limits.*

---

## Features

- **Isolated Sessions:** Open **Claude.ai** (`https://claude.ai`) and **ChatGPT.com** (`https://chatgpt.com`) in standalone `--app=` windows with separate `--user-data-dir` profile directories under `~/.multichat-profiles/`.
- **Zero External Dependencies:** Pure Python 3.9+ standard library (`tkinter`, `json`, `subprocess`, `pathlib`, `shutil`, `dataclasses`, `tempfile`, `unittest`).
- **Auto Browser Detection:** Detects **Google Chrome**, **Brave**, **Chromium**, and **Microsoft Edge** in priority order, with a manual executable picker fallback if none is found.
- **Profile Management:** Create/sync `1–20` profiles, edit custom labels (saved atomically via temp file + `os.replace` to `config.json`), and see live `● Running` / `○ Stopped` status indicators.
- **Safe Maintenance Controls:** Graceful `Stop` / `Stop All`, `Clear Cache` (deletes only browser cache directories while keeping cookies/logins intact), and confirmation-gated single-profile `Reset`.
- **Reliability & Warnings:** Automatic stale `SingletonLock` / `SingletonSocket` / `SingletonCookie` cleanup before relaunch, Linux Wayland X11 fallback flag when `DISPLAY` is set, exit prompt if profiles are running, and a RAM warning above 4 concurrent profiles.
- **Local Prompt Scratchpad:** Built-in `Notes` dialog stored locally at `~/.multichat-profiles/scratchpad.txt` for copying prompts or context across profiles.

> **Transparency:** MultiChat only isolates local browser profiles. Cloud-stored chats on Claude.ai and ChatGPT.com remain strictly separate per account.

---

## Requirements

- **Python 3.9+** with **Tkinter**
  - Linux (Ubuntu/Debian): `sudo apt install python3-tk`
  - Linux (Fedora): `sudo dnf install python3-tkinter`
  - Linux (Arch): `sudo pacman -S tk`
  - macOS: `brew install python-tk` (or the python.org installer)
  - Windows: official Python installer (enable **tcl/tk and IDLE**)
- A Chromium-based browser: **Google Chrome**, **Brave**, **Chromium**, or **Microsoft Edge**.

---

## Testing Status

**Tested on Linux (Ubuntu). Real-device testing on Windows and macOS is still pending.**

Unit tests run automatically on Ubuntu via GitHub Actions across Python `3.11` and `3.12`. If you test on Windows or macOS, please report your results in an issue or PR — see [CONTRIBUTING.md](CONTRIBUTING.md).

---

## How to Use

1. Launch **MultiChat** from your Desktop shortcut (or run `./run.sh` / `.\run.bat`).
2. Set the profile count (`1–20`) and click **Sync**.
3. Rename profiles to keep accounts clear (e.g., `Personal`, `College`, `Project A`).
4. Click **Claude** or **ChatGPT** to open an isolated window and sign in once.
5. Use **Stop** (or **Stop All**) to close windows cleanly so sessions flush to disk.

---

## Tips

- **RAM Usage:** Each running profile opens its own browser process. Stop unused profiles on lower-RAM systems.
- **Cache Cleanup:** Click **Clear Cache** on a stopped profile to free disk space without losing logins.
- **Credentials:** MultiChat never stores passwords, tokens, or API keys in `config.json` or the repository.

---

## Troubleshooting

- **"No browser detected" in the header:** MultiChat auto-detects **Google Chrome**, **Brave**, **Chromium**, and **Microsoft Edge**. If none is found in standard locations or on `PATH`, click **Select Browser** in the header (or follow the launch prompt) to pick a Chromium-based executable manually.
- **Tkinter is missing (`ModuleNotFoundError: No module named 'tkinter'`):** Install your OS Tkinter package before running `setup.sh` / `run.sh` (Ubuntu/Debian: `sudo apt install python3-tk`, Fedora: `sudo dnf install python3-tkinter`, Arch: `sudo pacman -S tk`, macOS: `brew install python-tk`; on Windows, re-run the Python installer with **tcl/tk and IDLE** enabled).
- **Profile won't reopen after a crash:** MultiChat automatically deletes leftover `SingletonLock`, `SingletonSocket`, and `SingletonCookie` files before relaunching a stopped profile. Make sure the profile shows `○ Stopped` before clicking **Claude** or **ChatGPT** again.
- **Clear Cache / Reset buttons are disabled:** Both actions are disabled while a profile is running (`● Running`). Click **Stop** first so the browser flushes sessions cleanly, then run **Clear Cache** or **Reset**.
- **Wayland window freezes or input lag (Linux):** On Wayland sessions where `DISPLAY` is set, MultiChat automatically passes `--ozone-platform=x11` to avoid known Chromium app-mode freeze issues.
- **`setup.sh` / `setup.ps1` asks to clone first:** Both scripts verify that `launcher.py`, `core.py`, and `.git/` exist in the script directory; clone the repository instead of downloading a single script file.

---

## Contributing

Contributions, bug reports, and Windows/macOS testing notes are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a PR.

## License

[MIT](LICENSE)

---

<p align="center">
  If MultiChat saves you from constant login/logout switching, consider giving it a ⭐ on GitHub!
</p>
