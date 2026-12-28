#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
#
# Run RendererInstallLinuxTest (P3-5, BL-242) in WSL, in the Java of SH3D's Linux bundle: the pinned Linux renderer zip
# installed from a local server, pre-warmed, and one Draft render on the GPU.
#
#   plugin/tools/linux_test.sh [--bundle DIR] [--timeout SECONDS] [--real-download]
#
#   --bundle DIR       the unpacked SweetHome3D-7.5-linux-x64.tgz (default ~/.local/opt/SweetHome3D-7.5); 7.5 is the
#                      newest Linux bundle there is (ruling R46, docs/decisions.md). Checked against the hashes below.
#   --real-download    run RealDownloadNetTest instead (P3-6, BL-243): the pinned Linux zip from the real release, by
#                      the plugin's download code in the bundle's Java, then deleted. It needs the network and the
#                      published release, but no zips, render-core/.venv or GPU. Results: p3-6/real-download.json
#   --timeout SECONDS  end the run after this long (default 1500); the script then exits 124 (137 after KILL)
#
# Needs the zips and manifest in render-core/dist/<pinned version>/ (CLAUDE.md, "Build renderer zips"), render-core/.venv
# and a GPU with nothing else computing on it.
#
# HOME and XDG_DATA_HOME of the JVM and the renderer are a new folder under ${TMPDIR:-/tmp}/sunroom-linuxtest/, deleted at
# the end with the install, LuxCore's kernel cache, NVIDIA's caches and driver.json in it. The user's own
# ~/.config/luxcorerender.org and ~/.local/share/Sunroom are listed before and after; a change exits 1.
#
# Results: plugin/build/test-results/linuxTest/ (JUnit XML, console.log, renderer-stderr.log, install-linux.json).
# Exit code: the JUnit launcher's (0 passed, 1 a test failed, 2 no test found), 1 also for a changed folder.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)    # plugin/
repo=$(dirname "$here")
bundle=$HOME/.local/opt/SweetHome3D-7.5
limit=1500
real_download=

log() { echo "linux_test: $*" >&2; }
die() { log "error: $*"; exit 1; }

while [ $# -gt 0 ]; do
  case $1 in
    --bundle) [ $# -ge 2 ] || die "--bundle needs a folder"; bundle=$2; shift 2 ;;
    --timeout) [[ $# -ge 2 && $2 =~ ^[1-9][0-9]*$ ]] || die "--timeout needs a number of seconds"; limit=$2; shift 2 ;;
    --real-download) real_download=1; shift ;;
    -h|--help) awk 'NR > 2 && /^#/ { sub(/^# ?/, ""); print; next } NR > 2 { exit }' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

tools=(sha256sum find timeout pgrep)
[ -n "$real_download" ] || tools+=(python3 nvidia-smi)
for tool in "${tools[@]}"; do
  command -v "$tool" >/dev/null || die "$tool is not on PATH"
done

# The bundle: these files of SweetHome3D-7.5-linux-x64.tgz (the tgz's SHA-256 is
# 53487eed09650d5cd4310733e3ec80434633ed9df372793acd6fab2c319c2322, as SourceForge publishes it).
bundle=$(cd "$bundle" 2>/dev/null && pwd) || die "no SH3D Linux bundle folder (--bundle)"
check_file() {
  local file=$bundle/$1
  [ -f "$file" ] || die "$file is missing: not the SH3D 7.5 Linux bundle"
  [ "$(sha256sum < "$file" | cut -d' ' -f1)" = "$2" ] || die "$file differs from the SH3D 7.5 Linux bundle's"
}
check_file lib/SweetHome3D.jar 2f348c6788101675a6847d4bfd94cc0f09b9cdc9ea0fc49ea21e095bc712ea22
check_file runtime/bin/java 4d080cf9ab43e00257cba14c54a441b2fbdf6d2fe289612cf100cf2d3d07d34b
java=$bundle/runtime/bin/java
"$java" -version 2>&1 | grep -q '"1\.8\.0_202"' || die "$java is not Java 1.8.0_202"

if [ -z "$real_download" ]; then
  python=$repo/render-core/.venv/bin/python
  [ -x "$python" ] || die "no $python (CLAUDE.md, Renderer tests)"
  version=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["renderer"])' "$here/renderer-pin.json")
  zips=$repo/render-core/dist/$version
  [ -f "$zips/sunroom-renderer-$version-linux-x86_64.zip" ] || die "no Linux zip in $zips (CLAUDE.md, Build renderer zips)"
fi

[ -n "${JAVA_HOME:-}" ] || export JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9   # Gradle's JDK (CLAUDE.md, Commands)
log "gradle windowsTestClasses windowsTestClasspath"
(cd "$here" && ./gradlew -q windowsTestClasses windowsTestClasspath) >&2 || die "gradle failed"
lists=$here/build/windows-test/classpath.txt
[ -s "$lists" ] || die "$lists is empty"

# The user's own folders, from the real HOME, before it is redirected below.
user_folders=("$HOME/.config/luxcorerender.org" "$HOME/.local/share/Sunroom")
list_folders() {
  local folder
  for folder in "${user_folders[@]}"; do
    if [ -e "$folder" ]; then find "$folder" -printf '%p %y %s %T@\n' | LC_ALL=C sort; else echo "$folder absent"; fi
  done
}
before=$(list_folders)

mkdir -p "${TMPDIR:-/tmp}/sunroom-linuxtest"
work=$(mktemp -d "${TMPDIR:-/tmp}/sunroom-linuxtest/run-XXXXXX")
cleanup() {
  # Only processes of this run: their command line holds its new folder.
  local pid
  for pid in $(pgrep -f "$work" || true); do kill -KILL "$pid" 2>/dev/null || true; done
  rm -rf "${work:?}"
  rmdir "${TMPDIR:-/tmp}/sunroom-linuxtest" 2>/dev/null || true
}
trap cleanup EXIT
home="$work/jöb Ω home"   # a non-ASCII HOME, as a user's may be
mkdir -p "$home/.local/share" "$work/tmp"

if [ -z "$real_download" ]; then
  "$python" -B -c 'import sys
sys.path[:0] = sys.argv[1:3]
from fixturegen import make_package
make_package(sys.argv[3], width=640, height=480)' "$repo/render-core/tests" "$repo/render-core" "$home/fixture"
fi

classpath="$bundle/lib/*:$bundle/lib/java3d-1.6/*"
launcher_jar=
while IFS= read -r entry; do
  [ -n "$entry" ] || continue
  classpath+=":$entry"
  [[ $entry != *junit-platform-console-standalone*.jar ]] || launcher_jar=$entry
done < "$lists"
[ -n "$launcher_jar" ] || die "no junit-platform-console-standalone in $lists"

results=$here/build/test-results/linuxTest
rm -rf "$results"; mkdir -p "$results"
locale_setting=()
case ${LC_ALL:-${LC_CTYPE:-${LANG:-}}} in
  *[Uu][Tt][Ff]-8|*[Uu][Tt][Ff]8) ;;
  *) locale_setting=(LANG=C.UTF-8 LC_ALL=C.UTF-8) ;;
esac

# As the bundle's launcher script runs it: -Xmx2g and java.library.path, no environment variable of its own. Removed:
# what a developer's shell could pass on to the renderer, or that would put its files outside the test HOME.
# Headless, as integrationTest is (build.gradle.kts): the test shows no window, and with a DISPLAY but not every X library
# (WSL without libXtst) ImageIO's first use fails to load AWT's X11 toolkit.
if [ -n "$real_download" ]; then
  test_class=sh3dgpu.install.RealDownloadNetTest
  report=$results/p3-6/real-download.json
  test_properties=()
else
  test_class=sh3dgpu.install.RendererInstallLinuxTest
  report=$results/install-linux.json
  test_properties=("-Dsunroom.rendererZips=$zips" "-Dsunroom.installRoot=$home/Sunroom"
    "-Dsunroom.fixturePackage=$home/fixture/room.sh3d_render.json")
fi
log "running ${test_class##*.} in $java (at most $limit s)"
rc=0
timeout --foreground -k 30 "$limit" env \
    -u VIRTUAL_ENV -u PYTHONHOME -u PYTHONPATH -u LD_LIBRARY_PATH -u XDG_CONFIG_HOME -u XDG_CACHE_HOME \
    -u SUNROOM_RENDERER -u SUNROOM_RENDERER_DOWNLOAD -u SUNROOM_KERNEL_CACHE -u OPTIX_CACHE_PATH -u CUDA_CACHE_PATH \
    HOME="$home" XDG_DATA_HOME="$home/.local/share" TMPDIR="$work/tmp" ${locale_setting[@]+"${locale_setting[@]}"} \
    "$java" -Xmx2g -Djava.awt.headless=true "-Djava.library.path=$bundle/lib/java3d-1.6:$bundle/lib/yafaray" \
    "-Duser.home=$home" "-Djava.io.tmpdir=$work/tmp" "-Dsunroom.settings=$home/settings" \
    ${test_properties[@]+"${test_properties[@]}"} "-Dsunroom.out=$results" \
    -cp "$classpath" org.junit.platform.console.ConsoleLauncher execute \
    --disable-banner --disable-ansi-colors --fail-if-no-tests --reports-dir "$results" \
    --select-class "$test_class" < /dev/null > "$results/console.log" 2>&1 || rc=$?
cat "$results/console.log"
[ ! -f "$report" ] || { cat "$report"; echo; }
[ "$rc" -ne 124 ] && [ "$rc" -ne 137 ] || log "error: the run took longer than $limit s (--timeout)"

after=$(list_folders)
if [ "$before" = "$after" ]; then
  log "the user's folders are unchanged: $(printf '%s\n' "$before" | wc -l) entries listed before and after"
else
  log "error: the user's folders changed:"
  diff <(printf '%s\n' "$before") <(printf '%s\n' "$after") >&2 || true
  rc=1
fi
log "exit $rc (results in $results)"
exit "$rc"
