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
replaced whole after every run, so a run cut short leaves it readable.

    render-core/.venv/bin/python plugin/tools/settings_review.py judge --folder F [--baseline NAME]
    render-core/.venv/bin/python plugin/tools/settings_review.py apply --folder F [--cap V] [--write-tunables]

`judge` applies rule A (spec §4, Suhayb's choice A, 6 Dec): a fitted family goes back to its default unless, with it at
its default, at least two **homes** show a defect and at least one of them is not one it was fitted on (`fittedOn`: the
union of the family's records; null means every home of the pack, `config/gate-criteria.json` `pack`). A home is a home
file, found by the `homeSha256` of its cases' `case.json` in golden/scenes.json and golden/local-scenes.json (Example7's
ten cases are one home); a home's cases are in a day or a night group by their sun. A defect is a mark of
`compare.py --summary` that passes in the baseline and fails in the family's run (`mark_defects`; the comparative
`noise:` and `nightW:` marks, which only a summary made with --previous holds, count whenever the family's summary
fails them: they measure the family's run against the baseline run, whatever the baseline's own summary says), or
Suhayb's blind pick `today` for a pair of that home. A case is visible when at least `VISIBLE_SHARE` of its
pixels differ from the baseline's by more than `threshold` (ΔE00, `review.json` "threshold", else 3.0). `judge` writes

    review.json "judged"[family] = {"against": "baseline", "againstRun": <its run folder>, "run": <the family's>,
        "threshold": 3.0, "fittedOn": [home ids], "outcome": ..., "cases": {case: {"home", "group": "day"|"night",
        "share": float|None, "visible", "marks": [mark names], "seedNoise": [mark names], "pick": <its group's pick>|None,
        "incomplete"}},
        "homes": {home: {"marks": [...], "incomplete": bool, "groups": {"day": {"visible", "pick"}, ...}}}}

(`decide` reads `homes` as it stands there) with the outcome `kept`, `incomplete` (a home's run or image is missing),
`needs-picks` (a home not fitted on has a visible group, no mark defect and no pick: Task 9 asks the pair), `conflict`
(not kept, at least two homes with mark defects: Suhayb's keep or drop, `decisions[family]`) or `dropped`; an outcome
`incomplete` of a family not run or run incompletely carries a `reason` instead of cases and homes. Seed noise (R11): a
mark that passes in the baseline and fails in the `seed` run (the baseline rendered again with --seed 7; a `noise:` or
`nightW:` mark that fails in its --previous summary) is chance, so a family's defect of that mark on that case is no
defect: it is listed in the case's `seedNoise` and not in `marks`. Without a complete `seed` run (and baseline) every
family is `incomplete`, reason "seed run missing". Picks are
`review.json` "picks"[family][case]; a pick of one case counts for its home's group (picks that disagree inside one
group are an error). A summary is made again before judging
when it is not of the run in `review.json` or was not made with `--previous` the current baseline run (`summaryRun` and
`summaryPrevious`, kept in the summary file).
`--baseline cap-only` judges the `interaction` run against the cap-only run, with a summary made `--previous` that run
(`runs/interaction.vs-cap-only.summary.json`), the dropped settings' `fittedOn` as its own.

`apply` writes, once every family is decided (a `conflict` by `decisions[family]` "keep" or "drop"; nothing is written
before), each family's `verdict` and `evidence` (its run folder) into the ledger, `F/overrides/cap-only.json` (the wall
cap) and `F/overrides/interaction.json` (every dropped default and the cap); `--write-tunables` also writes the dropped
defaults and the cap into config/tunables.json (the file's own formatting: only the values change) and the ledger's
`value`s, after checking that the pair still passes `settings_ledger.problems`. A `kept-feature` record is never
changed."""
import argparse
import copy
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
import delta_e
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
SEED_RUN = "seed"  # the baseline rendered again with --seed 7: the marks that flip on it alone are seed noise
RESERVED = ("baseline", SEED_RUN)  # run names that are not families
EXPORT_CLAMPED = {"roughnessFloor"}  # ledger keys the exporter applies too (R9): the family needs a re-exported package
GATE_CRITERIA = REPO / "config" / "gate-criteria.json"
CHECKED_PACKAGE = settings_ledger.PACKAGE  # the renderer's package `apply` checks the ledger against (None: not checked)
DELTA_E_THRESHOLD = 3.0  # ΔE00 above which a pixel differs: `review.json` "threshold" replaces it (the seed check, Task 11)
VISIBLE_SHARE = 0.01  # the spec's 1 % (§4): a case differs visibly when this share of its pixels is above the threshold
PICKS = ("today", "default", "same", "none")  # Suhayb's blind pick of a pair (Task 9's `answers` writes them)
COMPARATIVE = ("noise:", "nightW:")  # the marks made against the summary's --previous run, not against the summary's own
INTERACTION = "interaction"  # the run of every dropped default together (Task 13), judged against `cap-only`
CAP_KEY = "materials.albedoCap"  # the wall cap (BL-130, Task 10)
ALBEDO_CAP = 0.85  # spec §6: the middle of white paint's 0.8 to 0.9; `apply --cap` takes Suhayb's own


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


def _previous_used(previous: str | None) -> str | None:
    """The folder `--summary --previous` is given: the run's, when it exists."""
    return previous if previous is not None and Path(previous).is_dir() else None


def _summarise(folder: Path, runner: Runner, name: str, run: str, baseline: str | None,
               file_name: str | None = None) -> dict | None:
    """`compare.py --summary` of a complete run into `runs/<file_name, default <name>.summary.json>`, against the
    baseline's run when that has a folder, and returns it. `summaryRun` and `summaryPrevious` in the file say which run
    it summarises and which folder it was made against (None: none), so `judge` can tell a summary of an older run or
    one made against an older baseline. The exit code is 1 for a failed mark, which is a finding, not an error; no JSON
    leaves the summary missing (None), so the next `run` makes it again."""
    previous = _previous_used(baseline)
    argv = ["--summary", run]
    if previous is not None:
        argv += ["--previous", previous]
    code, out = runner(argv)
    summary = _printed_json(out)
    if summary is None:
        log(f"{name}: --summary printed no JSON (exit {code}); run again to retry it")
        return None
    summary["summaryRun"], summary["summaryPrevious"] = run, previous
    write_json(folder / RUNS / (file_name or f"{name}.summary.json"), summary)
    return summary


# ---- judge: rule A ----

def home_shas(repo: Path = REPO) -> dict[str, str]:
    """{SHA-256: home id} of golden/scenes.json and, when it is there, the git-ignored golden/local-scenes.json: how a
    case's `homeSha256` finds its home. ReviewError when one file has two ids (a home is a home file)."""
    shas: dict[str, str] = {}
    for name in ("scenes.json", "local-scenes.json"):
        path = Path(repo) / "golden" / name
        if not path.is_file():
            continue
        for scene in settings_ledger.load_json(path)["scenes"]:
            sha, home = scene["sha256"], scene["id"]
            if shas.get(sha, home) != home:
                raise ReviewError(f"{path.name}: {home} and {shas[sha]} are one file (SHA-256 {sha[:12]}): a home is a "
                                  "home file, so it has one id")
            shas[sha] = home
    return shas


def home_of(case_json: dict, homes: dict[str, str]) -> str:
    """The id of the home a case was exported from, by `homeSha256` in its case.json (`homes`: {sha256: home id})."""
    case, sha = case_json.get("id", "?"), case_json.get("homeSha256")
    if not sha:
        raise ReviewError(f"{case}: case.json has no homeSha256 (exported before Plan 8): export it again")
    if sha not in homes:
        raise ReviewError(f"{case}: its home (SHA-256 {sha[:12]}) is no home of golden/scenes.json or "
                          "golden/local-scenes.json")
    return homes[sha]


def pack_cases() -> list[str]:
    """The comparison pack's case ids: `config/gate-criteria.json` `pack` (18 cases)."""
    return json.loads(GATE_CRITERIA.read_text(encoding="utf-8"))["pack"]


def mark_defects(baseline: dict, other: dict) -> dict[str, list[str]]:
    """Per case, the marks of `other`'s `checks` that are a defect against `baseline`'s (two `compare.py --summary`
    JSONs): a mark that passes in the baseline and fails in `other`. A mark with no verdict (pass None) or missing on
    either side is no defect, and neither is fail -> fail. The comparative marks (`COMPARATIVE`: noise and night white
    point, made against the summary's --previous run) all count when `other` fails them, whatever `baseline` says of its
    own: they compare `other`'s run with the baseline's run, while a baseline summary's own comparative marks (the
    cap-only run's, made against the plain baseline; a lamp case's against its glow-off render) compare something else,
    so they cannot excuse them. A fail with no figures (no value: a render the mark needed is missing) measured nothing
    and is no defect. A mark `kind:<case>` belongs to its case."""
    before, after = baseline.get("checks") or {}, other.get("checks") or {}
    found: dict[str, list[str]] = {}
    for name, mark in after.items():
        if mark.get("pass") is not False or mark.get("value") is None:
            continue
        was = before.get(name)
        if name.startswith(COMPARATIVE) or (was is not None and was.get("pass") is True):
            found.setdefault(name.partition(":")[2] or name, []).append(name)
    return found


def _groups(home: dict) -> list[dict]:
    """A home's (day or night) groups, each {visible, pick}; a home with no `groups` is one group of its own `visible`
    and `pick`."""
    groups = home.get("groups")
    if groups is None:
        return [{"visible": bool(home.get("visible")), "pick": home.get("pick")}]
    return list(groups.values())


def decide(record: dict, homes: dict[str, dict], pack_homes: set[str]) -> str:
    """Rule A's outcome for one setting (or family): `record["fittedOn"]` the homes it was fitted on (None: every pack
    home), `homes[h]` = {"marks": [mark defects], "incomplete": bool, "groups": {"day"|"night": {"visible", "pick"}}} (or
    one group as "visible" and "pick": today|default|same|none|None). A defect home has a mark defect or a pick `today`.
      kept         at least two defect homes, one not fitted on: the setting stays.
      incomplete   not kept, and a home is incomplete (it decides nothing, and may still make it kept).
      needs-picks  not kept, and a home not fitted on, not a defect home yet, has a visible group with no pick.
      conflict     not kept, with at least two homes with mark defects (all fitted on): Suhayb decides.
      dropped      else.
    The spec's order (§4: the rule is evaluated, then a conflict is put to Suhayb) puts `incomplete` and `needs-picks`
    before `conflict`: while a home can still turn the outcome to `kept`, no question about a conflict is asked."""
    # Spec §4 (docs/superpowers/specs/2026-12-06-phase2-plan9-settings-review-design.md): a conflict is "a setting that
    # *fails the rule* but whose default makes a mark fail on two homes", so the rule is evaluated to its end first: an
    # incomplete home or a pair still to be picked can yet make the setting `kept`, and no question about a conflict is
    # put to Suhayb meanwhile (R10: kept, incomplete, needs-picks, conflict, dropped).
    fitted = set(pack_homes) if record.get("fittedOn") is None else set(record["fittedOn"])
    defect = {name for name, home in homes.items()
              if home["marks"] or any(group["pick"] == "today" for group in _groups(home))}
    if len(defect) >= 2 and defect - fitted:
        return "kept"
    if any(home.get("incomplete") for home in homes.values()):
        return "incomplete"
    if any(name not in fitted and name not in defect
           and any(group["visible"] and group["pick"] is None for group in _groups(home))
           for name, home in homes.items()):
        return "needs-picks"
    if sum(1 for home in homes.values() if home["marks"]) >= 2:
        return "conflict"
    return "dropped"


def reviewable_families(ledger: list[dict]) -> dict[str, list[dict]]:
    """`fitted_families` without the records whose verdict is `kept-feature` (a feature a requirement asks for stays:
    AC-11-4); a family with nothing else left is not one."""
    families = {}
    for name, members in fitted_families(ledger).items():
        live = [member for member in members if member.get("verdict") != "kept-feature"]
        if live:
            families[name] = live
    return families


def family_fitted_on(members: list[dict], pack_homes: set[str]) -> list[str]:
    """The homes a family was fitted on: the union of its records' `fittedOn`, a null one meaning the whole pack."""
    fitted: set[str] = set()
    for member in members:
        fitted |= set(pack_homes) if member.get("fittedOn") is None else set(member["fittedOn"])
    return sorted(fitted)


def _ensure_summary(folder: Path, runner: Runner, name: str, run: str, previous: str | None, file_name: str) -> dict | None:
    """`runs/<file_name>`, made again unless it summarises `run` and was made with `--previous` the folder it should be
    (`summaryRun`, `summaryPrevious`: a run or a baseline rendered again since, or a summary of Task 7's time, which
    does not say)."""
    wanted = _previous_used(previous)
    path = Path(folder) / RUNS / file_name
    if path.is_file():
        try:
            held = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            held = None
        if isinstance(held, dict) and held.get("summaryRun") == run and "summaryPrevious" in held \
                and held["summaryPrevious"] == wanted:
            return held
    return _summarise(folder, runner, name, run, previous, file_name)


def _share(run: Path, base: Path, case: str, threshold: float) -> float | None:
    """The share of the case's pixels that differ visibly between two runs' renders; None (and a note) when one cannot be
    read or they differ in size."""
    try:
        return delta_e.visible_share(run / case / "gpu" / "final.png", base / case / "gpu" / "final.png", threshold)
    except (OSError, ValueError) as error:
        log(f"{case}: no share ({error})")
        return None


def _incomplete(head: dict, run, reason: str) -> dict:
    return {**head, "run": run, "outcome": "incomplete", "reason": reason}


def _seed_noise(folder: Path, runner: Runner, runs: dict) -> tuple[dict[str, list[str]] | None, str]:
    """(the marks that flip between the baseline and the seed run, per case; why there are none). The seed run is the
    baseline rendered again with another seed, so a mark that passes in the baseline and fails in the seed run's summary
    (`mark_defects`: and, for `noise:` and `nightW:`, one the seed run's --previous summary fails) fails by chance, not by
    a setting. None, with the reason, when the baseline or the seed run is not complete or has no summary."""
    base, seed = runs.get("baseline"), runs.get(SEED_RUN)
    if not all(run and run.get("status") == "complete" and run.get("run") for run in (base, seed)):
        return None, f"seed run missing: the baseline and the {SEED_RUN} run must be complete (`settings_review.py run`)"
    base_summary = _ensure_summary(folder, runner, "baseline", base["run"], None, "baseline.summary.json")
    seed_summary = _ensure_summary(folder, runner, SEED_RUN, seed["run"], base["run"], f"{SEED_RUN}.summary.json")
    if base_summary is None or seed_summary is None:
        return None, f"seed run missing: --summary of the baseline or the {SEED_RUN} run printed no JSON: run again"
    return mark_defects(base_summary, seed_summary), ""


def _judge_run(folder: Path, runner: Runner, review: dict, name: str, members: list[dict], against: str,
               cases: dict[str, ReviewCase], case_homes: dict[str, str], pack_homes: set[str], threshold: float,
               seed_noise: dict[str, list[str]] | None, seed_reason: str = "") -> dict:
    """The `judged` entry of the run `name` against the run `against` (module docstring). A mark defect of a case that
    is also in `seed_noise` (the baseline against the seed run) is no defect: it is kept in the case's `seedNoise`. With
    no `seed_noise` (None) every family is `incomplete` for `seed_reason`: the noise cannot be told from a defect."""
    runs = review["runs"]
    entry, base = runs.get(name), runs[against]
    head = {"against": against, "againstRun": base["run"], "threshold": threshold,
            "fittedOn": family_fitted_on(members, pack_homes)}
    if seed_noise is None:
        return _incomplete(head, (entry or {}).get("run"), seed_reason)
    if entry is None:
        return _incomplete(head, None, f"{name}: not run: `settings_review.py run` first")
    if entry.get("status") != "complete" or not entry.get("run"):
        return _incomplete(head, entry.get("run"), f"{name}: the run is incomplete (no image for "
                                                   f"{', '.join(entry.get('failedCases') or ['any case'])}): run again")
    base_previous = None if against == "baseline" else runs.get("baseline", {}).get("run")
    base_summary = _ensure_summary(folder, runner, against, base["run"], base_previous, f"{against}.summary.json")
    summary = _ensure_summary(folder, runner, name, entry["run"], base["run"],
                              f"{name}.summary.json" if against == "baseline" else f"{name}.vs-{against}.summary.json")
    if base_summary is None or summary is None:
        return _incomplete(head, entry["run"], f"{name}: --summary printed no JSON: run again")
    defects = mark_defects(base_summary, summary)
    picks = (review.get("picks") or {}).get(name) or {}
    for case, pick in picks.items():
        if pick not in PICKS:
            raise ReviewError(f"picks[{name}][{case}]: {pick!r} is not one of {', '.join(PICKS)}")
    out = {}
    for case in entry["cases"]:
        if case not in cases:
            raise ReviewError(f"{name}: {case} is in the run but not in {folder / PACKAGES}")
        share = _share(Path(entry["run"]), Path(base["run"]), case, threshold)
        noise = [mark for mark in defects.get(case, []) if mark in seed_noise.get(case, [])]
        out[case] = {"home": case_homes[case], "group": "day" if cases[case].sun else "night", "share": share,
                     "visible": share is not None and share >= VISIBLE_SHARE,
                     "marks": [mark for mark in defects.get(case, []) if mark not in noise], "seedNoise": noise,
                     "pick": None, "incomplete": share is None}
    homes: dict[str, dict] = {}
    for case, found in out.items():
        home = homes.setdefault(found["home"], {"marks": [], "incomplete": False, "groups": {}})
        home["marks"] += found["marks"]
        home["incomplete"] = home["incomplete"] or found["incomplete"]
        group = home["groups"].setdefault(found["group"], {"visible": False, "pick": None})
        group["visible"] = group["visible"] or found["visible"]
    for home_id, home in homes.items():  # a home's views share their group's pick: the one of its largest-share case
        for group_id, group in home["groups"].items():
            members_of = sorted((case for case, found in out.items()
                                 if found["home"] == home_id and found["group"] == group_id),
                                key=lambda case: -(out[case]["share"] or 0.0))
            given = {case: picks[case] for case in members_of if case in picks}
            if len(set(given.values())) > 1:
                raise ReviewError(f"picks[{name}]: the cases of {home_id}'s {group_id} group disagree "
                                  f"({', '.join(f'{case}: {pick}' for case, pick in given.items())}): "
                                  "one pick counts for the group, keep one of them")
            group["pick"] = next(iter(given.values()), None)
            for case in members_of:
                out[case]["pick"] = group["pick"]
    verdict = decide({"fittedOn": head["fittedOn"]}, homes, pack_homes)
    return {**head, "run": entry["run"], "outcome": verdict, "cases": out, "homes": homes}


def judge(folder: Path, runner: Runner, ledger: list[dict], shas: dict[str, str], pack: list[str],
          baseline: str = "baseline") -> dict:
    """Judges every family of the ledger (`reviewable_families`) by rule A against the baseline's run, or with another
    `baseline` (`cap-only`) the `interaction` run against that run, and writes `review.json` "judged" (module
    docstring). Returns the entries it made, by name. `shas` is {sha256: home id} (`home_shas`), `pack` the pack's case
    ids (`pack_cases`). ReviewError when the baseline run is not complete, a case's home is unknown or a pack case is not
    in packages/, so the pack's homes cannot be told."""
    folder = Path(folder)
    review = load_review(folder)
    base = review["runs"].get(baseline)
    if not base or base.get("status") != "complete" or not base.get("run"):
        raise ReviewError(f"the {baseline} run is not complete: run `settings_review.py run` first")
    cases = {case.id: case for case in read_review_cases(folder / PACKAGES)}
    case_homes = {case: home_of(json.loads((found.folder / "case.json").read_text(encoding="utf-8")), shas)
                  for case, found in cases.items()}
    missing = [case for case in pack if case not in case_homes]
    if missing:
        raise ReviewError(f"{', '.join(missing)}: pack case(s) not in {folder / PACKAGES}: the pack's homes are read "
                          "from them (init copies the pack's export)")
    pack_homes = {case_homes[case] for case in pack}
    if baseline == "baseline":
        targets = reviewable_families(ledger)
    else:
        dropped = [rec for rec in ledger if rec.get("group") == 4 and rec.get("verdict") == "dropped"]
        if not dropped:
            raise ReviewError("no dropped setting in the ledger (verdict \"dropped\"): `apply` writes the verdicts first")
        targets = {INTERACTION: dropped}
    threshold = float(review.get("threshold", DELTA_E_THRESHOLD))
    seed_noise, seed_reason = _seed_noise(folder, runner, review["runs"]) if targets else (None, "")
    judged = review.setdefault("judged", {})
    made = {}
    for name, members in targets.items():
        made[name] = judged[name] = _judge_run(folder, runner, review, name, members, baseline, cases, case_homes,
                                               pack_homes, threshold, seed_noise, seed_reason)
        log(f"{name}: {made[name]['outcome']}")
    write_json(folder / REVIEW, review)
    return made


# ---- apply ----

def _json_leaf_spans(text: str) -> dict[str, tuple[int, int]]:
    """The (start, end) of every leaf of a JSON object's text by dotted key path: a number, a switch, a text, or a whole
    array (its elements are not addressed)."""
    spans: dict[str, tuple[int, int]] = {}
    ambiguous: set[str] = set()
    size = len(text)

    def skip(i):
        while i < size and text[i] in " \t\r\n":
            i += 1
        return i

    def string_end(i):  # i at the opening quote
        i += 1
        while text[i] != '"':
            i += 2 if text[i] == "\\" else 1
        return i + 1

    def array_end(i):  # i at the opening bracket
        depth = 0
        while True:
            char = text[i]
            if char == '"':
                i = string_end(i)
                continue
            depth += char in "[{"
            depth -= char in "]}"
            i += 1
            if depth == 0:
                return i

    def value(i, path):
        i = skip(i)
        if text[i] == "{":
            i = skip(i + 1)
            if text[i] == "}":
                return i + 1
            while True:
                end = string_end(i)
                i = value(skip(end) + 1, path + (json.loads(text[i:end]),))  # after the colon
                i = skip(i)
                if text[i] == "}":
                    return i + 1
                i = skip(i + 1)  # after the comma
        if text[i] == "[":
            end = array_end(i)
        elif text[i] == '"':
            end = string_end(i)
        else:
            end = i
            while end < size and text[end] not in ",}] \t\r\n":
                end += 1
        key = ".".join(path)
        if key in spans:
            ambiguous.add(key)
        spans[key] = (i, end)
        return end

    value(0, ())
    for key in ambiguous:
        del spans[key]
    return spans


def patch_json_leaves(text: str, values: dict[str, object]) -> str:
    """`text` (a JSON object, e.g. config/tunables.json) with the leaf at each dotted key of `values` replaced by the
    value, and every other byte as it was: the file's own formatting (inline blocks, `0.20`) is kept. ReviewError for a
    key that is no leaf."""
    spans = _json_leaf_spans(text)
    edits = []
    for key, value in values.items():
        if key not in spans:
            raise ReviewError(f"{key}: not a leaf of the file (a number, a switch or a text; or the key is ambiguous)")
        edits.append((*spans[key], json.dumps(value)))
    for start, end, new in sorted(edits, reverse=True):
        text = text[:start] + new + text[end:]
    return text


def _verdict(name: str, outcome: str | None, decisions: dict) -> str | None:
    """The ledger verdict of a family from its outcome, or None while it is undecided: a `conflict` is settled by
    Suhayb's `decisions[name]` "keep" or "drop" (and by nothing else)."""
    if outcome in ("kept", "dropped"):
        return outcome
    if outcome == "conflict" and name in decisions:
        said = decisions[name]
        if said not in ("keep", "drop"):
            raise ReviewError(f"decisions[{name}]: {said!r} is not \"keep\" or \"drop\"")
        return "kept" if said == "keep" else "dropped"
    return None


def apply_verdicts(folder: Path, ledger_path: Path = LEDGER, tunables_path: Path = TUNABLES, cap: float | None = None,
                   write_tunables: bool = False, package_dir: Path | None = CHECKED_PACKAGE) -> dict:
    """Module docstring. Nothing is written when a family is undecided, a key is not a tunable, or the new ledger and
    tunables would fail `settings_ledger.problems` against `package_dir` (None: not checked). `cap` defaults to the
    `albedoCap` an earlier call recorded in review.json, then `ALBEDO_CAP`. Writes in this order: config/tunables.json
    (with `write_tunables`), the ledger, then the overrides and review.json (`albedoCap`). Returns {verdicts, dropped,
    cap, overrides, wroteTunables, notes}."""
    folder = Path(folder)
    review = load_review(folder)
    description = settings_ledger.load_json(ledger_path)["description"]
    ledger = settings_ledger.load(ledger_path)
    tunables_text = Path(tunables_path).read_text(encoding="utf-8")
    tunables = json.loads(tunables_text)
    families = reviewable_families(ledger)
    judged, decisions = review.get("judged") or {}, review.get("decisions") or {}
    verdicts, undecided = {}, []
    for name in families:
        outcome = (judged.get(name) or {}).get("outcome")
        verdict = _verdict(name, outcome, decisions)
        if verdict is None:
            undecided.append(f"{name}: {outcome or 'not judged'}")
        else:
            verdicts[name] = verdict
    if undecided:
        raise ReviewError("a family is not decided yet (judge it, ask its pairs and its conflicts first): "
                          + "; ".join(undecided))
    cap = float(cap if cap is not None else review.get("albedoCap", ALBEDO_CAP))
    dropped = {name: members for name, members in families.items() if verdicts[name] == "dropped"}
    interaction = {}
    for name, members in dropped.items():
        for member in members:
            _leaf(name, member["key"], member["default"])
            interaction[member["key"]] = member["default"]
    interaction[CAP_KEY] = cap
    try:
        merged = merge_overrides(tunables, interaction)  # every key a tunable of the same kind
    except ValueError as error:
        raise ReviewError(f"the overrides: {error}") from error

    notes = []
    for members in dropped.values():
        for member in members:
            key = member["key"]
            if key in PACKAGE_KEYS or key in EXPORT_CLAMPED:
                how = "the package's own value" if key in PACKAGE_KEYS else "clamped by the exporter into the glb"
                notes.append(f"{key}: --tunables cannot apply it in the interaction run ({how}): render packages "
                             "with it at its default")
            if write_tunables and member.get("side") == "export":
                notes.append(f"{key}: an export-side setting, packed into the plugin (generateExportConfig): the plugin "
                             "needs a new version (0.4.1)")

    new_ledger = copy.deepcopy(ledger)
    by_key = {rec["key"]: rec for rec in new_ledger}
    for name, members in families.items():
        evidence = (judged[name].get("run") or (review["runs"].get(name) or {}).get("run"))
        for member in members:
            by_key[member["key"]]["verdict"], by_key[member["key"]]["evidence"] = verdicts[name], evidence
    new_text = None
    if write_tunables:
        values = {member["key"]: member["default"] for members in dropped.values() for member in members}
        values[CAP_KEY] = cap
        if CAP_KEY not in by_key:
            raise ReviewError(f"{CAP_KEY} has no record in the ledger (BL-130): the wall cap needs one before its value "
                              "is written")
        for key, value in values.items():
            if by_key[key].get("where") != "tunables":
                raise ReviewError(f"{key}: a code record: its value cannot be written into tunables.json")
            by_key[key]["value"] = value
        new_text = patch_json_leaves(tunables_text, values)
        tunables = merge_overrides(tunables, values)
        if json.loads(new_text) != tunables:
            raise ReviewError("the patched tunables.json is not the tunables with the new values (a bug of the patch)")
    if package_dir is not None:
        known, complete = settings_ledger.known_homes(settings_ledger.REPO)
        found = settings_ledger.problems(new_ledger, tunables, Path(package_dir), homes=known, homes_complete=complete)
        if found:
            raise ReviewError(f"the ledger would fail its check ({len(found)}):\n  " + "\n  ".join(found[:20])
                              + (f"\n  ... and {len(found) - 20} more" if len(found) > 20 else ""))

    # the files the build checks first (tunables.json, then the ledger), then the ones only the review reads: a cut
    # write leaves the checked pair to fix, never overrides and a cap that say more than the ledger does
    if new_text is not None:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=Path(tunables_path).parent, delete=False,
                                         suffix=".tmp") as file:
            file.write(new_text)
        os.replace(file.name, tunables_path)
    settings_ledger.save(ledger_path, new_ledger, description)
    write_json(folder / OVERRIDES / "cap-only.json", {CAP_KEY: cap})
    write_json(folder / OVERRIDES / "interaction.json", interaction)
    review["albedoCap"] = cap
    write_json(folder / REVIEW, review)
    return {"verdicts": verdicts, "dropped": list(dropped), "cap": cap, "wroteTunables": write_tunables,
            "overrides": {"cap-only": str(folder / OVERRIDES / "cap-only.json"),
                          "interaction": str(folder / OVERRIDES / "interaction.json")}, "notes": notes}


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
    judge_parser = commands.add_parser("judge", help="rule A per family: mark flips, visible share per case, the outcome")
    judge_parser.add_argument("--folder", required=True, metavar="F", help="the review folder")
    judge_parser.add_argument("--baseline", default="baseline", metavar="NAME",
                              help="the run to judge against: `baseline` (the families) or, say, `cap-only` (the "
                                   "interaction run)")
    apply_parser = commands.add_parser("apply", help="write the verdicts into the ledger and the interaction overrides")
    apply_parser.add_argument("--folder", required=True, metavar="F", help="the review folder")
    apply_parser.add_argument("--cap", type=float, metavar="V",
                              help=f"the wall cap (default: the one of an earlier apply, else {ALBEDO_CAP})")
    apply_parser.add_argument("--write-tunables", action="store_true",
                              help="also write the dropped defaults and the cap into config/tunables.json and the "
                                   "ledger's values")
    args = parser.parse_args(argv)
    try:
        if args.command == "judge":
            judged = judge(compare.local_path(args.folder), runner, settings_ledger.load(LEDGER), home_shas(),
                           pack_cases(), args.baseline)
            print(json.dumps({name: entry["outcome"] for name, entry in judged.items()}, indent=2))
            return 0
        if args.command == "apply":
            result = apply_verdicts(compare.local_path(args.folder), LEDGER, TUNABLES, args.cap, args.write_tunables,
                                    CHECKED_PACKAGE)
            for note in result["notes"]:
                log(note)
            print(json.dumps(result, indent=2))
            return 0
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
