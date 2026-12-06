# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The settings review: every fitted setting of the ledger rendered at its default beside today's (BL-135; Phase 2
Plan 9 part 3, spec 2026-12-06 §5.2).

    render-core/.venv/bin/python plugin/tools/settings_review.py init [--folder F] [--family NAME] SOURCE
    render-core/.venv/bin/python plugin/tools/settings_review.py run --folder F [--families A,B] [--extra NAME=FILE]...

`init` copies every `SOURCE/<case>/` (the package, its `.glb` and `case.json`, as `ComparisonWinTest` leaves them in
`plugin/build/windows-out/compare`) into `F/packages/<case>/` and prints `F`. `F` is a new
`%LOCALAPPDATA%\\Sunroom\\compare\\settings-<yyyyMMdd-HHmmss>\\` unless `--folder` names one; a second `init` adds the
cases of another export (the pack's, then the review homes') and never replaces a case `F` holds. With `--family NAME`
the cases go to `F/packages-<NAME>/` instead: the export for a family the exporter clamps (below).

`run` renders, one `compare.py` run each and in this order, the baseline (today's settings), `seed` (the baseline again
with `--seed 7`: how far two seeds of the same setting differ), each fitted family of the ledger (`--families` names
some) and each `--extra NAME=FILE` (an override file of dotted keys, empty allowed). A run is

    compare.py --cases-root <packages> --cases <the cases of its scope> [--tunables <override>] [--seed N]
        --tag settings-<name>

followed by `compare.py --summary <that run> [--previous <the baseline's run>]`, whose JSON goes to
`F/runs/<name>.summary.json`.

A **fitted family** is the group-4 records of `config/settings-ledger.json` with test `off-run` and one `family`; its
override file, `F/overrides/<family>.json`, sets each member to its `default`, leaving out a member whose default is
today's value (an inert one, recorded at its value, R8). Its scope picks the cases by the package's
`environment.sun.enabled`: `night` the sun off, `day` the sun on, `all` every case. Every override key is checked
against `config/tunables.json` (`sunroom_render.config.merge_overrides`) before the first render: a misspelt key, a
dict value (a leaf only: a dict would replace its branch unchecked) or a family whose defaults all equal today's
values stops the review with the key or family named. A family whose keys are the package's own (`PACKAGE_KEYS`:
`sky.textureGain`, the exporter's gain, which the renderer does not read) renders `F/packages-<family>/`, the cases with
a sky texture copied by `package_copy` with `environment.sky.texture.gain` changed, and gets no `--tunables`. The family
is applied by its keys, not by the ledger's `side`.

A family with a key in `EXPORT_CLAMPED` (`roughnessFloor`, R9) is clamped twice: by the exporter, into the glb's
roughnessFactor, and by the renderer (`materials.py`). `--tunables` alone cannot undo the exporter's clamp (the
unclamped value is not in the package), so such a family renders packages exported with the key at its default, in
`F/packages-<family>/` (and still with its `--tunables`, so the renderer's clamp is off too):
`windows_test.sh --select ComparisonWinTest -Dsunroom.compare.exportOverrides=roughnessFloor=0` (and again with
`-Dsunroom.compare.review=true`), each followed by `init --folder F --family roughness-floor
plugin/build/windows-out/compare`. `init --family` checks every case's `case.json` `exportOverrides`; `run` refuses
the family, before any render, while `packages-<family>/` is missing or lacks a case of the family's scope.

`F/review.json` is `{"runs": {<name>: {"run": <WSL path of the run folder, null when compare.py printed none>,
"status": "complete" | "incomplete", "failedCases": [...], "override": {...}, "cases": [...]}}}` (other top-level keys,
such as a later `threshold`, are kept). A run is `complete` only when `compare.py` printed its JSON and every case of
its scope has `<run>/<case>/gpu/final.png`; `run` again skips complete runs (checked on disk, not on the file's word),
reruns the others, and summarises a complete run whose summary is missing without rendering it again. The file is
replaced whole after every run, so a run cut short leaves it readable."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import compare
import settings_ledger
from sunroom_render.config import load_overrides, merge_overrides

REPO = Path(__file__).resolve().parents[2]
LEDGER = REPO / "config" / "settings-ledger.json"
TUNABLES = compare.TUNABLES
COMPARE = Path(__file__).with_name("compare.py")
SEED = 7  # the seed run's `--seed`: any number but LuxCore's own default; the rule's noise floor is measured with it
SCOPES = ("all", "day", "night")
PACKAGES = "packages"
OVERRIDES = "overrides"
RUNS = "runs"
REVIEW = "review.json"
PACKAGE_KEYS = {"sky.textureGain"}  # ledger keys the exporter writes into the package: applied by `package_copy`
RESERVED = ("baseline", "seed")  # run names that are not families
EXPORT_CLAMPED = {"roughnessFloor"}  # ledger keys the exporter applies too (R9): the family needs a re-exported package


class ReviewError(Exception):
    pass


Runner = Callable[[list[str]], tuple[int, str]]  # compare.py's arguments -> (its exit code, its stdout)


def log(message):
    print("settings_review: " + message, file=sys.stderr, flush=True)


def run_compare(argv: list[str]) -> tuple[int, str]:
    """Runs compare.py with `argv` and returns (exit code, stdout). Its progress (stderr) goes straight to the console:
    a review is hours long. compare.py exits 1 for a failed case or a failed mark and still prints its JSON."""
    done = subprocess.run([sys.executable, str(COMPARE), *argv], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL,
                          text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    return done.returncode, done.stdout


def write_json(path: Path, data) -> None:
    """Writes `path` whole or not at all: a temporary file beside it, then a replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp") as file:
        file.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.replace(file.name, path)


# ---- init ----

def needs_reexport(members: list[dict]) -> bool:
    """Whether a family's run needs packages exported with its keys at their defaults (`EXPORT_CLAMPED`)."""
    return any(member["key"] in EXPORT_CLAMPED for member in members)


def export_flags(members: list[dict]) -> str:
    """`-Dsunroom.compare.exportOverrides`'s value for a family: `KEY=DEFAULT` for each of its exporter-clamped keys."""
    return ",".join(f"{member['key']}={json.dumps(member['default'])}" for member in members
                    if member["key"] in EXPORT_CLAMPED)


def reexport_steps(name: str, members: list[dict], folder: Path) -> str:
    """What to do for a family whose packages are missing."""
    return (f"export with `plugin/tools/windows_test.sh --select ComparisonWinTest "
            f"-Dsunroom.compare.exportOverrides={export_flags(members)}` (and again with -Dsunroom.compare.review=true "
            f"for the review homes), then `settings_review.py init --folder {folder} --family {name} "
            f"plugin/build/windows-out/compare` after each; or run the other families only, with --families")


def _reexport_family(family: str, ledger: list[dict]) -> list[dict]:
    """The records of a family `init --family` may copy packages for. ReviewError for one that is not a family or whose
    run needs no re-export."""
    fitted = fitted_families(ledger)
    if family not in fitted:
        raise ReviewError(f"no such family: {family}; the families that need a re-export: "
                          f"{', '.join(name for name, members in fitted.items() if needs_reexport(members)) or 'none'}")
    if not needs_reexport(fitted[family]):
        raise ReviewError(f"{family}: its run needs no re-export (no key of it is in EXPORT_CLAMPED): "
                          "init copies the pack into packages/")
    return fitted[family]


def init(source: Path, folder: Path, family: str | None = None, ledger: list[dict] | None = None) -> list[str]:
    """Copies every `source/<case>/` that holds a case.json into `folder/packages/<case>/` and returns the case names.
    With `family` (a family of `ledger`, default the repo's, that needs a re-export) the cases go to
    `folder/packages-<family>/`, after each case's `exportOverrides` (case.json) is checked to hold the family's
    exporter-clamped keys at their defaults. ReviewError, with nothing copied, when `source` holds no case, `folder`
    already holds one of them, the family cannot take them or a case was exported without the overrides."""
    members = None
    if family is not None:
        members = _reexport_family(family, settings_ledger.load(LEDGER) if ledger is None else ledger)
    cases = sorted(path.parent for path in Path(source).glob("*/case.json"))
    if not cases:
        raise ReviewError(f"no case in {source} (no <case>/case.json): run ComparisonWinTest first")
    if members is not None:
        _check_exported_with(cases, family, members)
    target = Path(folder) / (PACKAGES if family is None else f"{PACKAGES}-{family}")
    held = [case.name for case in cases if (target / case.name).exists()]
    if held:
        raise ReviewError(f"{', '.join(held)} already in {target}: init never replaces a case (delete the folder to "
                          "copy it again)")
    target.mkdir(parents=True, exist_ok=True)
    for case in cases:
        staging = Path(folder) / f".copying-{case.name}"  # beside packages/, so a cut copy is never read as a case
        shutil.rmtree(staging, ignore_errors=True)
        shutil.copytree(case, staging)
        os.replace(staging, target / case.name)
    return [case.name for case in cases]


def _check_exported_with(cases: list[Path], family: str, members: list[dict]) -> None:
    """Every case's case.json says the exporter ran with the family's exporter-clamped keys at their defaults."""
    wanted = {member["key"]: member["default"] for member in members if member["key"] in EXPORT_CLAMPED}
    for case in cases:
        given = json.loads((case / "case.json").read_text(encoding="utf-8")).get("exportOverrides") or {}
        for key, default in wanted.items():
            if given.get(key) != default:
                raise ReviewError(f"{case.name}: case.json has exportOverrides {given} but {family} needs "
                                  f"{key}={default}: export with "
                                  f"-Dsunroom.compare.exportOverrides={export_flags(members)}")


def default_folder() -> Path:
    local = compare.powershell("[Console]::Out.Write($env:LOCALAPPDATA)")
    return compare.wsl_path(local) / "Sunroom" / "compare" / time.strftime("settings-%Y%m%d-%H%M%S")


# ---- the cases ----

@dataclass
class ReviewCase:
    id: str
    folder: Path  # packages/<case>
    sun: bool  # environment.sun.enabled: a day case
    sky_texture: bool  # environment.sky.texture: a sky picture the package's own gain scales


def read_review_cases(packages: Path) -> list[ReviewCase]:
    """The cases under `packages` (compare.py's own reading of them), with what a scope needs of each package."""
    try:
        found = compare.read_cases(Path(packages), convert=Path)
    except RuntimeError as error:
        raise ReviewError(str(error)) from error
    if not found:
        raise ReviewError(f"no case in {packages}: run `settings_review.py init` first")
    cases = []
    for case in found:
        environment = json.loads(case.package.read_text(encoding="utf-8")).get("environment") or {}
        try:
            sun = bool(environment["sun"]["enabled"])
        except (KeyError, TypeError):
            raise ReviewError(f"{case.id}: {case.package.name} has no environment.sun.enabled") from None
        cases.append(ReviewCase(case.id, case.package.parent, sun, bool((environment.get("sky") or {}).get("texture"))))
    return cases


def in_scope(scope: str, cases: list[ReviewCase]) -> list[ReviewCase]:
    if scope not in SCOPES:
        raise ReviewError(f"scope {scope!r} is not one of {', '.join(SCOPES)}")
    return [case for case in cases if scope == "all" or case.sun == (scope == "day")]


def package_copy(src: Path, dst: Path, gain: float) -> None:
    """Writes the case folder `src` to `dst` with the package's `environment.sky.texture.gain` set to `gain` and nothing
    else changed: the other files are copied byte for byte, `src` is only read, and a folder already at `dst` is written
    over. ReviewError when the package has no sky texture."""
    src, dst = Path(src), Path(dst)
    packages = sorted(src.glob("*.sh3d_render.json"))
    if len(packages) != 1:
        raise ReviewError(f"{src} holds {len(packages)} packages, not one")
    package = json.loads(packages[0].read_text(encoding="utf-8"))
    texture = ((package.get("environment") or {}).get("sky") or {}).get("texture")
    if not texture:
        raise ReviewError(f"{src.name}: the package has no sky texture (environment.sky.texture): "
                          "its gain cannot change")
    texture["gain"] = float(gain)
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if item.is_file() and item != packages[0]:
            shutil.copy2(item, dst / item.name)
    text = json.dumps(package, ensure_ascii=False, separators=(",", ":"))
    (dst / packages[0].name).write_text(text, encoding="utf-8")


# ---- the families and their overrides ----

def fitted_families(ledger: list[dict]) -> dict[str, list[dict]]:
    """The ledger's families to render off: the records of group 4 with test `off-run`, by family, in ledger order."""
    families: dict[str, list[dict]] = {}
    for rec in ledger:
        if rec.get("group") == 4 and rec.get("test") == "off-run":
            families.setdefault(rec["family"], []).append(rec)
    return families


def _leaf(name: str, key: str, value) -> None:
    if isinstance(value, dict):
        raise ReviewError(f"{name}: {key!r}: an override must be a leaf (a number or a switch), not a dict: "
                          "merge_overrides does not check inside a whole dict")


def _differs(tunables: dict, overrides: dict) -> bool:
    """Whether `overrides` changes any tunable. ValueError, naming the key, for a key tunables.json has not."""
    return merge_overrides(tunables, overrides) != tunables


def family_override(name: str, members: list[dict], tunables: dict) -> dict:
    """The override of a family: each member's `default` at its key, but for the members whose default is today's value
    (R8: they are recorded at their value and cannot differ). ReviewError, naming the family or the key, for a member
    key that is not a tunable, a default that is a dict, a family whose members have different scopes, or one whose
    defaults are all today's values."""
    scopes = {member["scope"] for member in members}
    if len(scopes) != 1:
        raise ReviewError(f"{name}: its records have different scopes ({', '.join(sorted(scopes))}): "
                          "one family, one scope")
    override = {}
    for member in members:
        key, default = member["key"], member["default"]
        _leaf(name, key, default)
        try:
            differs = _differs(tunables, {key: default})
        except ValueError as error:
            raise ReviewError(f"{name}: {error}") from error
        if differs:
            override[key] = default
    if not override:
        raise ReviewError(f"{name}: default equals today: nothing to test")
    return override


def extra_override(name: str, path: Path, tunables: dict) -> dict:
    """An `--extra` run's override file, checked as a family's is: it is used as it stands (no key is left out), and an
    empty file is allowed (the base run of Task 14) while a file that changes nothing is not."""
    try:
        override = load_overrides(path)
    except ValueError as error:
        raise ReviewError(f"{name}: {error}") from error
    for key, value in override.items():
        _leaf(name, key, value)
    try:
        differs = _differs(tunables, override)
    except ValueError as error:
        raise ReviewError(f"{name}: {path}: {error}") from error
    if override and not differs:
        raise ReviewError(f"{name}: default equals today: nothing to test")
    return override


# ---- the runs ----

@dataclass
class Spec:
    name: str
    kind: str  # baseline | seed | tunables | package | extra
    cases: list[ReviewCase]
    seed: int | None = None
    members: list[dict] = field(default_factory=list)  # a family's ledger records
    file: Path | None = None  # an extra's override file
    reexport: bool = False  # renders packages-<name>/, exported with the family's keys at their defaults (R9)

    @property
    def ids(self) -> list[str]:
        return [case.id for case in self.cases]


def build_specs(cases: list[ReviewCase], fitted: dict[str, list[dict]], chosen: list[str],
                extras: dict[str, Path]) -> list[Spec]:
    """The runs in order: baseline, seed, the chosen families, the extras."""
    unknown = [name for name in chosen if name not in fitted]
    if unknown:
        raise ReviewError(f"no such family: {', '.join(unknown)}; the ledger's families: {', '.join(fitted)}")
    taken = set(RESERVED) | set(fitted)
    for name in extras:
        if not compare.TAG_PATTERN.fullmatch(name) or name in taken:
            raise ReviewError(f"--extra name {name!r}: one word of letters, digits, '.', '_' and '-' that is not a "
                              f"family or one of {', '.join(RESERVED)}")
    specs = [Spec("baseline", "baseline", cases), Spec("seed", "seed", cases, seed=SEED)]
    for name in chosen:
        members = fitted[name]
        scoped = in_scope(members[0]["scope"], cases)
        package = any(member["key"] in PACKAGE_KEYS for member in members)
        if package:
            scoped = [case for case in scoped if case.sky_texture]
        if not scoped:
            raise ReviewError(f"{name}: no case in the {members[0]['scope']} scope"
                              + (" with a sky texture" if package else ""))
        specs.append(Spec(name, "package" if package else "tunables", scoped, members=members,
                          reexport=needs_reexport(members)))
    specs += [Spec(name, "extra", cases, file=Path(path)) for name, path in extras.items()]
    return specs


def resolve_override(spec: Spec, tunables: dict, folder: Path) -> dict:
    """What a run changes, checked against the tunables, and for a family that needs a re-export its packages checked in
    `folder` (ReviewError, nothing rendered yet, when it cannot apply)."""
    if spec.kind in ("baseline", "seed"):
        return {}
    if spec.kind == "extra":
        return extra_override(spec.name, spec.file, tunables)
    keys = {member["key"] for member in spec.members}
    if spec.kind == "package" and not keys <= PACKAGE_KEYS:
        raise ReviewError(f"{spec.name}: holds both package keys ({', '.join(sorted(keys & PACKAGE_KEYS))}) and "
                          f"renderer keys ({', '.join(sorted(keys - PACKAGE_KEYS))}): one run cannot apply both")
    override = family_override(spec.name, spec.members, tunables)
    if spec.reexport:
        _check_reexported(spec, folder)
    return override


def _check_reexported(spec: Spec, folder: Path) -> None:
    """`packages-<family>/` holds every case of the family's scope (`init --family` put them there)."""
    root = folder / f"{PACKAGES}-{spec.name}"
    steps = reexport_steps(spec.name, spec.members, folder)
    if not root.is_dir():
        raise ReviewError(f"{spec.name}: its keys are applied by the exporter, so it renders packages exported with "
                          f"{export_flags(spec.members)}, and {root} is missing: {steps}")
    try:
        held = {case.id for case in compare.read_cases(root, convert=Path)}
    except RuntimeError as error:
        raise ReviewError(f"{root}: {error}") from error
    lacking = [case for case in spec.ids if case not in held]
    if lacking:
        raise ReviewError(f"{spec.name}: {root} lacks {', '.join(lacking)}: {steps}")


def load_review(folder: Path) -> dict:
    path = Path(folder) / REVIEW
    if not path.is_file():
        return {"runs": {}}
    try:
        review = json.loads(path.read_text(encoding="utf-8"))
        review.setdefault("runs", {})
    except (ValueError, AttributeError) as error:
        raise ReviewError(f"{path} is not a review file: {error}") from error
    return review


def is_complete(entry: dict | None, spec: Spec) -> bool:
    """Whether a run's record still holds: complete, for these cases, with every final.png on disk."""
    if not entry or entry.get("status") != "complete" or not entry.get("run"):
        return False
    if sorted(entry.get("cases", [])) != sorted(spec.ids):
        return False
    return all((Path(entry["run"]) / case / "gpu" / "final.png").is_file() for case in spec.ids)


def _printed_json(text: str) -> dict | None:
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def run_review(folder: Path, runner: Runner, ledger: list[dict], tunables: dict, families: list[str] | None = None,
               extras: dict[str, Path] | None = None) -> dict:
    """Renders what `F/review.json` does not hold complete (the module's docstring) and returns the review as written.
    `families` names the ledger families to run (None: all of them), `extras` the {name: override file} of the extra
    runs. Everything that can be checked is checked first: ReviewError before any render."""
    folder = Path(folder)
    cases = read_review_cases(folder / PACKAGES)
    fitted = fitted_families(ledger)
    specs = build_specs(cases, fitted, list(fitted) if families is None else families, extras or {})
    review = load_review(folder)
    runs = review["runs"]
    overrides = {spec.name: resolve_override(spec, tunables, folder)
                 for spec in specs if not is_complete(runs.get(spec.name), spec)}
    for spec in specs:
        entry = runs.get(spec.name)
        if spec.name in overrides:
            log(f"{spec.name}: {len(spec.cases)} case(s)")
            entry = runs[spec.name] = _render(folder, runner, spec, overrides[spec.name])
            write_json(folder / REVIEW, review)
            log(f"{spec.name}: {entry['status']}" + (f", failed: {', '.join(entry['failedCases'])}"
                                                      if entry["failedCases"] else ""))
        else:
            log(f"{spec.name}: complete, skipped")
        if entry["status"] == "complete" and not (folder / RUNS / f"{spec.name}.summary.json").is_file():
            baseline = None if spec.name == "baseline" else runs.get("baseline", {}).get("run")
            _summarise(folder, runner, spec.name, entry["run"], baseline)
    return review


def _render(folder: Path, runner: Runner, spec: Spec, override: dict) -> dict:
    """One compare.py run of `spec`; the review's record of it."""
    root, tunables_file = folder / (f"{PACKAGES}-{spec.name}" if spec.reexport else PACKAGES), None
    if spec.kind in ("tunables", "package"):
        tunables_file = folder / OVERRIDES / f"{spec.name}.json"
        write_json(tunables_file, override)
    if spec.kind == "package":  # the package's own gain: copies with it changed, and no --tunables
        root, tunables_file = folder / f"{PACKAGES}-{spec.name}", None
        for case in spec.cases:
            package_copy(case.folder, root / case.folder.name, override["sky.textureGain"])
    elif spec.kind == "extra":
        tunables_file = spec.file
    argv = ["--cases-root", str(root), "--cases", ",".join(spec.ids), "--tag", f"settings-{spec.name}"]
    if tunables_file is not None:
        argv += ["--tunables", str(tunables_file)]
    if spec.seed is not None:
        argv += ["--seed", str(spec.seed)]
    code, out = runner(argv)
    printed = _printed_json(out)
    run = printed.get("runFolderWsl") if printed else None
    if run is None:
        log(f"{spec.name}: compare.py printed no run folder (exit {code})")
    failed = spec.ids if run is None else [case for case in spec.ids
                                            if not (Path(run) / case / "gpu" / "final.png").is_file()]
    return {"run": run, "status": "incomplete" if failed else "complete", "failedCases": failed, "override": override,
            "cases": spec.ids}


def _summarise(folder: Path, runner: Runner, name: str, run: str, baseline: str | None) -> None:
    """`compare.py --summary` of a complete run into `runs/<name>.summary.json`, against the baseline's run when that
    has a folder. The exit code is 1 for a failed mark, which is a finding, not an error; no JSON leaves the summary
    missing, so the next `run` makes it again."""
    argv = ["--summary", run]
    if baseline is not None and Path(baseline).is_dir():
        argv += ["--previous", baseline]
    code, out = runner(argv)
    summary = _printed_json(out)
    if summary is None:
        log(f"{name}: --summary printed no JSON (exit {code}); run again to retry it")
        return
    write_json(folder / RUNS / f"{name}.summary.json", summary)


# ---- the command line ----

def _extra(text: str) -> tuple[str, Path]:
    name, equals, file = text.partition("=")
    if not equals or not name or not file:
        raise argparse.ArgumentTypeError(f"{text!r} is not NAME=FILE")
    return name, compare.local_path(file)


def main(argv=None, runner: Runner = run_compare) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    init_parser = commands.add_parser("init", help="copy the exported case folders of SOURCE into the review folder")
    init_parser.add_argument("source", metavar="SOURCE", help="a folder of <case>/ folders (WSL or Windows path)")
    init_parser.add_argument("--family", metavar="NAME",
                             help="the cases are exports for this family, which the exporter clamps (R9): they go to "
                                  "packages-NAME/, and each case.json must say it was exported with the family's keys "
                                  "at their defaults (-Dsunroom.compare.exportOverrides)")
    init_parser.add_argument("--folder", metavar="F", help="the review folder (default: a new settings-<time> folder "
                                                           "under %%LOCALAPPDATA%%\\Sunroom\\compare)")
    run_parser = commands.add_parser("run", help="the baseline, a seed run and one run per fitted family")
    run_parser.add_argument("--folder", required=True, metavar="F", help="the review folder `init` made")
    run_parser.add_argument("--families", metavar="A,B", help="only these families (default: every fitted family)")
    run_parser.add_argument("--extra", action="append", type=_extra, default=[], metavar="NAME=FILE",
                            help="one more run with this override file (JSON of dotted keys, empty allowed)")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            folder = compare.local_path(args.folder) if args.folder else default_folder()
            copied = init(compare.local_path(args.source), folder, args.family)
            log(f"{len(copied)} case(s) copied: {', '.join(copied)}")
            print(folder)
            return 0
        folder = compare.local_path(args.folder)
        ledger = settings_ledger.load(LEDGER)
        tunables = json.loads(TUNABLES.read_text(encoding="utf-8"))
        review = run_review(folder, runner, ledger, tunables,
                            args.families.split(",") if args.families else None, dict(args.extra))
    except ReviewError as error:
        sys.exit(f"settings_review: {error}")
    statuses = {name: entry["status"] for name, entry in review["runs"].items()}
    print(json.dumps({"folder": str(folder), "runs": statuses}, indent=2))
    return 0 if all(status == "complete" for status in statuses.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
