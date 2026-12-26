#!/usr/bin/env bash
# P3-4 spike S5: does the Linux runtime run from a bare folder? Runs in WSL:
#
#   docs/audit/p3-4-spike/s5_linux_runtime.sh [--wsl-lib]
#
# python-build-standalone (pinned, SHA-256 checked) and the Linux wheels of requirements-windows.txt go into one folder
# with a space and non-ASCII letters in its path. The renderer then runs from it under `env -i`: it must say `hello`
# and exit 0 on `bye`, and render the test fixture (written by render-core/.venv) on the GPU. Prints the figures and
# every file the render process mapped from outside the folder. --wsl-lib adds LD_LIBRARY_PATH=/usr/lib/wsl/lib (the
# WSL driver's folder; only to find out whether WSL needs it). HOME and OPTIX_CACHE_PATH are new empty folders, so
# that no cache of the user's is used or written. Needs uv, curl and nvidia-smi: one GPU job at a time.
# Its folder, ~/.cache/sunroom-render/s5, is deleted at the end; the archive stays.
set -euo pipefail

PY_URL=https://github.com/astral-sh/python-build-standalone/releases/download/20261021/cpython-3.13.17%2B20261021-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz
PY_SHA256=f829adc9d888e76c8801b4799ed444188d35239fcae3a9808a99ec5cb0d8d92c

die() { echo "s5: FAILED: $*" >&2; exit 1; }
extra=()
case ${1:-} in
  '') ;;
  --wsl-lib) extra=(LD_LIBRARY_PATH=/usr/lib/wsl/lib) ;;
  *) die "unknown argument: $1" ;;
esac

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
cache="${XDG_CACHE_HOME:-$HOME/.cache}/sunroom-render"
archive="$cache/cpython-3.13.17+20261021-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
work="$cache/s5"
install="$work/rendérer Ω test"
python="$install/python/bin/python3"
site="$install/python/lib/python3.13/site-packages"

mkdir -p "$cache"
if [ ! -f "$archive" ]; then
  curl -fsSL -o "$archive.part" "$PY_URL"
  mv "$archive.part" "$archive"
fi
echo "$PY_SHA256  $archive" | sha256sum -c --quiet || die "SHA-256 of $archive"

[ ! -e "$work" ] || die "$work exists; delete it first"
trap 'rm -rf "$work"' EXIT
mkdir -p "$install" "$work/home" "$work/optix"
tar -C "$install" -xzf "$archive"
uv pip install --quiet --python-platform x86_64-unknown-linux-gnu --python-version 3.13 --only-binary :all: \
  --link-mode copy --target "$site" -r "$repo/render-core/requirements-windows.txt"
tar -C "$repo/render-core" --exclude=__pycache__ -cf - sunroom_render | tar -C "$site" -xf -
mkdir -p "$site/sunroom_render/data"
cp "$repo/config/thresholds.json" "$repo/config/tunables.json" "$site/sunroom_render/data/"
echo "install: $(du -sb "$install" | cut -f1) bytes in $install"

scene=$("$repo/render-core/.venv/bin/python" -c '
import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import fixturegen
print(fixturegen.make_package(Path(sys.argv[2]), width=1024, height=768))' "$repo/render-core/tests" "$work/job" | tail -1)

bare=(env -i "HOME=$work/home" "OPTIX_CACHE_PATH=$work/optix" PATH=/usr/bin:/bin PYTHONPATH=/junk PYTHONHOME=/junk
      "${extra[@]}" "$python" -I -X utf8 -m sunroom_render)
cd "$work"

began=$(date +%s.%N)
status=0
printf '{"type": "bye"}\n' | "${bare[@]}" > hello.out 2> hello.err || status=$?
ended=$(date +%s.%N)
cat hello.out
[ "$status" = 0 ] || { cat hello.err >&2; die "bye: exit $status"; }
grep -q '^{"type": "hello", "protocol": 1,' hello.out || { cat hello.err >&2; die "no hello line"; }
echo "hello: exit $status, $(awk -v a="$began" -v b="$ended" 'BEGIN { printf "%.2f", b - a }') s"

echo "GPU before the render: $(nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader)"
"${bare[@]}" render "$scene" --device gpu --preset draft < /dev/null > render.out 2> render.err &
pid=$!
: > maps
while kill -0 "$pid" 2>/dev/null; do
  cat "/proc/$pid/maps" >> maps 2>/dev/null || true
  sleep 0.2
done
status=0
wait "$pid" || status=$?
cat render.out
[ "$status" = 0 ] || { tail -40 render.err >&2; die "render: exit $status"; }
"$python" -I -c '
import json, sys
done = json.loads(open(sys.argv[1], encoding="utf-8").read().splitlines()[-1])
assert done["type"] == "done" and done["device"] == "gpu" and done["samples"] > 0, done
times = done["times"]
print("render: done on the", done["device"], "samples", done["samples"], "start_s", times.get("start_s"),
      "firstSample_s", times.get("firstSample_s"))' render.out || die "the render did not end done on the GPU with samples"

echo "files mapped from outside the folder (/proc/$pid/maps):"
sed -E 's/^([^ ]+ +){5}//' maps | grep '^/' | grep -vF "$install/" | sort -u
echo "libraries mapped from inside the folder: $(sed -E 's/^([^ ]+ +){5}//' maps | grep -F "$install/" | grep '\.so' | sort -u | wc -l)"
echo "written under the new HOME and OPTIX_CACHE_PATH:"
find home optix -type f -printf '%s %p\n' | sort -k2
