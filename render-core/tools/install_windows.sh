#!/usr/bin/env bash
# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
#
# Install the Sunroom renderer runtime on Windows from WSL (no admin rights, nothing system-wide):
# Python 3.13 embeddable + the wheels of requirements-windows.txt, under one folder.
#
#   render-core/tools/install_windows.sh [--luxcore VERSION] [--target DIR]
#
#   --luxcore VERSION  pyluxcore version, replaces the pin in requirements-windows.txt (default 2.10.1)
#   --target DIR       install folder: a Windows path, %LOCALAPPDATA%\... or a WSL path
#                      (default %LOCALAPPDATA%\Sunroom\renderer)
#
# Result: DIR\python\python.exe. Its Windows path is the only line on stdout; progress goes to stderr.
set -euo pipefail

PY_VERSION=3.13.17
PY_ZIP="python-${PY_VERSION}-embed-amd64.zip"
PY_URL="https://www.python.org/ftp/python/${PY_VERSION}/${PY_ZIP}"
PY_SHA256=9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38   # Sigstore-verified (thomas@python.org)

here=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)    # render-core/
luxcore=2.10.1
target='%LOCALAPPDATA%\Sunroom\renderer'

log() { echo "install_windows: $*" >&2; }
die() { log "error: $*"; exit 1; }

while [ $# -gt 0 ]; do
  case $1 in
    --luxcore) [ $# -ge 2 ] || die "--luxcore needs a version"; luxcore=$2; shift 2 ;;
    --target)  [ $# -ge 2 ] || die "--target needs a folder"; target=$2; shift 2 ;;
    -h|--help) sed -n '4,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done
[[ $luxcore =~ ^[0-9]+(\.[0-9]+)*$ ]] || die "bad LuxCore version: $luxcore"

# Target folder, in WSL form (for file work) and Windows form (for printing).
if [[ $target == *%LOCALAPPDATA%* ]]; then
  localappdata=$(cmd.exe /c 'echo %LOCALAPPDATA%' 2>/dev/null | tr -d '\r')
  target=${target//%LOCALAPPDATA%/$localappdata}
fi
if [[ $target == /* ]]; then dir=$target; else dir=$(wslpath -u "$target"); fi
mkdir -p "$dir"
dir=$(cd "$dir" && pwd)
py_dir="$dir/python"
site="$py_dir/Lib/site-packages"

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

# Unpack to DIR\python. A previous install is replaced; anything else in the way is not touched.
if [ -e "$py_dir" ]; then
  [ -f "$py_dir/python.exe" ] || die "$py_dir exists and is not a Python install; remove it first"
  rm -rf "$py_dir"
fi
unzip -q "$zip" -d "$py_dir"

# Enable site-packages: python313._pth switches off the registry, PYTHONPATH and `site`.
pth="$py_dir/python313._pth"
[ -f "$pth" ] || die "python313._pth missing in $py_dir"
[ -z "$(tail -c1 "$pth")" ] || printf '\r\n' >> "$pth"
printf 'Lib\\site-packages\r\nimport site\r\n' >> "$pth"

# Wheels for Windows, resolved on Linux. pyluxcore==VERSION replaces the pin of the requirements file.
req=$(mktemp)
trap 'rm -f "$req"' EXIT
sed "s/^pyluxcore==.*/pyluxcore==$luxcore/" "$here/requirements-windows.txt" > "$req"
[ "$(grep -c '^pyluxcore==' "$req")" = 1 ] || die "requirements-windows.txt needs exactly one pyluxcore pin"
mkdir -p "$site"
log "installing wheels (pyluxcore==$luxcore) into $site"
uv pip install --quiet --python-platform x86_64-pc-windows-msvc --python-version 3.13 \
  --link-mode copy --target "$site" -r "$req" >&2

# Smoke test: the runtime starts and imports what it needs.
exe="$py_dir/python.exe"
"$exe" -c 'import sys, pyluxcore, numpy, PIL, jsonschema; print("ok: Python", sys.version.split()[0], "pyluxcore", pyluxcore.Version(), file=sys.stderr)' \
  >&2 || die "the installed runtime fails to import its packages"

wslpath -w "$exe"
