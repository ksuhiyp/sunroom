# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The settings ledger's check (BL-135; Phase 2 Plan 9 part 3, spec 2026-12-06 §3): `config/settings-ledger.json`
holds one record per renderer setting, with its group (1 translation, 2 photo stage, 3 noise against time, 4 fitted,
5 not a render setting) and its source. The check finds, one line each:

- a leaf of `config/tunables.json` no record covers, or two records cover (a record's `key` covers every leaf equal to
  it or under it as a dotted prefix, so `checks` covers all of `checks.*`), a record whose key names no tunable, and a
  tunables record whose `value` is not the tunable's;
- a module-level number or switch of the renderer (`render-core/sunroom_render`: an assignment at module level, or in a
  module-level `if` or `try`, whose value is made of numbers only, `_is_number`) with no `code:` record, and a `code:` record whose name is gone
  or whose literal value differs;
- a record without a source, with a field outside the record's fields or a value outside its field's choices, and a
  group-4 record without its default, the default's source, `fittedOn`, `family` or `scope`, or not rendered off, and a
  group-4 record whose verdict is "dropped" and whose `value` is not its `default` (the tunable's own value is held to
  `value` by the first check, so it is the default too).

Standard library only (`json`, `ast`, `pathlib`), so the build runs it with the repo's .venv. CLI: `python
plugin/tools/settings_ledger.py [--ledger F] [--tunables F]`, one problem per line and exit 1, or exit 0 silently."""
import argparse
import ast
import json
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LEDGER = REPO / "config" / "settings-ledger.json"
TUNABLES = REPO / "config" / "tunables.json"
PACKAGE = REPO / "render-core" / "sunroom_render"

FIELDS = ("key", "where", "side", "group", "value", "default", "defaultSource", "source", "fittedOn", "test",
          "verdict", "evidence")
GROUP4_FIELDS = ("family", "scope")
SIDES = ("render", "export")
GROUPS = (1, 2, 3, 4, 5)
TESTS = ("off-run", "none")
VERDICTS = (None, "kept", "dropped", "kept-feature")
SCOPES = ("all", "day", "night")
CODE = "code:"


def load_json(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load(path) -> list[dict]:
    """The ledger's records."""
    return load_json(path)["records"]


def known_homes(repo: Path) -> tuple[set[str], bool]:
    """(the home ids `fittedOn` may name, whether that list is complete): golden/scenes.json's always, and
    golden/local-scenes.json's when it is there. It is git-ignored, so a fresh clone or a worktree may lack it: then the
    list is incomplete, and an id not in scenes.json may be a local home, so it is not reported."""
    homes = {scene["id"] for scene in load_json(repo / "golden" / "scenes.json")["scenes"]}
    local = repo / "golden" / "local-scenes.json"
    if local.is_file():
        homes |= {scene["id"] for scene in load_json(local)["scenes"]}
    return homes, local.is_file()


def dumps(description: str, records: list[dict]) -> str:
    """The ledger file's text: the description, then one record per line (the file's own format, so a verdict written by
    the settings review is a one-line diff)."""
    lines = ",\n".join("    " + json.dumps(rec, ensure_ascii=False) for rec in records)
    return ('{\n  "description": ' + json.dumps(description, ensure_ascii=False) + ',\n  "records": [\n' + lines
            + "\n  ]\n}\n")


def save(path, records: list[dict], description: str | None = None) -> None:
    """Writes the ledger `records` to `path` in the file's own format, whole or not at all (a temporary file beside it,
    then a replace). `description` defaults to the file's own."""
    path = Path(path)
    if description is None:
        description = load_json(path)["description"]
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp") as file:
        file.write(dumps(description, records))
    os.replace(file.name, path)


def _leaves(tree: dict, path: tuple = ()) -> list[tuple]:
    """Every leaf of a tunables tree as its path of keys (a key may itself hold a dot: `sky.elevationFactors` "0.1")."""
    found = []
    for name, value in tree.items():
        if isinstance(value, dict):
            found += _leaves(value, path + (name,))
        else:
            found.append(path + (name,))
    return found


def _subtree(tree: dict, key: str):
    """The tunable a dotted key names (keys with dots inside matched whole), or KeyError."""
    if key in tree:
        return tree[key]
    for name, value in tree.items():
        if isinstance(value, dict) and key.startswith(name + "."):
            try:
                return _subtree(value, key[len(name) + 1:])
            except KeyError:
                continue
    raise KeyError(key)


NUMERIC_MODULES = ("math", "np", "numpy")


def _is_number(node) -> bool:
    """A value made of numbers only: a number or a bool (a switch) constant, `math.*` names, arithmetic and signs of
    those, tuples and lists of them, and `math.*` / `np.*` calls on them (`np.array([...], dtype=np.float32)`)."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, (int, float))  # bool is an int: a switch counts
    if isinstance(node, ast.UnaryOp):
        return _is_number(node.operand)
    if isinstance(node, ast.BinOp):
        return _is_number(node.left) and _is_number(node.right)
    if isinstance(node, (ast.Tuple, ast.List)):
        return bool(node.elts) and all(_is_number(element) for element in node.elts)
    if isinstance(node, ast.Attribute):
        return isinstance(node.value, ast.Name) and node.value.id == "math"
    if isinstance(node, ast.Call):
        func = node.func
        return (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)
                and func.value.id in NUMERIC_MODULES and bool(node.args)
                and all(_is_number(argument) for argument in node.args)
                and all(keyword.arg == "dtype" or _is_number(keyword.value) for keyword in node.keywords))
    return False


def _module_statements(body: list) -> list:
    """The module-level statements, those inside a module-level `if` or `try` included."""
    found = []
    for statement in body:
        if isinstance(statement, ast.If):
            found += _module_statements(statement.body + statement.orelse)
        elif isinstance(statement, ast.Try):
            found += _module_statements(statement.body + statement.orelse + statement.finalbody
                                        + [inner for handler in statement.handlers for inner in handler.body])
        else:
            found.append(statement)
    return found


def _plain(value):
    """Tuples as lists, so a literal compares with its JSON form."""
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    return value


def _module_names(package_dir: Path) -> dict[str, dict[str, object]]:
    """Per module (`sunroom_render.<module>`): every name assigned at module level, with its literal value when it has
    one, and the subset whose value is a number (`numbers`)."""
    modules = {}
    for path in sorted(package_dir.rglob("*.py")):
        parts = path.relative_to(package_dir).with_suffix("").parts
        module = ".".join((package_dir.name,) + parts)
        assigned, numbers = {}, set()
        for statement in _module_statements(ast.parse(path.read_text(encoding="utf-8")).body):
            if isinstance(statement, ast.Assign):
                targets, value = statement.targets, statement.value
            elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
                targets, value = [statement.target], statement.value
            else:
                continue
            for target in targets:
                if isinstance(target, ast.Name):
                    pairs = [(target.id, value)]
                elif isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple) \
                        and len(target.elts) == len(value.elts):
                    pairs = [(t.id, v) for t, v in zip(target.elts, value.elts) if isinstance(t, ast.Name)]
                else:
                    continue
                for name, node in pairs:
                    try:
                        assigned[name] = _plain(ast.literal_eval(node))
                    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                        assigned[name] = None  # computed: present, no literal to compare
                    if _is_number(node):
                        numbers.add(name)
        modules[module] = {"assigned": assigned, "numbers": numbers}
    return modules


def _record_problems(rec: dict, homes: set[str] | None, complete: bool) -> list[str]:
    name = rec.get("key", "?")
    found = []
    group = rec.get("group")
    allowed = FIELDS + (GROUP4_FIELDS if group == 4 else ())
    for field in FIELDS:
        if field not in rec:
            found.append(f"{name}: no `{field}`")
    for field in rec:
        if field not in allowed:
            found.append(f"{name}: `{field}` is not a field of a group-{group} record")
    if not isinstance(rec.get("key"), str) or not rec.get("key"):
        found.append(f"{name}: `key` must be a non-empty string")
    where = rec.get("where")
    if where != "tunables" and not (isinstance(where, str) and where.startswith(CODE + PACKAGE.name + ".")):
        found.append(f"{name}: `where` must be \"tunables\" or \"code:{PACKAGE.name}.<module>.<NAME>\", not {where!r}")
    if rec.get("side") not in SIDES:
        found.append(f"{name}: `side` must be one of {SIDES}, not {rec.get('side')!r}")
    if group not in GROUPS or isinstance(group, bool):
        found.append(f"{name}: `group` must be 1 to 5, not {group!r}")
    if not isinstance(rec.get("source"), str) or not rec["source"].strip():
        found.append(f"{name}: no `source`")
    if rec.get("test") not in TESTS:
        found.append(f"{name}: `test` must be one of {TESTS}, not {rec.get('test')!r}")
    if rec.get("verdict") not in VERDICTS:
        found.append(f"{name}: `verdict` must be one of {VERDICTS}, not {rec.get('verdict')!r}")
    fitted_on = rec.get("fittedOn")
    if fitted_on is not None:
        if not isinstance(fitted_on, list) or not all(isinstance(home, str) for home in fitted_on):
            found.append(f"{name}: `fittedOn` must be a list of home ids or null")
        elif homes is not None and complete:
            found += [f"{name}: `fittedOn` names {home!r}, not a home of golden/scenes.json or golden/local-scenes.json"
                      for home in fitted_on if home not in homes]
    if group == 4:
        if "default" in rec and rec["default"] is None:
            found.append(f"{name}: a group-4 record needs its `default`")
        if not isinstance(rec.get("defaultSource"), str) or not rec["defaultSource"].strip():
            found.append(f"{name}: a group-4 record needs its `defaultSource`")
        if not isinstance(rec.get("family"), str) or not rec["family"].strip():
            found.append(f"{name}: a group-4 record needs its `family`")
        if rec.get("scope") not in SCOPES:
            found.append(f"{name}: a group-4 record's `scope` must be one of {SCOPES}, not {rec.get('scope')!r}")
        if rec.get("verdict") == "dropped" and "default" in rec and rec.get("value") != rec["default"]:
            found.append(f"{name}: dropped, so its value must be its default {rec['default']!r}, not "
                         f"{rec.get('value')!r}")
        if rec.get("verdict") != "kept-feature" and rec.get("test") != "off-run":
            found.append(f"{name}: a group-4 record is rendered off (`test` \"off-run\") unless its verdict is "
                         f"\"kept-feature\"")
    elif rec.get("test") != "none":
        found.append(f"{name}: only a group-4 record is rendered off (`test` \"none\" for group {group})")
    return found


def problems(ledger: list[dict], tunables: dict, package_dir: Path, homes: set[str] | None = None,
             homes_complete: bool = True) -> list[str]:
    """Every problem of the ledger against the tunables and the renderer's package, one line each; empty when valid.
    `homes`, when given, are the ids `fittedOn` may name; when not `homes_complete` (no golden/local-scenes.json) an id
    outside them is not reported, since it may be a local home."""
    found = []
    for rec in ledger:
        found += _record_problems(rec, homes, homes_complete)

    # every tunables leaf covered exactly once; every tunables record names a tunable and holds its value
    covering: dict[tuple, list[str]] = {leaf: [] for leaf in _leaves(tunables)}
    for rec in ledger:
        if rec.get("where") != "tunables" or not isinstance(rec.get("key"), str):
            continue
        key = rec["key"]
        try:
            value = _subtree(tunables, key)
        except KeyError:
            found.append(f"{key}: names no tunable of config/tunables.json")
            continue
        if "value" in rec and rec["value"] != value:
            found.append(f"{key}: `value` {rec['value']!r} is not the tunable's {value!r}")
        for leaf in covering:
            if any(".".join(leaf[:size]) == key for size in range(1, len(leaf) + 1)):
                covering[leaf].append(key)
    for leaf, keys in covering.items():
        dotted = ".".join(leaf)
        if not keys:
            found.append(f"{dotted}: a tunable with no ledger record")
        elif len(keys) > 1:
            found.append(f"{dotted}: covered by {len(keys)} records ({', '.join(keys)})")

    # every module-level number has a code: record; every code: record names a module-level name
    modules = _module_names(Path(package_dir))
    recorded = {}
    for rec in ledger:
        where = rec.get("where")
        if not (isinstance(where, str) and where.startswith(CODE)):
            continue
        dotted = where[len(CODE):]
        module, _, name = dotted.rpartition(".")
        if dotted in recorded:
            found.append(f"{dotted}: two code records ({recorded[dotted]}, {rec.get('key')})")
            continue
        recorded[dotted] = rec.get("key")
        assigned = modules.get(module, {}).get("assigned", {})
        if name not in assigned:
            found.append(f"{dotted}: a code record ({rec.get('key')}) whose name is not assigned at module level")
        elif assigned[name] is not None and "value" in rec and rec["value"] != assigned[name]:
            found.append(f"{dotted}: `value` {rec['value']!r} is not the code's {assigned[name]!r}")
    for module, names in modules.items():
        for name in sorted(names["numbers"]):
            if f"{module}.{name}" not in recorded:
                found.append(f"{module}.{name}: a module-level number with no ledger record")
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--ledger", default=str(LEDGER))
    parser.add_argument("--tunables", default=str(TUNABLES))
    args = parser.parse_args(argv)
    homes, complete = known_homes(REPO)
    found = problems(load(args.ledger), load_json(args.tunables), PACKAGE, homes=homes, homes_complete=complete)
    for line in found:
        print(line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
