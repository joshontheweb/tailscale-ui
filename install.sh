#!/bin/bash
# Build Tailscale Menu, put it in ~/Applications, and have it start at login.
# Run again after changing TailscaleMenu.swift or tailscale.10s.py.
#   ./install.sh            build, install, (re)start
#   ./install.sh uninstall  stop it and remove the app and its login entry
set -euo pipefail
cd "$(dirname "$0")"

NAME="Tailscale Menu"
ID="local.tailscale-menu"
APP="$HOME/Applications/$NAME.app"
AGENT="$HOME/Library/LaunchAgents/$ID.plist"

launchctl bootout "gui/$UID/$ID" 2>/dev/null || true
if [ "${1:-}" = uninstall ]; then
    rm -rf "$APP" "$AGENT"
    echo "Removed $APP and its login entry."
    exit 0
fi

BUILD="$(mktemp -d)/$NAME.app"
mkdir -p "$BUILD/Contents/MacOS" "$BUILD/Contents/Resources"
swiftc -O -swift-version 5 -o "$BUILD/Contents/MacOS/TailscaleMenu" TailscaleMenu.swift
cp tailscale.10s.py "$BUILD/Contents/Resources/"
cat > "$BUILD/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
    <key>CFBundleIdentifier</key><string>$ID</string>
    <key>CFBundleName</key><string>$NAME</string>
    <key>CFBundleExecutable</key><string>TailscaleMenu</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleShortVersionString</key><string>1.0</string>
    <key>LSMinimumSystemVersion</key><string>14.0</string>
    <key>LSUIElement</key><true/>
</dict></plist>
EOF
codesign --force --sign - "$BUILD" 2>/dev/null

mkdir -p "$HOME/Applications" "$HOME/Library/LaunchAgents"
rm -rf "$APP"
mv "$BUILD" "$APP"

# Started at login by launchd, and now.
cat > "$AGENT" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
    <key>Label</key><string>$ID</string>
    <key>ProgramArguments</key><array><string>$APP/Contents/MacOS/TailscaleMenu</string></array>
    <key>RunAtLoad</key><true/>
    <key>ProcessType</key><string>Interactive</string>
</dict></plist>
EOF
launchctl bootstrap "gui/$UID" "$AGENT"
echo "Installed $APP and started it."
