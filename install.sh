#!/usr/bin/env bash
set -euo pipefail

# Official MultiChat repository and browser sources
REPO_URL="https://github.com/nitinsingh2006/MultiChat.git"
REPO_REF="${MULTICHAT_REF:-}"
INSTALL_DIR="${MULTICHAT_DIR:-$HOME/.local/share/multichat}"
OFFICIAL_CHROME_URL="https://www.google.com/chrome/"
OFFICIAL_BREW_INSTALL_URL="https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh"

ASSUME_YES=0
DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    -y|--yes) ASSUME_YES=1 ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help)
      echo "Usage: bash install.sh [-y|--yes] [--dry-run]"
      echo "  -y, --yes   Auto-confirm installing missing dependencies"
      echo "  --dry-run   Check dependencies and print the plan without changing anything"
      exit 0
      ;;
    *)
      echo "Error: Unknown option '$arg'. Use --help for usage." >&2
      exit 1
      ;;
  esac
done

fail() {
  echo "" >&2
  echo "Error: $1" >&2
  exit 1
}

prompt_yn() {
  local message="$1"
  if [ "$ASSUME_YES" -eq 1 ]; then
    return 0
  fi
  local reply=""
  if [ -r /dev/tty ]; then
    printf "%s [y/N]: " "$message" >/dev/tty
    IFS= read -r reply </dev/tty || reply=""
  elif [ -t 0 ]; then
    printf "%s [y/N]: " "$message"
    IFS= read -r reply || reply=""
  else
    fail "Cannot prompt interactively (no TTY). Run 'bash install.sh' in a terminal, or pass --yes."
  fi
  case "$reply" in
    y|Y|yes|YES) return 0 ;;
    *) return 1 ;;
  esac
}

python_meets_min_version() {
  command -v python3 >/dev/null 2>&1 || return 1
  python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >/dev/null 2>&1
}

has_tkinter() {
  command -v python3 >/dev/null 2>&1 || return 1
  python3 -c "import tkinter" >/dev/null 2>&1
}

has_chromium_browser() {
  if [ "$OS_NAME" = "Darwin" ]; then
    for app in \
      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
      "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser" \
      "/Applications/Chromium.app/Contents/MacOS/Chromium" \
      "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"; do
      [ -x "$app" ] && return 0
    done
    return 1
  fi
  for bin in google-chrome google-chrome-stable brave-browser chromium chromium-browser microsoft-edge microsoft-edge-stable; do
    command -v "$bin" >/dev/null 2>&1 && return 0
  done
  return 1
}

detect_pkg_manager() {
  if [ "$OS_NAME" = "Darwin" ]; then
    command -v brew >/dev/null 2>&1 && echo "brew" || echo ""
    return
  fi
  if command -v apt-get >/dev/null 2>&1; then
    echo "apt"
  elif command -v dnf >/dev/null 2>&1; then
    echo "dnf"
  elif command -v pacman >/dev/null 2>&1; then
    echo "pacman"
  elif command -v zypper >/dev/null 2>&1; then
    echo "zypper"
  else
    echo ""
  fi
}

OS_NAME="$(uname -s)"
if [ "$OS_NAME" != "Linux" ] && [ "$OS_NAME" != "Darwin" ]; then
  fail "Unsupported OS '$OS_NAME'. This script supports Linux and macOS; use install.ps1 on Windows."
fi

PKG_MGR="$(detect_pkg_manager)"
SUDO=""
if [ "$OS_NAME" = "Linux" ] && [ "${EUID:-$(id -u)}" -ne 0 ]; then
  command -v sudo >/dev/null 2>&1 && SUDO="sudo"
fi

if [ "$OS_NAME" = "Linux" ] && [ -z "$PKG_MGR" ]; then
  fail "Unsupported Linux distribution (no apt-get, dnf, pacman, or zypper found). Please install git, python3 (3.9+), tkinter, and a Chromium browser manually."
fi

echo "==> MultiChat Installer ($OS_NAME${PKG_MGR:+, pkg=$PKG_MGR})"
echo "==> Checking prerequisites (nothing already installed will be modified)..."

MISSING_LABELS=()
MISSING_PKGS=()
MISSING_CASKS=()
NEED_BREW_FOR_DEPS=0
INSTALL_BREW=0
BROWSER_MANUAL=0

# 1. Git
if command -v git >/dev/null 2>&1; then
  echo "  [ok] git"
else
  echo "  [missing] git"
  MISSING_LABELS+=("git")
  MISSING_PKGS+=("git")
  NEED_BREW_FOR_DEPS=1
fi

# 2. Python 3.9+
if python_meets_min_version; then
  PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")')"
  echo "  [ok] Python $PY_VER (>= 3.9)"
else
  echo "  [missing] Python 3.9+"
  MISSING_LABELS+=("Python 3.9+")
  NEED_BREW_FOR_DEPS=1
  case "$PKG_MGR" in
    apt|dnf|zypper) MISSING_PKGS+=("python3") ;;
    pacman|brew|"") MISSING_PKGS+=("python") ;;
  esac
fi

# 3. Tkinter
if has_tkinter; then
  echo "  [ok] Tkinter"
else
  echo "  [missing] Tkinter"
  MISSING_LABELS+=("Tkinter")
  NEED_BREW_FOR_DEPS=1
  case "$PKG_MGR" in
    apt|zypper) MISSING_PKGS+=("python3-tk") ;;
    dnf) MISSING_PKGS+=("python3-tkinter") ;;
    pacman) MISSING_PKGS+=("tk") ;;
    brew|"") MISSING_PKGS+=("python-tk") ;;
  esac
fi

# 4. Chromium browser (Chrome / Brave / Chromium / Edge)
if has_chromium_browser; then
  echo "  [ok] Chromium-based browser"
else
  if [ "$OS_NAME" = "Darwin" ]; then
    echo "  [missing] Chromium-based browser (Google Chrome cask)"
    MISSING_LABELS+=("Google Chrome (via Homebrew cask)")
    MISSING_CASKS+=("google-chrome")
    NEED_BREW_FOR_DEPS=1
  elif [ "$PKG_MGR" = "apt" ]; then
    # Ubuntu 24.04 has no non-snap apt candidate for chromium; don't fail apt-get
    if command -v apt-cache >/dev/null 2>&1 && apt-cache policy chromium 2>/dev/null | grep -q "Candidate: [0-9]"; then
      echo "  [missing] Chromium-based browser"
      MISSING_LABELS+=("chromium")
      MISSING_PKGS+=("chromium")
    else
      echo "  [info] No apt candidate for chromium — install official Google Chrome from $OFFICIAL_CHROME_URL"
      BROWSER_MANUAL=1
    fi
  else
    echo "  [missing] Chromium-based browser"
    MISSING_LABELS+=("chromium")
    MISSING_PKGS+=("chromium")
  fi
fi

# macOS Homebrew if missing and needed
if [ "$OS_NAME" = "Darwin" ] && [ "$NEED_BREW_FOR_DEPS" -eq 1 ] && [ -z "$PKG_MGR" ]; then
  echo "  [missing] Homebrew (needed to install missing macOS dependencies)"
  MISSING_LABELS+=("Homebrew (official: https://brew.sh)")
  INSTALL_BREW=1
fi

echo ""
if [ "${#MISSING_LABELS[@]}" -eq 0 ]; then
  echo "==> All installable dependencies are already present."
else
  echo "==> The following missing items will be installed:"
  for item in "${MISSING_LABELS[@]}"; do
    echo "    - $item"
  done
  echo ""
  echo "Repository will be cloned/updated at: $INSTALL_DIR"
fi

if [ "$DRY_RUN" -eq 1 ]; then
  echo "==> Dry run complete. No changes were made."
  exit 0
fi

if [ "${#MISSING_LABELS[@]}" -gt 0 ]; then
  if ! prompt_yn "Proceed with installing the missing items above?"; then
    echo "Cancelled by user. Nothing was changed."
    exit 0
  fi
fi

if [ "$INSTALL_BREW" -eq 1 ]; then
  command -v curl >/dev/null 2>&1 || fail "curl is required to install Homebrew. See https://brew.sh."
  echo "==> Installing Homebrew..."
  /bin/bash -c "$(curl -fsSL "$OFFICIAL_BREW_INSTALL_URL")" || fail "Homebrew installation failed."
  if [ -x "/opt/homebrew/bin/brew" ]; then
    eval "$(/opt/homebrew/bin/brew shellenv)"
  elif [ -x "/usr/local/bin/brew" ]; then
    eval "$(/usr/local/bin/brew shellenv)"
  fi
  PKG_MGR="$(detect_pkg_manager)"
  [ -n "$PKG_MGR" ] || fail "Homebrew installed but 'brew' not in PATH. Restart terminal and re-run."
fi

if [ "${#MISSING_PKGS[@]}" -gt 0 ]; then
  [ -n "$PKG_MGR" ] || fail "No supported package manager found. Install manually: ${MISSING_PKGS[*]}"
  if [ "$OS_NAME" = "Linux" ] && [ "${EUID:-$(id -u)}" -ne 0 ] && [ -z "$SUDO" ]; then
    fail "Installing system packages requires root or sudo. Install manually: ${MISSING_PKGS[*]}"
  fi
  echo "==> Installing system packages via $PKG_MGR: ${MISSING_PKGS[*]}"
  case "$PKG_MGR" in
    apt)
      $SUDO apt-get update -y || fail "apt-get update failed."
      $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y "${MISSING_PKGS[@]}" || fail "apt-get install failed."
      ;;
    dnf)
      $SUDO dnf install -y "${MISSING_PKGS[@]}" || fail "dnf install failed."
      ;;
    pacman)
      $SUDO pacman -Sy --noconfirm --needed "${MISSING_PKGS[@]}" || fail "pacman install failed."
      ;;
    zypper)
      $SUDO zypper --non-interactive install "${MISSING_PKGS[@]}" || fail "zypper install failed."
      ;;
    brew)
      brew install "${MISSING_PKGS[@]}" || fail "brew install failed."
      ;;
  esac
fi

if [ "${#MISSING_CASKS[@]}" -gt 0 ] && [ "$PKG_MGR" = "brew" ]; then
  echo "==> Installing macOS cask apps via brew: ${MISSING_CASKS[*]}"
  brew install --cask "${MISSING_CASKS[@]}" || fail "brew install --cask failed."
fi

command -v git >/dev/null 2>&1 || fail "git is still not available after installation."
python_meets_min_version || fail "Python 3.9+ is still not available after installation."
has_tkinter || fail "Tkinter is still not available after installation."

echo "==> Preparing repository at $INSTALL_DIR..."
mkdir -p "$(dirname "$INSTALL_DIR")"
if [ -d "$INSTALL_DIR/.git" ]; then
  echo "    Existing repo found; checking for updates..."
  if git -C "$INSTALL_DIR" diff --quiet && git -C "$INSTALL_DIR" diff --cached --quiet; then
    git -C "$INSTALL_DIR" pull --ff-only || fail "git pull failed in $INSTALL_DIR."
  else
    echo "    Note: Local changes detected in $INSTALL_DIR; skipping git pull."
  fi
elif [ -e "$INSTALL_DIR" ]; then
  fail "$INSTALL_DIR exists but is not a git repository. Move/remove it or set MULTICHAT_DIR."
else
  if [ -n "$REPO_REF" ]; then
    git clone --branch "$REPO_REF" --single-branch "$REPO_URL" "$INSTALL_DIR" || fail "Failed to clone $REPO_URL ($REPO_REF)."
  else
    git clone "$REPO_URL" "$INSTALL_DIR" || fail "Failed to clone $REPO_URL."
  fi
fi

echo "==> Running setup.sh..."
(cd "$INSTALL_DIR" && bash setup.sh) || fail "setup.sh failed."

if [ "$BROWSER_MANUAL" -eq 1 ]; then
  echo ""
  echo "Note: No Chromium browser was auto-installed. Download Google Chrome from:"
  echo "  $OFFICIAL_CHROME_URL"
fi

echo ""
echo "All set! Launch MultiChat anytime with:"
echo "  \"$INSTALL_DIR/run.sh\""
if [ "$OS_NAME" = "Linux" ]; then
  echo "  (or double-click 'MultiChat' on your Desktop)"
elif [ "$OS_NAME" = "Darwin" ]; then
  echo "  (or double-click 'MultiChat' on your Desktop / ~/Applications)"
fi
