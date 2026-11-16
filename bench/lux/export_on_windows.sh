#!/usr/bin/env bash
# Phase 0 throwaway (UC-02): run ExportForLux on Windows with the installed SH3D's Java.
# Java 3D needs a desktop (no headless mode) and, under WSL, X11 libraries we do not install.
#   bench/lux/export_on_windows.sh golden/scenes/SweetHome3DExample7.sh3d out/lux/example7
set -euo pipefail
scene=$1
dest=$2
sh3d="/mnt/c/Program Files/Sweet Home 3D"
tmp=$(wslpath "$(cmd.exe /c 'echo %TEMP%' 2>/dev/null | tr -d '\r')")/sunroom-bench/lux/$(basename "$dest")
rm -rf "$tmp" && mkdir -p "$tmp/classes" "$tmp/out"
cp "$scene" "$tmp/scene.sh3d"
"$HOME/.local/opt/jdk-11.0.33+10/bin/javac" --release 11 -d "$tmp/classes" \
  -cp "$sh3d/lib/SweetHome3D.jar:$(ls "$sh3d"/lib/java3d-1.6/*.jar | tr '\n' ':')" \
  "$(dirname "$0")/ExportForLux.java"
"$sh3d/runtime/bin/javaw.exe" -Xmx8g \
  -Djava.library.path="$(wslpath -w "$sh3d/lib/java3d-1.6")" -Djogamp.gluegen.UseTempJarCache=false \
  -cp "$(wslpath -w "$sh3d/lib")\\*;$(wslpath -w "$sh3d/lib/java3d-1.6")\\*;$(wslpath -w "$tmp/classes")" \
  ExportForLux "$(wslpath -w "$tmp/scene.sh3d")" "$(wslpath -w "$tmp/out")"
mkdir -p "$dest" && cp -r "$tmp/out/." "$dest/"
echo "exported to $dest: $(ls "$dest" | wc -l) files"
