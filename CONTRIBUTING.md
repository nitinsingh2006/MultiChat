# Contributing to MultiChat

Thanks for helping improve **MultiChat**! Contributions, bug fixes, documentation improvements, and real-device test reports on **Windows** and **macOS** are especially welcome.

---

## Core Guidelines

1. **Zero external dependencies:** MultiChat uses **Python 3.9+ standard library and `tkinter` only**. Do not add `pip` packages, `requirements.txt`, or third-party runtimes.
2. **Responsible use / no quota pooling:** MultiChat is strictly a local browser-profile launcher for separate legitimate accounts (personal, college, project, team). PRs or features intended for quota pooling, account sharing, credential harvesting, automated login, or bypassing Anthropic/OpenAI rate limits will not be accepted.
3. **Privacy first:** Never store passwords, tokens, or API keys in `config.json`, logs, tests, or commits. Keep personal paths and emails out of pull requests.
4. **Honest platform claims:** MultiChat is currently tested on Linux (Ubuntu). Only claim support or fixes for Windows/macOS behaviors you have actually verified.

---

## Local Setup

1. Fork and clone the repository:
   ```bash
   git clone https://github.com/nitinsingh2006/MultiChat.git
   cd MultiChat
   ```
2. Create a feature branch:
   ```bash
   git checkout -b fix/your-short-topic
   ```
3. Run the launcher locally:
   ```bash
   ./run.sh
   ```
   On Windows (PowerShell):
   ```powershell
   .\run.bat
   ```

---

## Verification Checks Before Opening a PR

Run these checks from the repository root:

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile core.py launcher.py
bash -n setup.sh run.sh
```

Make sure:
- All unit tests pass.
- New backend behavior in `core.py` includes unit tests in `tests/test_core.py`.
- No leftover temp files or local profile files (`config.json`, `scratchpad.txt`, `.multichat-profiles/`) are staged.

---

## Pull Request Guidelines

- Keep PRs small, focused, and easy to review.
- Briefly explain **what** changed, **why**, and **which OS/browser** you tested on.
- Do not mix unrelated formatting changes with functional fixes.
- Update `README.md` only if user-facing behavior or requirements change.

---

## Bug Report Template

Copy this template when opening a GitHub Issue:

```markdown
### Environment
- **OS & version:** (e.g., Ubuntu 24.04, Windows 11, macOS 15)
- **Python version:** (e.g., `python3 --version`)
- **Browser:** (Chrome / Brave / Chromium / Edge + version)
- **Display server (Linux only):** (X11 / Wayland)

### What happened?
A clear description of the bug.

### Steps to reproduce
1. ...
2. ...
3. ...

### Expected behavior
What you expected to happen.

### Error output / logs (if any)
Paste relevant terminal output here (remove any personal paths or emails).
```
