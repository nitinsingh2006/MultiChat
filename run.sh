#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is not installed. Please install Python 3.9+ and try again." >&2
  exit 1
fi

if ! python3 -c "import tkinter" >/dev/null 2>&1; then
  echo "Error: Python Tkinter is missing." >&2
  echo "On Ubuntu/Debian: sudo apt install python3-tk" >&2
  echo "On Fedora:        sudo dnf install python3-tkinter" >&2
  echo "On Arch:          sudo pacman -S tk" >&2
  exit 1
fi

exec python3 "$SCRIPT_DIR/launcher.py" "$@"
