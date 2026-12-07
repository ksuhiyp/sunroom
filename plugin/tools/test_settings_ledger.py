# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The settings ledger (BL-135; Phase 2 Plan 9 part 3, spec 2026-12-06 §3): one record per renderer setting with its
group and source, every tunable and every module-level number of the renderer covered."""
import copy
import json
from pathlib import Path

import settings_ledger

REPO = Path(__file__).resolve().parents[2]


def record(key, value, group=1, **extra):
    rec = {"key": key, "where": "tunables", "side": "render", "group": group, "value": value, "default": None,
           "defaultSource": None, "source": "docs/decisions.md, 6 Dec 2026", "fittedOn": None, "test": "none",
           "verdict": None, "evidence": None}
    rec.update(extra)
    return rec


def fitted(key, value, **extra):
    rec = record(key, value, group=4, default=0, defaultSource="the code path off", test="off-run",
                 family="a-family", scope="all")
    rec.update(extra)
    return rec


def code(module, name, value, group=5):
    return record(f"{module}.{name}", value, group, where=f"code:sunroom_render.{module}.{name}")


def empty_package(tmp_path):
    package = tmp_path / "sunroom_render"
    package.mkdir()
    return package


def test_BL_135_every_tunable_leaf_has_one_record(tmp_path):
    package = empty_package(tmp_path)
    tunables = {"tone": {"key": 0.18, "adaptation": 0.816}, "checks": {"a": 1, "b": {"c": 2}},
                "sky": {"elevationFactors": {"0": 0.08, "0.1": 0.09}}}
    ledger = [record("tone.key", 0.18), record("checks", tunables["checks"]),
              record("sky.elevationFactors", tunables["sky"]["elevationFactors"])]
    problems = settings_ledger.problems(ledger, tunables, package)
    assert len(problems) == 1 and "tone.adaptation" in problems[0]

    twice = ledger + [record("tone.adaptation", 0.816), record("checks.b", {"c": 2})]
    problems = settings_ledger.problems(twice, tunables, package)
    assert len(problems) == 1 and "checks.b.c" in problems[0]

    assert settings_ledger.problems(ledger + [record("tone.adaptation", 0.816)], tunables, package) == []


def test_BL_135_a_record_value_matches_its_tunable(tmp_path):
    package = empty_package(tmp_path)
    tunables = {"tone": {"key": 0.18}}
    problems = settings_ledger.problems([record("tone.key", 0.2)], tunables, package)
    assert len(problems) == 1 and "tone.key" in problems[0]
    problems = settings_ledger.problems([record("tone.key", 0.18), record("tone.gone", 1)], tunables, package)
    assert len(problems) == 1 and "tone.gone" in problems[0]


def test_BL_135_every_module_number_has_a_record(tmp_path):
    package = empty_package(tmp_path)
    (package / "mod.py").write_text(
        'X = 3\n_Y = -1e-4\nNAME = "text"\nNOTHING = None\nPAIR: tuple = (1, 2.5)\nA, B = 0, 1\n'
        'def f():\n    INSIDE = 7\n    return INSIDE\n', encoding="utf-8")
    problems = settings_ledger.problems([], {}, package)
    assert sorted(problems) == sorted(f"sunroom_render.mod.{name}: a module-level number with no ledger record"
                                      for name in ("X", "_Y", "PAIR", "A", "B"))
    ledger = [code("mod", "X", 3), code("mod", "_Y", -1e-4), code("mod", "PAIR", [1, 2.5]), code("mod", "A", 0),
              code("mod", "B", 1)]
    assert settings_ledger.problems(ledger, {}, package) == []
    wrong = copy.deepcopy(ledger)
    wrong[0]["value"] = 4
    problems = settings_ledger.problems(wrong, {}, package)
    assert len(problems) == 1 and "mod.X" in problems[0]


def test_BL_135_computed_numbers_switches_and_guarded_assignments_need_records(tmp_path):
    package = empty_package(tmp_path)
    (package / "mod.py").write_text(
        "import math\nimport numpy as np\n"
        "GAIN = 4 * math.pi\nHALF = math.degrees(math.asin(695500 / 149600000))\nWHITE = 255 - 1e-3\n"
        "SWITCH = False\nM = np.array([[0.4, 0.3], [0.2, 0.7]], dtype=np.float32)\nPI = math.pi\n"
        "if True:\n    GUARDED = 2\ntry:\n    TRIED = 3\nexcept ImportError:\n    TRIED = 4\n"
        "OTHER = GAIN * 2\nTEXT = 'a'\nFROM_CALL = len('ab')\n", encoding="utf-8")
    problems = settings_ledger.problems([], {}, package)
    named = sorted(p.split(":")[0].rsplit(".", 1)[1] for p in problems)
    assert named == sorted(["GAIN", "HALF", "WHITE", "SWITCH", "M", "PI", "GUARDED", "TRIED"])
    # a computed value has no literal to compare; a switch's literal is compared
    ledger = [code("mod", name, None) for name in ("GAIN", "HALF", "M", "PI")]
    ledger += [code("mod", "WHITE", None), code("mod", "SWITCH", True), code("mod", "GUARDED", 2),
               code("mod", "TRIED", 3)]
    problems = settings_ledger.problems(ledger, {}, package)
    assert len(problems) == 2 and any("SWITCH" in p for p in problems) and any("TRIED" in p for p in problems)


def test_BL_135_code_record_must_exist(tmp_path):
    package = empty_package(tmp_path)
    (package / "mod.py").write_text("X = 3\n", encoding="utf-8")
    problems = settings_ledger.problems([code("mod", "X", 3), code("mod", "GONE", 1), code("other", "Z", 1)],
                                        {}, package)
    assert len(problems) == 2
    assert any("mod.GONE" in p for p in problems) and any("other.Z" in p for p in problems)


def test_BL_135_group4_needs_default_source_fitted_family_scope(tmp_path):
    package = empty_package(tmp_path)
    tunables = {"roughnessFloor": 0.05}
    assert settings_ledger.problems([fitted("roughnessFloor", 0.05)], tunables, package) == []
    for field, bad in (("default", None), ("defaultSource", ""), ("family", None), ("scope", "dusk"),
                       ("test", "none")):
        rec = fitted("roughnessFloor", 0.05, **{field: bad})
        problems = settings_ledger.problems([rec], tunables, package)
        assert problems and all("roughnessFloor" in p for p in problems), field
        assert any(field in p for p in problems), field
    rec = fitted("roughnessFloor", 0.05)
    del rec["fittedOn"]
    assert any("fittedOn" in p for p in settings_ledger.problems([rec], tunables, package))
    # a feature a requirement asks for is kept, not rendered off
    feature = fitted("roughnessFloor", 0.05, test="none", verdict="kept-feature")
    assert settings_ledger.problems([feature], tunables, package) == []
    # family and scope belong to group 4 only
    problems = settings_ledger.problems([record("roughnessFloor", 0.05, family="x")], tunables, package)
    assert len(problems) == 1 and "family" in problems[0]


def test_BL_135_a_dropped_record_holds_its_default(tmp_path):
    package = empty_package(tmp_path)
    tunables = {"roughnessFloor": 0}
    dropped = fitted("roughnessFloor", 0, verdict="dropped")
    assert settings_ledger.problems([dropped], tunables, package) == []
    # dropped means the default ships: a record still holding another value is reported, whatever the tunable says
    for value in (0.05, 1):
        tunables = {"roughnessFloor": value}
        problems = settings_ledger.problems([fitted("roughnessFloor", value, verdict="dropped")], tunables, package)
        assert problems == [f"roughnessFloor: dropped, so its value must be its default 0, not {value}"]
    # the tunable itself must hold the default too: the record's value matching the default is not enough
    problems = settings_ledger.problems([dropped], {"roughnessFloor": 0.05}, package)
    assert len(problems) == 1 and "roughnessFloor" in problems[0] and "tunable" in problems[0]
    # a kept record may differ from its default
    assert settings_ledger.problems([fitted("roughnessFloor", 0.05, verdict="kept")], {"roughnessFloor": 0.05},
                                    package) == []


def test_BL_135_fitted_on_names_known_homes(tmp_path):
    package = empty_package(tmp_path)
    tunables = {"roughnessFloor": 0.05}
    rec = fitted("roughnessFloor", 0.05, fittedOn=["example7", "nowhere"])
    problems = settings_ledger.problems([rec], tunables, package, homes={"example7"})
    assert len(problems) == 1 and "nowhere" in problems[0]
    assert settings_ledger.problems([rec], tunables, package) == []  # no home list: not checked
    # without golden/local-scenes.json an id outside scenes.json may be a local home
    assert settings_ledger.problems([rec], tunables, package, homes={"example7"}, homes_complete=False) == []


def test_BL_135_known_homes_reads_scenes_json_always(tmp_path):
    golden = tmp_path / "golden"
    golden.mkdir()
    (golden / "scenes.json").write_text(json.dumps({"scenes": [{"id": "example7"}]}), encoding="utf-8")
    assert settings_ledger.known_homes(tmp_path) == ({"example7"}, False)
    (golden / "local-scenes.json").write_text(json.dumps({"scenes": [{"id": "rent-A9"}]}), encoding="utf-8")
    assert settings_ledger.known_homes(tmp_path) == ({"example7", "rent-A9"}, True)


def test_BL_135_every_record_has_a_source(tmp_path):
    package = empty_package(tmp_path)
    tunables = {"tone": {"key": 0.18}}
    for bad in (None, "", "   "):
        problems = settings_ledger.problems([record("tone.key", 0.18, source=bad)], tunables, package)
        assert len(problems) == 1 and "source" in problems[0]
    for field, bad in (("group", 6), ("side", "both"), ("verdict", "maybe"), ("where", "elsewhere")):
        problems = settings_ledger.problems([record("tone.key", 0.18, **{field: bad})], tunables, package)
        assert problems and any(field in p for p in problems), field
    problems = settings_ledger.problems([record("tone.key", 0.18, extra=1)], tunables, package)
    assert len(problems) == 1 and "extra" in problems[0]


def test_BL_135_cli_names_an_uncovered_tunable(tmp_path, capsys):
    tunables = settings_ledger.load_json(REPO / "config" / "tunables.json")
    tunables["tone"]["dummyKey"] = 1
    scratch = tmp_path / "tunables.json"
    scratch.write_text(json.dumps(tunables), encoding="utf-8")
    assert settings_ledger.main(["--tunables", str(scratch)]) == 1
    assert "tone.dummyKey" in capsys.readouterr().out


def test_BL_135_repo_ledger_is_valid():
    ledger = settings_ledger.load(REPO / "config" / "settings-ledger.json")
    tunables = settings_ledger.load_json(REPO / "config" / "tunables.json")
    homes, complete = settings_ledger.known_homes(REPO)
    problems = settings_ledger.problems(ledger, tunables, REPO / "render-core" / "sunroom_render", homes=homes,
                                        homes_complete=complete)
    assert problems == []


def test_BL_135_save_writes_the_ledger_in_its_own_format(tmp_path):
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps({"description": "d é", "records": []}), encoding="utf-8")
    records = [{"key": "a", "value": [1, 2], "source": "π"}, {"key": "b", "value": None}]
    settings_ledger.save(path, records)  # the description is the file's own
    assert path.read_text(encoding="utf-8") == ('{\n  "description": "d é",\n  "records": [\n'
                                                '    {"key": "a", "value": [1, 2], "source": "π"},\n'
                                                '    {"key": "b", "value": null}\n  ]\n}\n')
    assert settings_ledger.load(path) == records and not list(tmp_path.glob("*.tmp"))
    settings_ledger.save(path, [], description="new")
    assert settings_ledger.load_json(path) == {"description": "new", "records": []}
