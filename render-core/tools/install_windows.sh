#!/usr/bin/env bash
# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
#
# Install the Sunroom renderer on Windows from WSL (no admin rights, nothing system-wide) by unpacking the renderer's
# Windows zip (tools/build_zips.py: Python 3.13 embeddable, the wheels of requirements.lock, the sunroom_render package
# with its config, and sunroom-render.cmd) into one folder; then the renderer's `prewarm` compiles and caches LuxCore's
# GPU kernels (about 2 min on a new PC).
#
#   render-core/tools/install_windows.sh [--target DIR] [--no-prewarm] [--zip FILE]
#
#   --target DIR       install folder: a Windows path, %LOCALAPPDATA%\... or a WSL path on a Windows drive
#                      (default %LOCALAPPDATA%\Sunroom\renderer)
#   --no-prewarm       skip the GPU kernel pre-warm
#   --zip FILE         the Windows zip to install, with its manifest beside it; without it the zip is first built from
#                      this checkout, uncommitted changes included (build_zips.py --platform windows --dev, into
#                      ~/.cache/sunroom-render/dev-build/)
#
# Result: DIR\sunroom-render.cmd (the plugin's renderer command) and DIR\python\python.exe. The Windows path of
# python.exe is the only line on stdout; progress goes to stderr.
#
# The zip is checked against the SHA-256 of its manifest and unpacked next to the target (DIR.new), which is moved into
# place only after it passed its smoke tests, so a failed run leaves a previous install as it was. A renderer that is
# running holds files in DIR: the move then fails with a message, and nothing is deleted. Safe to re-run.
set -euo pipefail

MARKER=.sunroom-staging   # in a folder this script is building: only such a folder is ever deleted as a leftover

here=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)    # render-core/
repo=$(dirname "$here")
cache="${XDG_CACHE_HOME:-$HOME/.cache}/sunroom-render"
target='%LOCALAPPDATA%\Sunroom\renderer'
prewarm=1
zip=

log() { echo "install_windows: $*" >&2; }
die() { log "error: $*"; exit 1; }

while [ $# -gt 0 ]; do
  case $1 in
    --target)     [ $# -ge 2 ] || die "--target needs a folder"; target=$2; shift 2 ;;
    --no-prewarm) prewarm=0; shift ;;
    --zip)        [ $# -ge 2 ] || die "--zip needs a file"; zip=$2; shift 2 ;;
    -h|--help)    awk 'NR > 2 && /^#/ { sub(/^# ?/, ""); print; next } NR > 2 { exit }' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

# Everything this script runs, checked before anything is changed.
for tool in python3 unzip sha256sum awk wslpath cmd.exe powershell.exe; do
  command -v "$tool" >/dev/null || die "$tool is not installed or not on PATH (WSL interop must be on for cmd.exe and powershell.exe)"
done
if [ -n "$zip" ]; then
  [ -f "$zip" ] || die "$zip does not exist"
  zip=$(realpath "$zip")
else
  builder="$here/.venv/bin/python"
  [ -x "$builder" ] || die "$builder is missing: set up render-core/.venv, or pass --zip FILE"
fi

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
# A run killed between the two renames of the swap leaves no DIR and the previous install in DIR.old, the only working
# one: it is put back first, so that a failure of this run cannot cost it.
if [ ! -e "$dir" ] && [ -f "$old/python/python.exe" ]; then
  log "$dir is missing and $old holds an install (an interrupted run): moving it back"
  mv "$old" "$dir" || die "cannot move $old back to $dir; close any program that holds it and run again"
fi
for leftover in "$new" "$old"; do   # from an earlier run that failed or could not delete them
  if [ -e "$leftover" ]; then
    is_install "$leftover" || die "$leftover exists and is not an install of this script; remove it first"
    rm -rf "$leftover" || die "cannot delete $leftover (a running renderer holds files in it?); close it and run again"
  fi
done

committed=0
cleanup() {
  if [ "$committed" = 0 ] && [ -f "$new/$MARKER" ]; then rm -rf "$new"; fi
}
trap cleanup EXIT

# The Windows zip: the one given, or one built from this checkout (into a folder of its own, not render-core/dist/).
# Its manifest beside it names the zip and its SHA-256.
manifest_zip() {   # FOLDER [NAME]: "name sha256" of the Windows zip NAME (or the only one) in FOLDER's manifests
  python3 -I -c '
import json, sys
from pathlib import Path
folder, name = Path(sys.argv[1]), sys.argv[2]
found = {(one["file"], one["sha256"]) for manifest in folder.glob("sunroom-renderer-*-manifest.json")
         for one in json.loads(manifest.read_text(encoding="utf-8"))["zips"]
         if one["platform"].startswith("windows") and (not name or one["file"] == name)}
if len(found) != 1:
    sys.exit(1)
print(*found.pop())' "$1" "${2:-}"
}
if [ -z "$zip" ]; then
  log "building the Windows zip (build_zips.py --platform windows --dev)"
  manifest=$("$builder" "$here/tools/build_zips.py" --platform windows --dev --out "$cache/dev-build") \
    || die "the zip could not be built"
  read -r name _ < <(manifest_zip "$(dirname "$manifest")") || die "$manifest names no Windows zip"
  zip="$(dirname "$manifest")/$name"
fi
read -r _ expected < <(manifest_zip "$(dirname "$zip")" "$(basename "$zip")") \
  || die "no manifest beside $zip names it as a Windows zip"
[ "$(sha256sum "$zip" | cut -d' ' -f1)" = "$expected" ] \
  || die "SHA-256 of $(basename "$zip") does not match its manifest ($expected); aborting"
log "SHA-256 ok: $(basename "$zip")"

# Unpack the zip's renderer/ folder into DIR.new.
mkdir "$new"
: > "$new/$MARKER"
log "unpacking into $new"
unzip -q "$zip" 'renderer/*' -d "$new"
(shopt -s dotglob && mv "$new/renderer"/* "$new/")
rmdir "$new/renderer"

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
command_path=$(wslpath -w "$new/sunroom-render.cmd")
if ! hello=$(cd "$parent" && printf '{"type": "bye"}\n' | cmd.exe /c call "$command_path" 2>"$errors"); then
  # cmd.exe works in the console's code page: a path it cannot take is tried with python.exe itself (spike S6)
  printf '%s' "$command_path" | LC_ALL=C grep -q '[^ -~]' \
    || { cat "$errors" >&2; rm -f "$errors"; die "sunroom-render.cmd did not start the renderer and end it on bye"; }
  cat "$errors" >&2
  log "warning: cmd.exe did not run sunroom-render.cmd on this non-ASCII path; starting python.exe directly"
  hello=$(cd "$parent" && printf '{"type": "bye"}\n' | "$exe" -X utf8 -m sunroom_render 2>"$errors") \
    || { cat "$errors" >&2; rm -f "$errors"; die "python.exe did not start the renderer and end it on bye"; }
fi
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
  # The command's JSON lines, logged as they arrive: it ends with `prewarmed` (exit 0) or `error` (exit 1).
  status=0
  (cd "$parent" && "$dir/python/python.exe" -X utf8 -m sunroom_render prewarm) \
    | while IFS= read -r line; do log "pre-warm: ${line%$'\r'}"; done || status=$?
  [ "$status" = 0 ] || log "warning: the GPU pre-warm failed, so the first render will compile the kernels instead"
fi

wslpath -w "$dir/python/python.exe"
