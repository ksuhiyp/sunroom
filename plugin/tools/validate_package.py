# SPDX-License-Identifier: GPL-2.0-or-later
"""Check export packages against the scene contract (AC-10-1).

    .venv/bin/python plugin/tools/validate_package.py DIR [DIR...]

Each DIR holds one package: a ``*.sh3d_render.json`` and the ``.glb`` its ``gltf.uri`` names. Per package
this checks, and prints one JSON report line for:

* the glTF validator (Khronos ``gltf-validator``, run by ``gltf-validator/validate.mjs`` on Node):
  errors must not exceed TH-14 (``config/thresholds.json``); the line counts its errors and warnings per
  code (``validatorErrorCodes``, ``validatorWarningCodes``) and lists the first few;
* the JSON against ``schema/sh3d_render.schema.json`` (Draft 2020-12);
* ``gltf.sha256`` equals the SHA-256 of the ``.glb`` file;
* a material flagged ``extras.sh3d.windowGlass`` (the glass of a door or window, EX2) has ``extras.sh3d.kind``
  ``"glass"``; the line counts the flagged materials (``windowGlass``). The schema has no glTF material part, so
  this check lives here (Plan 9, decision D1; docs/scene-contract.md sections 2 and 5).

Exit 0 when every package passes, 1 when any fails (or cannot be checked), 2 on a usage error.
Setup: ``npm ci --prefix plugin/tools/gltf-validator`` and ``.venv`` with ``jsonschema``
(CLAUDE.md, Commands). ``node`` comes from PATH, else the newest ``~/.nvm/versions/node/*/bin/node``.
"""
import hashlib
import json
import re
import struct
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
VALIDATE_MJS = TOOLS / "gltf-validator" / "validate.mjs"
SCHEMA = REPO / "schema" / "sh3d_render.schema.json"
THRESHOLDS = REPO / "config" / "thresholds.json"
ERROR_LIMIT_ID = "TH-14"  # glTF validator errors allowed
SEVERITY_ERROR, SEVERITY_WARNING = 0, 1
SHOWN_ISSUES = 20  # issues of severity error or warning listed per package


def allowed_validator_errors():
    with THRESHOLDS.open(encoding="utf-8") as f:
        return json.load(f)["thresholds"][ERROR_LIMIT_ID]["value"]


def version_key(node_path):
    """Sort key for ~/.nvm/versions/node/vMAJOR.MINOR.PATCH/bin/node: highest version number, not lexical."""
    numbers = re.findall(r"\d+", node_path.parents[1].name)
    return tuple(int(n) for n in numbers)


def find_node():
    on_path = shutil.which("node")
    if on_path:
        return on_path
    candidates = sorted((Path.home() / ".nvm" / "versions" / "node").glob("*/bin/node"), key=version_key)
    if candidates:
        return str(candidates[-1])
    raise RuntimeError("node not found: put it on PATH or install one with nvm")


def sha256_of(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def run_gltf_validator(node, glb):
    """The validator's JSON report for one .glb."""
    done = subprocess.run(
        [node, str(VALIDATE_MJS), str(glb)],
        capture_output=True, text=True, encoding="utf-8", timeout=300,
    )
    if done.returncode != 0:
        raise RuntimeError("validate.mjs exited %d: %s" % (done.returncode, (done.stderr or done.stdout).strip()))
    lines = done.stdout.strip().splitlines()
    if len(lines) != 1:
        raise RuntimeError("validate.mjs printed %d lines, expected one report" % len(lines))
    return json.loads(lines[0])


GLB_MAGIC, GLB_JSON_CHUNK = 0x46546C67, 0x4E4F534A


def glb_json(glb):
    """The JSON chunk of a .glb, parsed."""
    data = glb.read_bytes()
    magic, _version, _length = struct.unpack_from("<III", data, 0)
    chunk_length, chunk_type = struct.unpack_from("<II", data, 12)
    if magic != GLB_MAGIC or chunk_type != GLB_JSON_CHUNK:
        raise ValueError("%s is not a .glb with a JSON chunk first" % glb.name)
    return json.loads(data[20:20 + chunk_length].decode("utf-8"))


def window_glass_problems(gltf):
    """(how many materials carry ``extras.sh3d.windowGlass``, a problem for each that is not glass). A material, its
    ``extras`` or its ``extras.sh3d`` that is present and not an object is a problem of that material too (named, with
    its type), not an error of the check; an absent or empty one is no flag."""
    count, problems = 0, []
    for index, material in enumerate(gltf.get("materials", [])):
        if material and not isinstance(material, dict):
            problems.append("material %d: is a %s, not an object" % (index, type(material).__name__))
            continue
        extras = (material or {}).get("extras")
        if extras and not isinstance(extras, dict):
            problems.append("material %d: extras is a %s, not an object" % (index, type(extras).__name__))
            continue
        sh3d = (extras or {}).get("sh3d")
        if sh3d and not isinstance(sh3d, dict):
            problems.append("material %d: extras.sh3d is a %s, not an object" % (index, type(sh3d).__name__))
            continue
        if not sh3d or "windowGlass" not in sh3d:
            continue
        count += 1
        if sh3d.get("kind") != "glass" or sh3d.get("windowGlass") is not True:
            problems.append("material %d: windowGlass %r on kind %r; only glass may be flagged, with true"
                            % (index, sh3d.get("windowGlass"), sh3d.get("kind")))
    return count, problems


def check_schema(document, schema_validator):
    errors = sorted(schema_validator.iter_errors(document), key=lambda e: [str(p) for p in e.absolute_path])
    return [
        "/%s: %s" % ("/".join(str(p) for p in e.absolute_path), e.message.splitlines()[0][:200])
        for e in errors[:SHOWN_ISSUES]
    ], len(errors)


def codes_of(messages, severity):
    """How many issues of one severity the validator reported, per code, most frequent first."""
    counts = Counter(m["code"] for m in messages if m["severity"] == severity)
    return dict(counts.most_common())


def check_package(directory, node, schema_validator, allowed_errors):
    """One package's report (a dict); ``ok`` is its verdict."""
    problems = []
    result = {"package": str(directory), "ok": False, "schemaValid": False, "hashOk": False,
              "validatorErrors": None, "problems": problems}
    try:
        jsons = sorted(directory.glob("*.sh3d_render.json"))
        if len(jsons) != 1:
            problems.append("expected one *.sh3d_render.json, found %d" % len(jsons))
            return result
        with jsons[0].open(encoding="utf-8") as f:
            document = json.load(f)

        schema_errors, schema_error_count = check_schema(document, schema_validator)
        result["schemaValid"] = schema_error_count == 0
        problems.extend("schema " + message for message in schema_errors)

        gltf = document.get("gltf") if isinstance(document, dict) else None
        uri = gltf.get("uri") if isinstance(gltf, dict) else None
        if not isinstance(uri, str) or Path(uri).name != uri:
            problems.append("gltf.uri is not a file name next to the JSON: %r" % (uri,))
            return result
        glb = directory / uri
        if not glb.is_file():
            problems.append("%s does not exist" % uri)
            return result

        actual = sha256_of(glb)
        result["hashOk"] = actual == gltf.get("sha256")
        if not result["hashOk"]:
            problems.append("gltf.sha256 is %s, the file's is %s" % (gltf.get("sha256"), actual))

        result["windowGlass"], glass_problems = window_glass_problems(glb_json(glb))
        problems.extend(glass_problems)

        report = run_gltf_validator(node, glb)
        issues = report["issues"]
        result["validatorVersion"] = report.get("validatorVersion")
        result["validatorErrors"] = issues["numErrors"]
        result["validatorWarnings"] = issues["numWarnings"]
        result["validatorInfos"] = issues["numInfos"]
        result["validatorHints"] = issues["numHints"]
        messages = issues.get("messages", [])
        result["validatorIssues"] = [
            {"severity": m["severity"], "code": m["code"], "message": m["message"], "pointer": m.get("pointer")}
            for m in messages if m["severity"] <= SEVERITY_WARNING
        ][:SHOWN_ISSUES]
        result["validatorNotes"] = sorted({m["code"] for m in messages if m["severity"] > SEVERITY_WARNING})
        result["validatorErrorCodes"] = codes_of(messages, SEVERITY_ERROR)
        result["validatorWarningCodes"] = codes_of(messages, SEVERITY_WARNING)
        if issues["numErrors"] > allowed_errors:
            problems.append("%d glTF validator errors, %s allows %s" % (issues["numErrors"], ERROR_LIMIT_ID, allowed_errors))
        if issues.get("truncated"):
            problems.append("the validator report is truncated")
        result["ok"] = not problems
    except Exception as e:  # a package that cannot be checked is a failed package, with the reason in its report
        problems.append("%s: %s" % (type(e).__name__, e))
    return result


def main(argv):
    if not argv:
        print("usage: validate_package.py DIR [DIR...]", file=sys.stderr)
        return 2
    with SCHEMA.open(encoding="utf-8") as f:
        schema_validator = Draft202012Validator(json.load(f))
    allowed_errors = allowed_validator_errors()
    try:
        node = find_node()
    except RuntimeError as e:
        print("validate_package.py: %s" % e, file=sys.stderr)
        return 1
    all_ok = True
    for name in argv:
        result = check_package(Path(name), node, schema_validator, allowed_errors)
        print(json.dumps(result), flush=True)
        all_ok = all_ok and result["ok"]
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
