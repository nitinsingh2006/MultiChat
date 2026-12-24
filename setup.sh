#!/usr/bin/env bash
set -euo pipefail

APP_NAME="MultiChat"
APP_SLUG="multichat"
WM_CLASS="Multichat"
REPO_URL="https://github.com/nitinsingh2006/MultiChat.git"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Clone-first enforcement
if [[ ! -f "$SCRIPT_DIR/launcher.py" || ! -f "$SCRIPT_DIR/core.py" || ! -d "$SCRIPT_DIR/.git" ]]; then
  echo "Error: Please clone the repository first and run setup.sh from inside it:" >&2
  echo "  git clone $REPO_URL && cd MultiChat && bash setup.sh" >&2
  exit 1
fi

# Verify Python 3 & Tkinter
if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required (Python 3.9+)." >&2
  exit 1
fi

if ! python3 -c "import tkinter" >/dev/null 2>&1; then
  echo "Error: Python Tkinter is not installed." >&2
  echo "  Ubuntu/Debian: sudo apt install python3-tk" >&2
  echo "  Fedora:        sudo dnf install python3-tkinter" >&2
  echo "  Arch:          sudo pacman -S tk" >&2
  echo "  macOS:         brew install python-tk" >&2
  exit 1
fi

chmod +x "$SCRIPT_DIR/run.sh" "$SCRIPT_DIR/launcher.py"

OS_NAME="$(uname -s)"

if [[ "$OS_NAME" == "Linux" ]]; then
  ICON_DIR="$HOME/.local/share/icons"
  APPS_DIR="$HOME/.local/share/applications"
  DESKTOP_DIR="$HOME/Desktop"

  mkdir -p "$ICON_DIR" "$APPS_DIR"
  cp "$SCRIPT_DIR/assets/icon.png" "$ICON_DIR/$APP_SLUG.png"

  DESKTOP_ENTRY="[Desktop Entry]
Version=1.0
Type=Application
Name=$APP_NAME
Comment=Manage isolated Claude.ai and ChatGPT.com accounts side-by-side
Exec=\"$SCRIPT_DIR/run.sh\"
Path=$SCRIPT_DIR
Icon=$ICON_DIR/$APP_SLUG.png
Terminal=false
Categories=Utility;Network;
StartupNotify=true
StartupWMClass=$WM_CLASS
"

  printf '%s' "$DESKTOP_ENTRY" > "$APPS_DIR/$APP_SLUG.desktop"
  chmod +x "$APPS_DIR/$APP_SLUG.desktop"

  if [[ -d "$DESKTOP_DIR" ]]; then
    DESKTOP_FILE="$DESKTOP_DIR/$APP_NAME.desktop"
    printf '%s' "$DESKTOP_ENTRY" > "$DESKTOP_FILE"
    chmod +x "$DESKTOP_FILE"
    if command -v gio >/dev/null 2>&1; then
      gio set "$DESKTOP_FILE" metadata::trusted true >/dev/null 2>&1 || true
    fi
  fi

  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
  fi

  echo "Installed Linux desktop shortcut and icon for $APP_NAME."

elif [[ "$OS_NAME" == "Darwin" ]]; then
  APPS_DIR="$HOME/Applications"
  APP_BUNDLE="$APPS_DIR/$APP_NAME.app"
  CONTENTS_DIR="$APP_BUNDLE/Contents"
  MACOS_DIR="$CONTENTS_DIR/MacOS"
  RESOURCES_DIR="$CONTENTS_DIR/Resources"

  rm -rf "$APP_BUNDLE"
  mkdir -p "$MACOS_DIR" "$RESOURCES_DIR"

  # Generate .icns via sips + iconutil if available
  if command -v sips >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1; then
    TMP_ICONSET="$(mktemp -d)/$APP_NAME.iconset"
    mkdir -p "$TMP_ICONSET"
    for size in 16 32 128 256 512; do
      sips -z "$size" "$size" "$SCRIPT_DIR/assets/icon.png" --out "$TMP_ICONSET/icon_${size}x${size}.png" >/dev/null 2>&1
      double=$((size * 2))
      if [[ "$double" -le 512 ]]; then
        sips -z "$double" "$double" "$SCRIPT_DIR/assets/icon.png" --out "$TMP_ICONSET/icon_${size}x${size}@2x.png" >/dev/null 2>&1
      fi
    done
    cp "$SCRIPT_DIR/assets/icon.png" "$TMP_ICONSET/icon_512x512@2x.png"
    iconutil -c icns "$TMP_ICONSET" -o "$RESOURCES_DIR/icon.icns" >/dev/null 2>&1 || true
    rm -rf "$(dirname "$TMP_ICONSET")"
  fi

  cat > "$CONTENTS_DIR/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>
  <string>$APP_NAME</string>
  <key>CFBundleDisplayName</key>
  <string>$APP_NAME</string>
  <key>CFBundleIdentifier</key>
  <string>com.multichat.launcher</string>
  <key>CFBundleVersion</key>
  <string>1.0.0</string>
  <key>CFBundleExecutable</key>
  <string>$APP_NAME</string>
  <key>CFBundleIconFile</key>
  <string>icon</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>NSHighResolutionCapable</key>
  <true/>
</dict>
</plist>
EOF

  cat > "$MACOS_DIR/$APP_NAME" <<EOF
#!/usr/bin/env bash
exec "$SCRIPT_DIR/run.sh"
EOF
  chmod +x "$MACOS_DIR/$APP_NAME"

  if [[ -d "$HOME/Desktop" ]]; then
    ln -sfn "$APP_BUNDLE" "$HOME/Desktop/$APP_NAME.app"
  fi

  echo "Installed macOS app bundle at $APP_BUNDLE (symlinked to Desktop)."
else
  echo "Warning: Unsupported OS '$OS_NAME' for shortcut creation. Use ./run.sh directly." >&2
fi

echo "Running unit tests..."
(cd "$SCRIPT_DIR" && python3 -m unittest discover -s tests -v)

echo ""
echo "Setup complete! Launch $APP_NAME from your Desktop or run:"
echo "  \"$SCRIPT_DIR/run.sh\""
