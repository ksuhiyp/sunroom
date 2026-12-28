#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
#
# Run the plugin's windowsTest classes (JUnit 5) in SH3D's own Java on the Windows desktop, from WSL.
# Java 3D refuses headless mode, so code that builds a Java 3D node cannot be tested in the WSL `test` task.
#
#   plugin/tools/windows_test.sh [--select CLASS] [--include-slow] [--timeout SECONDS] [-Dname=value ...]
#   cd plugin && ./gradlew windowsTest            (the same run, with Gradle's own dependencies)
#
#   --select CLASS     run one test class: a simple name (GoldenExportWinTest) or a full name, its @Tag("slow")
#                      tests included; default: every windowsTest class except the tests tagged slow and network
#                      (network, RealDownloadNetTest: the pinned zip from the real release, only by --select)
#   --include-slow     with no --select: run the tests tagged slow too
#   -Dname=value       a system property for the test JVM (for example -Dsunroom.vramHog=C:\...\ac-09-2); ASCII
#                      only (javaw would mangle other characters), and not one the script sets itself, except
#                      sunroom.compare, which replaces the script's default
#   --timeout SECONDS  end the run after this long (default 1800). WSL's `timeout` only ends the interop relay and
#                      leaves javaw.exe running, so the script then kills the run's own javaw.exe, found by a marker
#                      on its command line, with `taskkill.exe /T /F`; SH3D or any other javaw.exe is never touched.
#                      A killed run writes no JUnit XML, and the script exits 124 (137 if the relay also needed KILL)
#
# What it does: lists what to stage with Gradle (compiles the plugin and the windowsTest classes), copies the
# classes, the jars they need and the golden scenes into %TEMP%\sunroom-wintest (a plain Windows folder, not a
# \\wsl.localhost path), and runs ConsoleLauncher with the install's runtime\bin\javaw.exe, SH3D's own launcher
# options (-Xmx2048m, java3d on java.library.path, ...; lib\yafaray for YafaRay since Plan 3, and -Xmx6144m for the
# three classes that render SunFlow's or YafaRay's image) and never
# -Djava.awt.headless=true. System properties for
# the tests: sunroom.golden (staged copy of golden/scenes, plus golden/scenes.json and, when there is one, the
# git-ignored golden/local-scenes.json), sunroom.out (output folder, copied back), sunroom.jobs
# (sunroom.out/plugin-jobs: where GPU Photo... puts its job folders when a test drives it through SH3D's plugin
# machinery, so a test never writes into, nor prunes, the user's %LOCALAPPDATA%\Sunroom\jobs), sunroom.settings
# (sunroom.out/settings: where GPU Photo... keeps its settings file when a test drives it through SH3D's plugin
# machinery, so a test never reads, nor writes, the user's %LOCALAPPDATA%\Sunroom\gpu-photo.properties) and
# sunroom.compare (%LOCALAPPDATA%\Sunroom\compare, or -Dsunroom.compare=...: where ComparisonWinTest caches its
# SunFlow references, kept between runs and never in the jobs folder).
#
# Results: plugin/build/test-results/windowsTest/ (JUnit XML and console.log), plugin/build/windows-out/ (what the
# tests wrote to sunroom.out). Each scene package a test writes to sunroom.out/packages/<name>/ is also copied to
# plugin/build/test-packages/<name>/ for `./gradlew validateTestPackages`. The XML is the result channel. javaw.exe
# is a GUI-subsystem program with no console, but WSL interop waits for it, hands back its exit code and gives it
# the shell's redirected stdout and stderr (checked 17 Nov 2026, Zulu 11.0.18), so console.log has the launcher's
# output and the exit code is the launcher's: 0 passed, 1 a test failed, 2 no test found. A JVM that fails to
# start shows javaw's message box and waits for a click: close it (or let --timeout kill it), and the script then
# fails for want of reports.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)    # plugin/
repo=$(dirname "$here")
selected=
include_slow=
properties=()   # -Dname=value for the test JVM
compare_given=   # set when -Dsunroom.compare=... replaces the default
limit=1800   # seconds (--timeout); the longest run, every class with the golden exports, takes a few minutes

log() { echo "windows_test: $*" >&2; }
die() { log "error: $*"; exit 1; }

while [ $# -gt 0 ]; do
  case $1 in
    --select) [ $# -ge 2 ] || die "--select needs a class name"; selected=$2; shift 2 ;;
    --timeout) [[ $# -ge 2 && $2 =~ ^[1-9][0-9]*$ ]] || die "--timeout needs a number of seconds"; limit=$2; shift 2 ;;
    --include-slow) include_slow=1; shift ;;
    -D*)
      [[ $1 =~ ^-D([A-Za-z0-9_.-]+)= ]] || die "bad system property (want -Dname=value): $1"
      case ${BASH_REMATCH[1]} in
        sunroom.golden|sunroom.out|sunroom.jobs|sunroom.settings|sunroom.wintest.run)
          die "the script sets ${BASH_REMATCH[1]} itself" ;;
        sunroom.compare) compare_given=1 ;;
      esac
      [ -z "$(printf %s "$1" | LC_ALL=C tr -d '\040-\176')" ] || die "$1 is not ASCII: javaw would mangle it"
      properties+=("$1"); shift ;;
    -h|--help) awk 'NR > 2 && /^#/ { sub(/^# ?/, ""); print; next } NR > 2 { exit }' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done
[[ -z $selected || $selected =~ ^[A-Za-z0-9_.\$]+$ ]] || die "bad class name: $selected"

for tool in cmd.exe powershell.exe taskkill.exe wslpath python3 find timeout; do
  command -v "$tool" >/dev/null || die "$tool is not on PATH (WSL interop must be on for the .exe tools)"
done

# Compile and list what to stage, unless Gradle (the windowsTest task) has just done it.
if [ -z "${SUNROOM_WINTEST_STAGED:-}" ]; then
  [ -n "${JAVA_HOME:-}" ] || export JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9   # Gradle's JDK (CLAUDE.md, Commands)
  log "gradle windowsTestClasspath"
  (cd "$here" && ./gradlew -q windowsTestClasspath) >&2 || die "gradle windowsTestClasspath failed"
fi
lists=$here/build/windows-test
[ -f "$lists/classpath.txt" ] && [ -f "$lists/sh3d-home.txt" ] || die "$lists is empty: run 'cd plugin && ./gradlew windowsTestClasspath'"

# The SH3D install the plugin is compiled against, and its Java.
sh3d_home=$(<"$lists/sh3d-home.txt")
javaw=$sh3d_home/runtime/bin/javaw.exe
[ -x "$javaw" ] || die "$javaw not found: set sunroom.sh3dJar in ~/.gradle/gradle.properties to <SH3D install>/lib/SweetHome3D.jar"
[ -d "$sh3d_home/lib/java3d-1.6" ] || die "$sh3d_home/lib/java3d-1.6 not found: not an SH3D install"

# %TEMP% (read from the cwd /mnt/c: cmd.exe cannot start in a \\wsl.localhost folder), and the stage folder in it.
temp=$(cd /mnt/c && cmd.exe /c 'echo %TEMP%' 2>/dev/null | tr -d '\r') || true
[ -n "$temp" ] || die "could not read %TEMP% from Windows (cmd.exe failed or gave nothing)"
[ -z "$(printf %s "$temp" | LC_ALL=C tr -d '\040-\176')" ] || die "%TEMP% ($temp) is not an ASCII path: javaw would mangle it"
stage=$(wslpath -u "$temp")/sunroom-wintest
stage_w=$(wslpath -w "$stage")
[[ $stage_w =~ ^[A-Za-z]:\\ ]] || die "$stage_w is not on a Windows drive"
sh3d_w=$(wslpath -w "$sh3d_home")

# ComparisonWinTest's SunFlow cache: %LOCALAPPDATA%\Sunroom\compare, unless -Dsunroom.compare=... names another.
if [ -z "$compare_given" ]; then
  local_app=$(cd /mnt/c && cmd.exe /c 'echo %LOCALAPPDATA%' 2>/dev/null | tr -d '\r') || true
  [ -n "$local_app" ] || die "could not read %LOCALAPPDATA% from Windows (cmd.exe failed or gave nothing)"
  [ -z "$(printf %s "$local_app" | LC_ALL=C tr -d '\040-\176')" ] \
    || die "%LOCALAPPDATA% ($local_app) is not an ASCII path: javaw would mangle it; pass -Dsunroom.compare=<ASCII folder>"
  properties+=("-Dsunroom.compare=$local_app\\Sunroom\\compare")
fi

log "staging into $stage_w"
rm -rf "${stage:?}/lib" "$stage/classes" "$stage/out" "$stage/reports"
mkdir -p "$stage/lib" "$stage/classes" "$stage/out" "$stage/reports" "$stage/golden"
while IFS= read -r entry; do
  [ -n "$entry" ] || continue
  if [ -d "$entry" ]; then cp -R "$entry/." "$stage/classes/"       # plugin and windowsTest classes and resources
  elif [[ $entry == *.jar ]]; then cp "$entry" "$stage/lib/"
  else die "unexpected entry in $lists/classpath.txt: $entry"
  fi
done < "$lists/classpath.txt"
if [ -d "$repo/golden/scenes" ]; then
  cp -RuL "$repo/golden/scenes/." "$stage/golden/"                # real copies (golden/scenes may be a symlink); only new or changed files
  cp "$repo/golden/scenes.json" "$stage/golden/"                  # which scenes are required (GoldenExportWinTest)
else
  log "note: no golden/scenes (python3 golden/fetch.py): tests that need golden scenes will not find them"
fi
# Suhayb's own homes (git-ignored; golden/README.md, "Local homes"): the list only, each home is read from its own
# absolute Windows path. A staged copy left by an earlier run goes when the list is gone.
rm -f "$stage/golden/local-scenes.json"
[ ! -f "$repo/golden/local-scenes.json" ] || cp "$repo/golden/local-scenes.json" "$stage/golden/"

launcher=(--disable-banner --disable-ansi-colors --fail-if-no-tests --reports-dir "$stage_w\\reports")
if [ -n "$selected" ]; then
  if [[ $selected == *.* ]]; then
    class=$selected
  else
    found=$(cd "$stage/classes" && find . -name "$selected.class" | sed 's|^\./||; s|\.class$||; s|/|.|g')
    [ -n "$found" ] || die "no class $selected among the staged windowsTest classes"
    [ "$(printf '%s\n' "$found" | wc -l)" -eq 1 ] || die "$selected is ambiguous: $(printf '%s ' $found)"
    class=$found
  fi
  launcher+=(--select-class "$class")
else
  launcher+=("--scan-classpath=$stage_w\\classes")
fi
# Tests that render for more than a minute carry @Tag("slow"): left out of a full run unless asked for.
[ -n "$selected" ] || [ -n "$include_slow" ] || launcher+=(--exclude-tag slow)
# Tests tagged network (P3-6, RealDownloadNetTest) need a published release: only when --select names their class.
[ -n "$selected" ] || launcher+=(--exclude-tag network)
# Tests tagged linux (P3-5) run on Linux only.
launcher+=(--exclude-tag linux)

# Kills this run's javaw.exe: the one whose command line holds the marker $1 (Win32_Process.CommandLine).
kill_run() {
  local pids pid
  pids=$(cd /mnt/c && powershell.exe -NoProfile -NonInteractive -Command \
    "Get-CimInstance Win32_Process -Filter \"Name = 'javaw.exe'\" | Where-Object { \$_.CommandLine -like '*$1*' } | ForEach-Object { \$_.ProcessId }" \
    2>/dev/null | tr -d '\r') || true
  [ -n "$pids" ] || { log "no javaw.exe of this run is left"; return 0; }
  for pid in $pids; do
    (cd /mnt/c && taskkill.exe /T /F /PID "$pid") >&2 || log "taskkill of javaw.exe $pid failed"
  done
}

# SH3D's launcher options (install/windows/installerLaunch4j-x64.xml:53 and the java3d native libraries); no
# -Djava.awt.headless. YafaRay's native library and plugins come from lib\yafaray on java.library.path
# (j3d/YafarayRenderer.java:160-171). The heap is SH3D's own, -Xmx2048m, so an export that needs more fails here first
# (HeapWinTest); only ComparisonWinTest, ReferenceRendererWinTest and PresetTimingWinTest (P3-1), which render
# SunFlow's and YafaRay's images in the test JVM, get -Xmx6144m when --select names them (Plan 3; bench ran YafaRay at
# 8 GB, 1.6 GB peak at 1024 px; SunFlow level 4 at 1024 px needs 2.7 GB, docs/phase0-results.md).
# -Dsunroom.wintest.run marks the command line, so a run that overstays --timeout can be found.
# Started from a terminal, plain `timeout` puts the interop relay in a background process group, where touching the
# terminal stops it until the limit (seen with cmd.exe, Task 8 review): so --foreground, and stdin from /dev/null
# (javaw reads none). -k 30 sends KILL if TERM has not ended the relay; `timeout` then exits 137 instead of 124.
results=$here/build/test-results/windowsTest
rm -rf "$results"; mkdir -p "$results"
run_id="sunroom-wintest-$$-$(date +%s%N)"
log "running ${selected:-every windowsTest class}$([ -n "$selected$include_slow" ] || echo ' (slow tests left out)') in $javaw (at most $limit s)"
rc=0
heap=-Xmx2048m
case ${selected##*.} in ComparisonWinTest|ReferenceRendererWinTest|PresetTimingWinTest) heap=-Xmx6144m ;; esac
(cd "$stage" && timeout --foreground -k 30 "$limit" "$javaw" "$heap" \
    "-Djava.library.path=$sh3d_w\\lib\\java3d-1.6;$sh3d_w\\lib\\yafaray" \
    -Djogamp.gluegen.UseTempJarCache=false -Djava.locale.providers=COMPAT,SPI \
    "-Dsunroom.golden=$stage_w\\golden" "-Dsunroom.out=$stage_w\\out" "-Dsunroom.jobs=$stage_w\\out\\plugin-jobs" \
    "-Dsunroom.settings=$stage_w\\out\\settings" \
    "-Dsunroom.wintest.run=$run_id" \
    ${properties[@]+"${properties[@]}"} \
    -cp "$sh3d_w\\lib\\*;$sh3d_w\\lib\\java3d-1.6\\*;$stage_w\\lib\\*;$stage_w\\classes" \
    org.junit.platform.console.ConsoleLauncher execute "${launcher[@]}") < /dev/null > "$results/console.log" 2>&1 || rc=$?
if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then
  log "error: the run took longer than $limit s (--timeout): killing its javaw.exe"
  kill_run "$run_id"
fi

cp -R "$stage/reports/." "$results/"
rm -rf "$here/build/windows-out"; mkdir -p "$here/build/windows-out"
cp -R "$stage/out/." "$here/build/windows-out/"

# Scene packages the tests exported (sunroom.out/packages/<name>/) join the WSL tests' packages in
# build/test-packages/<name>/, replacing a folder of the same name, so `./gradlew validateTestPackages` checks them
# (AC-10-1). Folder names may be non-ASCII ("jöb Ω 1"): drvfs hands them to WSL as UTF-8 and cp keeps them.
packages=$here/build/test-packages
for package in "$here/build/windows-out/packages"/*/; do
  [ -d "$package" ] || continue
  name=$(basename "$package")
  mkdir -p "$packages"
  rm -rf "${packages:?}/$name"
  cp -R "$package" "$packages/$name"
  log "package $name -> build/test-packages/$name"
done

# The summary comes from the XML, not from the console.
if summary=$(python3 -I - "$results" <<'PY'
import glob, os, sys
import xml.etree.ElementTree as ET
tests = failed = errors = skipped = 0
problems = []
for path in sorted(glob.glob(os.path.join(sys.argv[1], "TEST-*.xml"))):
    for case in ET.parse(path).getroot().iter("testcase"):
        tests += 1
        for kind in case:
            if kind.tag in ("failure", "error"):
                failed += kind.tag == "failure"
                errors += kind.tag == "error"
                problems.append("  %s.%s: %s" % (case.get("classname"), case.get("name"), (kind.get("message") or "").strip()))
            elif kind.tag == "skipped":
                skipped += 1
if not tests:
    sys.exit(1)
print("windowsTest: %d tests, %d failures, %d errors, %d skipped" % (tests, failed, errors, skipped))
if problems:
    print("\n".join(problems))
PY
); then
  printf '%s\n' "$summary"
else
  log "no test results in $results"
  tail -n 20 "$results/console.log" >&2
  [ "$rc" -ne 0 ] || rc=1
fi
[ "$rc" -eq 0 ] || log "ConsoleLauncher exited with $rc (see $results/console.log)"
exit "$rc"
