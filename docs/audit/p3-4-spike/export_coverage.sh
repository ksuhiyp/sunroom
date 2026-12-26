#!/usr/bin/env bash
# P3-4 Task 1: export the coverage packages into %LOCALAPPDATA%\Sunroom\compare\p3-4-coverage\<id>\ and check each.
# The SunFlow and YafaRay references of these cases are cached, so this only exports.
#   docs/audit/p3-4-spike/export_coverage.sh
set -euo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
ids=(example7 modern-flat tiny-flat-35m2 alps-hotel example7-lamps-night example7-dof example7-panorama)

local_app=$(cd /mnt/c && powershell.exe -NoProfile -NonInteractive -Command \
  '[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; [Console]::Out.Write($env:LOCALAPPDATA)')
coverage=$(wslpath -u "$local_app")/Sunroom/compare/p3-4-coverage

"$repo/plugin/tools/windows_test.sh" --select ComparisonWinTest --timeout 3600 \
  "-Dsunroom.compare.cases=$(IFS=,; echo "${ids[*]}")"

# The next windows_test.sh run empties windows-out: copy the packages out now.
mkdir -p "$coverage"
for id in "${ids[@]}"; do
  from=$repo/plugin/build/windows-out/compare/$id
  [ -d "$from" ] || { echo "export_coverage: $id: no package in $from" >&2; exit 1; }
  rm -rf "${coverage:?}/$id"
  cp -r "$from" "$coverage/$id"
done

python3 - "$coverage" "${ids[@]}" <<'PY'
import json
import struct
import sys
from pathlib import Path

root, ids = Path(sys.argv[1]), sys.argv[2:]


def package(case):
    found = list((root / case).glob("*.sh3d_render.json"))
    if len(found) != 1:
        sys.exit(f"export_coverage: {case}: {len(found)} .sh3d_render.json files")
    render = json.loads(found[0].read_text(encoding="utf-8"))
    glb = (root / case / render["gltf"]["uri"]).read_bytes()
    length = struct.unpack_from("<I", glb, 12)[0]  # the first chunk of a .glb is its JSON
    return render, json.loads(glb[20:20 + length])


def mirrors(gltf):
    return [m.get("name", "?") for m in gltf.get("materials", [])
            if m.get("extras", {}).get("sh3d", {}).get("kind") == "mirror"]


failed = False
for case in ids:
    render, gltf = package(case)
    lights = render["lights"]
    sun = render["environment"]["sun"]["enabled"]
    print(f"{case}: sun {'on' if sun else 'off'}, lights "
          + ", ".join(f"{k} {len(v)}" for k, v in lights.items() if k != "calibration")
          + f", mirror materials {len(mirrors(gltf))}, lens {render['camera'].get('lens')}, "
          + f"{render['image']['width']}x{render['image']['height']}")
    problem = None
    if case == "modern-flat" and not lights.get("ceiling"):
        problem = "lights holds no ceiling light"
    if case == "tiny-flat-35m2" and not mirrors(gltf):
        problem = "no mirror material"
    if case == "example7-lamps-night" and (sun or not (lights.get("point") or lights.get("mesh"))):
        problem = "the sun is on, or no lamp is on"
    if problem:
        print(f"export_coverage: {case}: {problem}", file=sys.stderr)
        failed = True
sys.exit(1 if failed else 0)
PY
echo "export_coverage: ${#ids[@]} packages in $coverage"
