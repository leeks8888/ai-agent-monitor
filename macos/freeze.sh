#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
build="${1:?absolute build folder required}"
args=()
for f in index.html *.css *.js LICENSE markdown-it.LICENSE; do args+=(--add-data "$PWD/$f:."); done
python -m PyInstaller --clean --noconfirm --windowed --onedir --target-arch universal2 \
 --paths "$PWD" --name MonitorServer --distpath "$build/dist" --workpath "$build/tmp" --specpath "$build" \
 --osx-bundle-identifier local.aiagentmonitor.desktop "${args[@]}" macos/server.py
