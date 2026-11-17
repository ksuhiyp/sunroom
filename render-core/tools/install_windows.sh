#!/usr/bin/env bash
# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
#
# Install the Sunroom renderer on Windows from WSL (no admin rights, nothing system-wide): Python 3.13 embeddable,
# the wheels of requirements-windows.txt, the sunroom_render package with its config, and sunroom-render.cmd, all
# under one folder; then one tiny GPU render compiles and caches LuxCore's GPU kernels (about 2 min on a new PC).
#
#   render-core/tools/install_windows.sh [--luxcore VERSION] [--target DIR] [--no-prewarm]
#
#   --luxcore VERSION  pyluxcore version, replaces the pin in requirements-windows.txt (default 2.10.1)
#   --target DIR       install folder: a Windows path, %LOCALAPPDATA%\... or a WSL path on a Windows drive
#                      (default %LOCALAPPDATA%\Sunroom\renderer)
#   --no-prewarm       skip the GPU kernel pre-warm
#
# Result: DIR\sunroom-render.cmd (the plugin's renderer command) and DIR\python\python.exe. The Windows path of
# python.exe is the only line on stdout; progress goes to stderr.
#
# The install is built next to the target (DIR.new) and moved into place only after it passed its smoke tests, so a
# failed run leaves a previous install as it was. A renderer that is running holds files in DIR: the move then fails
# with a message, and nothing is deleted. Safe to re-run.
set -euo pipefail

PY_VERSION=3.13.17
PY_ZIP="python-${PY_VERSION}-embed-amd64.zip"
PY_URL="https://www.python.org/ftp/python/${PY_VERSION}/${PY_ZIP}"
PY_SHA256=9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38   # Sigstore-verified (thomas@python.org)
MARKER=.sunroom-staging   # in a folder this script is building: only such a folder is ever deleted as a leftover

here=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)    # render-core/
repo=$(dirname "$here")
luxcore=2.10.1
target='%LOCALAPPDATA%\Sunroom\renderer'
prewarm=1

log() { echo "install_windows: $*" >&2; }
die() { log "error: $*"; exit 1; }

while [ $# -gt 0 ]; do
  case $1 in
    --luxcore)    [ $# -ge 2 ] || die "--luxcore needs a version"; luxcore=$2; shift 2 ;;
    --target)     [ $# -ge 2 ] || die "--target needs a folder"; target=$2; shift 2 ;;
    --no-prewarm) prewarm=0; shift ;;
    -h|--help)    awk 'NR > 2 && /^#/ { sub(/^# ?/, ""); print; next } NR > 2 { exit }' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done
[[ $luxcore =~ ^[0-9]+(\.[0-9]+)*$ ]] || die "bad LuxCore version: $luxcore"

# Everything this script runs, checked before anything is changed.
for tool in curl unzip uv tar sha256sum awk wslpath cmd.exe powershell.exe; do
  command -v "$tool" >/dev/null || die "$tool is not installed or not on PATH (WSL interop must be on for cmd.exe and powershell.exe)"
done
for file in "$here/requirements-windows.txt" "$here/sunroom_render/__main__.py" "$repo/config/thresholds.json" \
            "$repo/config/tunables.json"; do
  [ -f "$file" ] || die "$file is missing: run this script from a complete checkout"
done

# %LOCALAPPDATA% as UTF-8 text: cmd.exe would answer in the console's OEM code page and mangle a non-ASCII user name.
windows_localappdata() {
  local value
  value=$(powershell.exe -NoProfile -NonInteractive -Command \
    '[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; [Console]::Out.Write($env:LOCALAPPDATA)' \
    2>/dev/null | tr -d '\r') || true
  [ -n "$value" ] || die "could not read %LOCALAPPDATA% from Windows (powershell.exe failed or gave nothing); pass --target DIR"
  printf '%s' "$value"
}

# Target folder, in WSL form (for file work).
if [[ $target == *%LOCALAPPDATA%* ]]; then
  localappdata=$(windows_localappdata)
  target=${target//%LOCALAPPDATA%/"$localappdata"}   # quoted: bash 5.2 reads an `&` in an unquoted replacement as the match
fi
if [[ $target == /* ]]; then dir=$target; else dir=$(wslpath -u "$target"); fi
dir=${dir%/}
[[ $(wslpath -w "$dir") =~ ^[A-Za-z]:\\ ]] || die "$dir is not on a Windows drive: the renderer runs as a Windows program"
parent=$(dirname "$dir")
mkdir -p "$parent"
dir="$(cd "$parent" && pwd)/$(basename "$dir")"
new="$dir.new"
old="$dir.old"
site="$new/python/Lib/site-packages"

# Only a Sunroom renderer folder (or an empty one) is ever replaced; a wrong --target must not cost anyone files.
is_install() { [ -f "$1/python/python.exe" ] || [ -f "$1/$MARKER" ]; }
if [ -e "$dir" ] && ! is_install "$dir" && [ -n "$(ls -A "$dir" 2>/dev/null)" ]; then
  die "$dir exists and is not a Sunroom renderer install; remove it or choose another --target"
fi
# A program running from the install (a renderer) keeps its files locked. Windows still lets the folder be renamed
# under it, but deleting the old install then removes every file the program has not loaded yet and breaks it.
# So the install is only replaced while nothing runs from it: "PID path" lines, none when idle.
running_from_install() {
  SUNROOM_DIR="$dir" WSLENV="SUNROOM_DIR/p${WSLENV:+:$WSLENV}" powershell.exe -NoProfile -NonInteractive -Command '
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
    $root = $env:SUNROOM_DIR.TrimEnd("\")
    Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and
      ($_.ExecutablePath.StartsWith($root + "\", "OrdinalIgnoreCase") -or $_.ExecutablePath.StartsWith($root + ".old\", "OrdinalIgnoreCase")) } |
      ForEach-Object { "$($_.ProcessId) $($_.ExecutablePath)" }' 2>/dev/null | tr -d '\r' || true
}
check_idle() {
  local running
  running=$(running_from_install)
  [ -z "$running" ] || die "a program is running from the install in $(wslpath -w "$dir") (${running//$'\n'/; }). Close SH3D and any renderer, then run this again. Nothing was changed."
}
check_idle
for leftover in "$new" "$old"; do   # from an earlier run that failed or could not delete them
  if [ -e "$leftover" ]; then
    is_install "$leftover" || die "$leftover exists and is not an install of this script; remove it first"
    rm -rf "$leftover" || die "cannot delete $leftover (a running renderer holds files in it?); close it and run again"
  fi
done

req=
committed=0
cleanup() {
  [ -z "$req" ] || rm -f "$req"
  if [ "$committed" = 0 ] && [ -f "$new/$MARKER" ]; then rm -rf "$new"; fi
}
trap cleanup EXIT

# Download the embeddable Python (cached in the user's cache folder) and check it.
cache="${XDG_CACHE_HOME:-$HOME/.cache}/sunroom-render"
mkdir -p "$cache"
zip="$cache/$PY_ZIP"
check_zip() { [ -f "$zip" ] && [ "$(sha256sum "$zip" | cut -d' ' -f1)" = "$PY_SHA256" ]; }
if ! check_zip; then
  log "downloading $PY_URL"
  curl -fsSL -o "$zip.part" "$PY_URL"
  mv "$zip.part" "$zip"
fi
check_zip || { rm -f "$zip"; die "SHA-256 of $PY_ZIP does not match $PY_SHA256; aborting"; }
log "SHA-256 ok: $PY_ZIP"

# Build the install in DIR.new.
mkdir "$new"
: > "$new/$MARKER"
unzip -q "$zip" -d "$new/python"

# Enable site-packages: python313._pth switches off the registry, PYTHONPATH and `site`, and with them the
# working directory as a source of modules, so the package must be on the paths of the ._pth file itself.
pth="$new/python/python313._pth"
[ -f "$pth" ] || die "python313._pth missing in $new/python"
[ -z "$(tail -c1 "$pth")" ] || printf '\r\n' >> "$pth"
printf 'Lib\\site-packages\r\nimport site\r\n' >> "$pth"

# Wheels for Windows, resolved on Linux. pyluxcore==VERSION replaces the pin of the requirements file.
req=$(mktemp)
sed "s/^pyluxcore==.*/pyluxcore==$luxcore/" "$here/requirements-windows.txt" > "$req"
[ "$(grep -c '^pyluxcore==' "$req")" = 1 ] || die "requirements-windows.txt needs exactly one pyluxcore pin"
mkdir -p "$site"
log "installing wheels (pyluxcore==$luxcore) into $site"
uv pip install --quiet --python-platform x86_64-pc-windows-msvc --python-version 3.13 \
  --link-mode copy --target "$site" -r "$req" >&2

# The renderer: the package into site-packages, and the config files next to the schema in its data/ folder (they win
# over the repo's config/, which an install does not have: ruling R2).
log "installing the sunroom_render package"
tar -C "$here" --exclude=__pycache__ -cf - sunroom_render | tar -C "$site" -xf -
mkdir -p "$site/sunroom_render/data"
cp "$repo/config/thresholds.json" "$repo/config/tunables.json" "$site/sunroom_render/data/"

# The plugin's command (design section 6.1). %~dp0 is the folder of the .cmd, so the install can be moved.
printf '@"%%~dp0python\\python.exe" -X utf8 -m sunroom_render %%*\r\n' > "$new/sunroom-render.cmd"

# Smoke tests on the staged install, from a working directory that is not part of it. Python imports its packages
# and finds the renderer in its own site-packages; then the plugin's own command starts the renderer, which must say
# `hello` and exit 0 on `bye`. (`call` keeps cmd.exe from splitting a path that has an `&` in it.)
exe="$new/python/python.exe"
(cd "$parent" && "$exe" -c '
import sys, pyluxcore, numpy, PIL, jsonschema, sunroom_render
print("ok: Python", sys.version.split()[0], "pyluxcore", pyluxcore.Version(), "sunroom_render", sunroom_render.__version__, file=sys.stderr)
assert "site-packages" in sunroom_render.__file__, sunroom_render.__file__') >&2 \
  || die "the installed runtime fails to import its packages and the renderer"
log "starting sunroom-render.cmd as the plugin does"
errors=$(mktemp)
hello=$(cd "$parent" && printf '{"type": "bye"}\n' | cmd.exe /c call "$(wslpath -w "$new/sunroom-render.cmd")" 2>"$errors") \
  || { cat "$errors" >&2; rm -f "$errors"; die "sunroom-render.cmd did not start the renderer and end it on bye"; }
rm -f "$errors"
hello=${hello%$'\r'}
[[ $hello == '{"type": "hello", "protocol": 1,'* ]] || die "sunroom-render.cmd answered something else than hello: $hello"
log "hello: $hello"

# Move it into place. Nothing has been deleted until the new install is in place; a program that holds the folder
# open (a renderer started meanwhile, an Explorer window) makes the first move fail and leaves the old install as it is.
check_idle
if [ -e "$dir" ]; then
  mv "$dir" "$old" 2>/dev/null \
    || die "cannot replace $dir: a program holds files in it (a renderer, an Explorer window, a virus scan?). Close it and run this again. The previous install is untouched."
fi
if ! mv "$new" "$dir" 2>/dev/null; then
  [ ! -e "$old" ] || mv "$old" "$dir" || log "error: could not move $old back to $dir"
  die "cannot move the new install to $dir; the previous install is back in place"
fi
committed=1
rm -f "$dir/$MARKER"
if [ -e "$old" ] && ! rm -rf "$old" 2>/dev/null; then
  log "warning: could not delete the previous install $old; it is removed by the next run"
fi
log "installed: $(wslpath -w "$dir")"

# Pre-warm: the first GPU render on a new LuxCore version compiles CUDA/OptiX kernels (about 2 min here) and cannot be
# interrupted, so it happens now, with the installed runtime, and not when someone presses Render. Failing to do it
# (no GPU, no driver) does not fail the install.
if [ "$prewarm" = 1 ]; then
  log "pre-warming the GPU kernels (about 2 minutes when they are not cached yet)"
  # One JSON line on stdout; it is also the result when the pre-warm fails (exit 1, with an "error" field).
  status=0
  result=$(cd "$parent" && "$dir/python/python.exe" -X utf8 "$(wslpath -w "$here/tools/prewarm_gpu.py")") || status=$?
  result=${result//$'\r'/}
  if [ "$status" = 0 ]; then
    log "pre-warm: $result"
  else
    log "warning: the GPU pre-warm failed, so the first render will compile the kernels instead: ${result:-no output}"
  fi
fi

wslpath -w "$dir/python/python.exe"
