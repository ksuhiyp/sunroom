# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The settings review's `init` and `run` (BL-135; Phase 2 Plan 9 part 3, spec 2026-12-06 §5.2): the exported case folders
copied into a review folder, then the baseline, a seed run and one comparison run per fitted family of the ledger. A
fake runner stands in for compare.py: it records its argument list and writes the run folders a render would, so no
GPU and no renderer are used.
Run with render-core/.venv/bin/pytest (NumPy and the renderer's package come from that venv)."""
import copy
import json
from pathlib import Path

import pytest

import settings_ledger
import settings_review
from settings_review import ReviewError

GLB = b"glTF fake binary \x00\x01\x02"
TUNABLES = {
    "tone": {"adaptation": 0.816, "skyBounceMoveMax": 0.01, "skyBounceDuvMax": 0.005},
    "render": {"radianceClampNight": 1600, "radianceClamp": 90000},
    "sky": {"textureGain": 24281, "textureNightFactor": 0.0001},
    "roughnessFloor": 0.05,
}


def record(key, value, default, family, scope="all", side="render"):
    return {"key": key, "where": "tunables", "side": side, "group": 4, "value": value, "default": default,
            "defaultSource": "the code path off", "source": "docs/decisions.md", "fittedOn": None, "test": "off-run",
            "verdict": None, "evidence": None, "family": family, "scope": scope}


ROUGHNESS = record("roughnessFloor", 0.05, 0, "roughness-floor", side="export")  # applied by the exporter too (R9)
FLOOR_OFF = {"roughnessFloor": 0.0}  # what ComparisonWinTest writes to case.json for -D...exportOverrides=roughnessFloor=0

LEDGER = [
    record("tone.adaptation", 0.816, 1, "adaptation"),
    record("render.radianceClampNight", 1600, 90000, "night-clamp", "night"),
    record("tone.skyBounceMoveMax", 0.01, 0, "sky-bounce", "day"),
    record("tone.skyBounceDuvMax", 0.005, 0.005, "sky-bounce", "day"),  # inert: recorded at today's value (R8)
    record("sky.textureGain", 24281, 1, "sky-texture-gain", side="export"),
    {"key": "render.radianceClamp", "where": "tunables", "side": "render", "group": 3, "value": 90000, "default": None,
     "defaultSource": None, "source": "docs/decisions.md", "fittedOn": None, "test": "none", "verdict": None,
     "evidence": None},
    {"key": "lamps.glow", "where": "tunables", "side": "render", "group": 4, "value": 1, "default": 0,
     "defaultSource": "x", "source": "x", "fittedOn": None, "test": "none", "verdict": "kept-feature",
     "evidence": None, "family": "lamp-glow", "scope": "all"},
]


def make_case(root: Path, case_id: str, sun: bool = True, texture: bool = True, export_overrides=None) -> Path:
    """An exported case folder: case.json (with `exportOverrides` when given, as ComparisonWinTest writes it), the
    package and its glb."""
    folder = root / case_id
    folder.mkdir(parents=True)
    info = {"id": case_id, "variant": "day" if sun else "night"}
    if export_overrides is not None:
        info["exportOverrides"] = export_overrides
    (folder / "case.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    sky = {"mode": "texture", "texture": {"image": 3, "xOffset": 0.0, "gain": 24281.0}} if texture \
        else {"mode": "physical", "groundAlbedo": [0.4, 0.4, 0.4]}
    package = {"contractVersion": "0.1.0", "gltf": {"uri": "scene.glb", "sha256": "ab" * 32},
               "environment": {"sun": {"enabled": sun, "elevation_deg": 40.0}, "sky": sky, "homeLightColor": [1, 1, 1]}}
    (folder / "scene.sh3d_render.json").write_text(json.dumps(package, separators=(",", ":")), encoding="utf-8")
    (folder / "scene.glb").write_bytes(GLB)
    return folder


@pytest.fixture
def review(tmp_path):
    """A review folder holding a day case, a night case and a day case without a sky texture."""
    folder = tmp_path / "settings-test"
    packages = folder / "packages"
    make_case(packages, "alpha")
    make_case(packages, "alpha-night", sun=False)
    make_case(packages, "beta", texture=False)
    return folder


class FakeCompare:
    """The runner `run` is given: it takes compare.py's arguments and returns (exit code, stdout). A render call leaves
    `<base>/<n>-<tag>/<case>/gpu/final.png` for every case but those in `fail` and prints what compare.py prints; a
    --summary call prints a small JSON naming its arguments."""

    def __init__(self, base: Path, fail=(), no_json=(), review_json: Path | None = None):
        self.base, self.fail, self.no_json = base, set(fail), set(no_json)
        self.review_json = review_json
        self.calls = []
        self.seen_review = []  # review.json as each call found it: it must always be whole

    def renders(self):
        return [c for c in self.calls if "--summary" not in c]

    def summaries(self):
        return [c for c in self.calls if "--summary" in c]

    def __call__(self, argv):
        self.calls.append(list(argv))
        if self.review_json is not None and self.review_json.is_file():
            self.seen_review.append(json.loads(self.review_json.read_text(encoding="utf-8")))
        if "--summary" in argv:
            return 1, json.dumps({"summaryOf": argv[argv.index("--summary") + 1], "failed": ["tm5:alpha"],
                                  "argv": argv})
        tag = argv[argv.index("--tag") + 1]
        if tag in self.no_json:
            return 1, ""
        run = self.base / f"{len(self.calls):02d}-{tag}"
        ids = argv[argv.index("--cases") + 1].split(",")
        for case in ids:
            gpu = run / case / "gpu"
            gpu.mkdir(parents=True)
            if (tag, case) not in self.fail:
                (gpu / "final.png").write_bytes(b"png")
        return (1 if any((tag, case) in self.fail for case in ids) else 0), json.dumps(
            {"runFolder": "C:\\" + run.name, "runFolderWsl": str(run), "cases": {case: {} for case in ids}})


def option(argv, name):
    return argv[argv.index(name) + 1]


def run_review(review, fake, ledger=LEDGER, tunables=TUNABLES, **kwargs):
    return settings_review.run_review(review, fake, ledger, tunables, **kwargs)


def read_review_json(folder):
    return json.loads((folder / "review.json").read_text(encoding="utf-8"))


# ---- run ----

def test_BL_135_run_order_baseline_seed_families(review, tmp_path):
    fake = FakeCompare(tmp_path / "runs-out", review_json=review / "review.json")
    result = run_review(review, fake, families=["night-clamp", "sky-bounce"])

    assert [option(c, "--tag") for c in fake.renders()] == ["settings-baseline", "settings-seed", "settings-night-clamp",
                                                           "settings-sky-bounce"]
    baseline, seed, night, bounce = fake.renders()
    assert "--tunables" not in baseline and "--seed" not in baseline  # today's values, LuxCore's own seed
    assert "--tunables" not in seed and option(seed, "--seed") == "7"  # the baseline again, one seed apart
    assert option(night, "--tunables") == str(review / "overrides" / "night-clamp.json")
    assert "--seed" not in night and option(night, "--cases-root") == str(review / "packages")
    assert json.loads((review / "overrides" / "night-clamp.json").read_text(encoding="utf-8")) == \
        {"render.radianceClampNight": 90000}

    # every run is summarised, each but the baseline against the baseline's run folder
    baseline_run = result["runs"]["baseline"]["run"]
    summaries = {name: fake.summaries()[i] for i, name in enumerate(["baseline", "seed", "night-clamp", "sky-bounce"])}
    assert "--previous" not in summaries["baseline"]
    for name in ("seed", "night-clamp", "sky-bounce"):
        assert option(summaries[name], "--previous") == baseline_run
        assert option(summaries[name], "--summary") == result["runs"][name]["run"]
    saved = json.loads((review / "runs" / "night-clamp.summary.json").read_text(encoding="utf-8"))
    assert saved["failed"] == ["tm5:alpha"]  # compare --summary exits 1 on a failed mark: the JSON is kept all the same
    assert (review / "runs" / "baseline.summary.json").is_file()


def test_BL_135_review_json_shape_and_atomic_writes(review, tmp_path):
    fake = FakeCompare(tmp_path / "runs-out", review_json=review / "review.json")
    result = run_review(review, fake, families=["night-clamp"])

    assert read_review_json(review) == result
    assert list(result) == ["runs"] and list(result["runs"]) == ["baseline", "seed", "night-clamp"]
    entry = result["runs"]["night-clamp"]
    assert entry.pop("run").startswith(str(tmp_path / "runs-out"))
    assert entry == {"status": "complete", "failedCases": [], "override": {"render.radianceClampNight": 90000},
                     "cases": ["alpha-night"]}
    assert result["runs"]["baseline"]["override"] == {} and result["runs"]["baseline"]["cases"] == \
        ["alpha", "alpha-night", "beta"]
    assert fake.seen_review  # review.json was read whole between runs (it is replaced, never half written)
    assert not list(review.glob("*.tmp"))


def test_BL_135_run_keeps_the_other_keys_of_review_json(review, tmp_path):
    (review / "review.json").write_text(json.dumps({"threshold": 4, "runs": {}}), encoding="utf-8")
    run_review(review, FakeCompare(tmp_path / "runs-out"), families=["adaptation"])
    assert read_review_json(review)["threshold"] == 4


def test_BL_135_night_family_renders_night_cases_only(review, tmp_path):
    fake = FakeCompare(tmp_path / "runs-out")
    run_review(review, fake, families=["night-clamp", "sky-bounce", "adaptation"])
    cases = {option(c, "--tag"): option(c, "--cases").split(",") for c in fake.renders()}
    assert cases["settings-night-clamp"] == ["alpha-night"]  # the sun is off
    assert cases["settings-sky-bounce"] == ["alpha", "beta"]  # the sun is on
    assert cases["settings-adaptation"] == ["alpha", "alpha-night", "beta"]
    assert cases["settings-baseline"] == cases["settings-seed"] == cases["settings-adaptation"]


def test_BL_135_family_with_no_case_in_its_scope_is_an_error(tmp_path):
    folder = tmp_path / "f"
    make_case(folder / "packages", "alpha")  # no night case
    fake = FakeCompare(tmp_path / "runs-out")
    with pytest.raises(ReviewError, match="night-clamp.*no case.*night"):
        run_review(folder, fake, families=["night-clamp"])
    assert fake.calls == []


def test_BL_135_resume_skips_complete_reruns_incomplete(review, tmp_path):
    out = tmp_path / "runs-out"
    first = FakeCompare(out, fail={("settings-sky-bounce", "beta")})  # one case of the family did not render
    result = run_review(review, first, families=["night-clamp", "sky-bounce"])
    bounce = result["runs"]["sky-bounce"]
    assert bounce["status"] == "incomplete" and bounce["failedCases"] == ["beta"]
    assert result["runs"]["night-clamp"]["status"] == "complete"
    assert len(first.summaries()) == 3  # baseline, seed, night-clamp: an incomplete run is not summarised
    assert not (review / "runs" / "sky-bounce.summary.json").exists()

    second = FakeCompare(tmp_path / "runs-again")
    result = run_review(review, second, families=["night-clamp", "sky-bounce"])
    assert [option(c, "--tag") for c in second.renders()] == ["settings-sky-bounce"]
    assert result["runs"]["sky-bounce"]["status"] == "complete" and result["runs"]["sky-bounce"]["failedCases"] == []
    assert [option(c, "--summary") for c in second.summaries()] == [result["runs"]["sky-bounce"]["run"]]
    assert result["runs"]["night-clamp"]["run"] == read_review_json(review)["runs"]["night-clamp"]["run"]

    third = FakeCompare(tmp_path / "runs-third")
    run_review(review, third, families=["night-clamp", "sky-bounce"])
    assert third.calls == []  # everything complete: nothing to do


def test_BL_135_a_run_with_a_missing_final_png_reruns(review, tmp_path):
    first = FakeCompare(tmp_path / "runs-out")
    result = run_review(review, first, families=["night-clamp"])
    (Path(result["runs"]["baseline"]["run"]) / "beta" / "gpu" / "final.png").unlink()  # status says complete; disk says no

    second = FakeCompare(tmp_path / "runs-again")
    run_review(review, second, families=["night-clamp"])
    assert [option(c, "--tag") for c in second.renders()] == ["settings-baseline"]


def test_BL_135_a_complete_run_without_its_summary_is_summarised_not_rerendered(review, tmp_path):
    first = FakeCompare(tmp_path / "runs-out")
    run_review(review, first, families=["night-clamp"])
    (review / "runs" / "seed.summary.json").unlink()

    second = FakeCompare(tmp_path / "runs-again")
    result = run_review(review, second, families=["night-clamp"])
    assert second.renders() == [] and [option(c, "--summary") for c in second.summaries()] == \
        [result["runs"]["seed"]["run"]]
    assert (review / "runs" / "seed.summary.json").is_file()


def test_BL_135_a_run_whose_compare_printed_no_json_is_incomplete(review, tmp_path):
    fake = FakeCompare(tmp_path / "runs-out", no_json={"settings-night-clamp"})
    result = run_review(review, fake, families=["night-clamp"])
    entry = result["runs"]["night-clamp"]
    assert entry["status"] == "incomplete" and entry["run"] is None and entry["failedCases"] == ["alpha-night"]
    assert len(fake.summaries()) == 2  # the baseline and the seed only


def test_BL_135_the_run_goes_on_after_an_incomplete_baseline(review, tmp_path):
    fake = FakeCompare(tmp_path / "runs-out", fail={("settings-baseline", "alpha")})
    result = run_review(review, fake, families=["night-clamp"])
    assert result["runs"]["baseline"]["status"] == "incomplete"
    assert [option(c, "--tag") for c in fake.renders()] == ["settings-baseline", "settings-seed", "settings-night-clamp"]
    night_summary = [c for c in fake.summaries() if "night-clamp" in option(c, "--summary")][0]
    assert option(night_summary, "--previous") == result["runs"]["baseline"]["run"]  # its folder exists: cases compared


def test_BL_135_bad_override_key_stops_before_render(review, tmp_path):
    ledger = copy.deepcopy(LEDGER)
    ledger[1]["key"] = "render.radianceClampNigth"  # mistyped
    fake = FakeCompare(tmp_path / "runs-out")
    with pytest.raises(ReviewError, match="radianceClampNigth"):
        run_review(review, fake, ledger=ledger, families=["adaptation", "night-clamp"])
    assert fake.calls == []  # not even the baseline rendered
    assert not (review / "review.json").exists()


def test_BL_135_default_equal_to_today_is_an_error(review, tmp_path):
    ledger = copy.deepcopy(LEDGER)
    ledger[0]["default"] = 0.816  # adaptation's default is today's value
    fake = FakeCompare(tmp_path / "runs-out")
    with pytest.raises(ReviewError, match="adaptation.*default equals today: nothing to test"):
        run_review(review, fake, ledger=ledger, families=["adaptation"])
    assert fake.calls == []


def test_BL_135_inert_members_are_left_out_of_the_override(review, tmp_path):
    fake = FakeCompare(tmp_path / "runs-out")
    result = run_review(review, fake, families=["sky-bounce"])
    assert result["runs"]["sky-bounce"]["override"] == {"tone.skyBounceMoveMax": 0}  # skyBounceDuvMax stays at 0.005
    saved = json.loads((review / "overrides" / "sky-bounce.json").read_text(encoding="utf-8"))
    assert saved == {"tone.skyBounceMoveMax": 0}


def test_BL_135_a_dict_override_is_refused_with_its_key(review, tmp_path):
    ledger = copy.deepcopy(LEDGER)
    ledger[0]["default"] = {"adaptation": 1}  # a whole dict would replace its branch unchecked
    fake = FakeCompare(tmp_path / "runs-out")
    with pytest.raises(ReviewError, match="tone.adaptation.*leaf"):
        run_review(review, fake, ledger=ledger, families=["adaptation"])
    assert fake.calls == []


def test_BL_135_a_mistyped_family_name_lists_the_known_ones(review, tmp_path):
    fake = FakeCompare(tmp_path / "runs-out")
    with pytest.raises(ReviewError, match="no-such-family.*night-clamp"):
        run_review(review, fake, families=["no-such-family"])
    assert fake.calls == []


def test_BL_135_families_are_the_off_run_records_of_group_4():
    families = settings_review.fitted_families(LEDGER)
    assert list(families) == ["adaptation", "night-clamp", "sky-bounce", "sky-texture-gain"]  # not lamp-glow, not group 3
    assert [r["key"] for r in families["sky-bounce"]] == ["tone.skyBounceMoveMax", "tone.skyBounceDuvMax"]


def test_BL_135_the_real_ledgers_families_all_make_an_override_against_the_real_tunables():
    ledger = settings_ledger.load(settings_review.LEDGER)
    tunables = json.loads(settings_review.TUNABLES.read_text(encoding="utf-8"))
    families = settings_review.fitted_families(ledger)
    assert "sky-texture-gain" in families and "lamp-glow" not in families
    assert [name for name, members in families.items() if settings_review.needs_reexport(members)] == \
        ["roughness-floor"]  # R9: the keys the exporter applies into the package (EXPORT_CLAMPED)
    for name, members in families.items():
        override = settings_review.family_override(name, members, tunables)
        assert override, name
        assert all(not isinstance(v, dict) for v in override.values()), name


# ---- extras ----

def test_BL_135_extra_runs_an_override_file_over_every_case(review, tmp_path):
    extra = tmp_path / "cap-only.json"
    extra.write_text(json.dumps({"tone.adaptation": 0.9}), encoding="utf-8")
    fake = FakeCompare(tmp_path / "runs-out")
    result = run_review(review, fake, families=[], extras={"cap-only": extra})
    assert [option(c, "--tag") for c in fake.renders()] == ["settings-baseline", "settings-seed", "settings-cap-only"]
    call = fake.renders()[2]
    assert option(call, "--tunables") == str(extra) and option(call, "--cases").split(",") == \
        ["alpha", "alpha-night", "beta"]
    assert result["runs"]["cap-only"]["override"] == {"tone.adaptation": 0.9}


def test_BL_135_extra_may_be_empty_but_not_equal_to_today(review, tmp_path):
    empty = tmp_path / "base.json"
    empty.write_text("{}", encoding="utf-8")
    fake = FakeCompare(tmp_path / "runs-out")
    result = run_review(review, fake, families=[], extras={"base": empty})
    assert result["runs"]["base"]["status"] == "complete" and result["runs"]["base"]["override"] == {}

    same = tmp_path / "same.json"
    same.write_text(json.dumps({"tone.adaptation": 0.816}), encoding="utf-8")
    other = FakeCompare(tmp_path / "runs-other")
    with pytest.raises(ReviewError, match="same.*default equals today: nothing to test"):
        run_review(review, other, families=[], extras={"same": same})
    assert other.calls == []


def test_BL_135_extra_with_a_bad_key_or_a_dict_stops_before_render(review, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"tone.adaptaton": 0.9}), encoding="utf-8")
    fake = FakeCompare(tmp_path / "runs-out")
    with pytest.raises(ReviewError, match="adaptaton"):
        run_review(review, fake, families=[], extras={"bad": bad})
    nested = tmp_path / "nested.json"
    nested.write_text(json.dumps({"tone.adaptation": {"x": 1}}), encoding="utf-8")
    with pytest.raises(ReviewError, match="tone.adaptation.*leaf"):
        run_review(review, fake, families=[], extras={"nested": nested})
    assert fake.calls == []


def test_BL_135_extra_name_may_not_be_a_run_name(review, tmp_path):
    extra = tmp_path / "x.json"
    extra.write_text("{}", encoding="utf-8")
    for name in ("baseline", "seed", "night-clamp", "two words"):
        with pytest.raises(ReviewError, match="name"):
            run_review(review, FakeCompare(tmp_path / "runs-out"), families=["night-clamp"], extras={name: extra})


# ---- the export-side family ----

def test_BL_135_package_copy_changes_only_gain(tmp_path):
    src = make_case(tmp_path / "packages", "alpha")
    before = {p.name: p.read_bytes() for p in src.iterdir()}
    dst = tmp_path / "packages-sky-texture-gain" / "alpha"

    settings_review.package_copy(src, dst, 1.0)

    assert {p.name: p.read_bytes() for p in src.iterdir()} == before  # the source is untouched
    assert (dst / "scene.glb").read_bytes() == GLB and (dst / "case.json").read_bytes() == before["case.json"]
    old = json.loads(before["scene.sh3d_render.json"])
    new = json.loads((dst / "scene.sh3d_render.json").read_bytes())
    assert new["environment"]["sky"]["texture"]["gain"] == 1.0 and old["environment"]["sky"]["texture"]["gain"] == 24281.0
    new["environment"]["sky"]["texture"]["gain"] = old["environment"]["sky"]["texture"]["gain"]
    assert new == old  # nothing else moved
    assert sorted(p.name for p in dst.iterdir()) == sorted(before)  # the same files


def test_BL_135_package_copy_overwrites_an_earlier_copy_and_needs_a_sky_texture(tmp_path):
    src = make_case(tmp_path / "packages", "alpha")
    dst = tmp_path / "copy"
    settings_review.package_copy(src, dst, 2.0)
    settings_review.package_copy(src, dst, 1.0)  # a rerun: the same folder again
    assert json.loads((dst / "scene.sh3d_render.json").read_text())["environment"]["sky"]["texture"]["gain"] == 1.0
    plain = make_case(tmp_path / "packages", "plain", texture=False)
    with pytest.raises(ReviewError, match="plain.*sky texture"):
        settings_review.package_copy(plain, tmp_path / "copy-plain", 1.0)


def test_BL_135_export_side_family_renders_package_copies_with_no_tunables(review, tmp_path):
    before = {p: p.read_bytes() for p in (review / "packages").rglob("*") if p.is_file()}
    fake = FakeCompare(tmp_path / "runs-out")
    result = run_review(review, fake, families=["sky-texture-gain"])

    call = [c for c in fake.renders() if option(c, "--tag") == "settings-sky-texture-gain"][0]
    assert "--tunables" not in call and "--seed" not in call
    assert option(call, "--cases-root") == str(review / "packages-sky-texture-gain")
    assert option(call, "--cases").split(",") == ["alpha", "alpha-night"]  # beta has no sky texture
    assert sorted(p.name for p in (review / "packages-sky-texture-gain").iterdir()) == ["alpha", "alpha-night"]
    for case in ("alpha", "alpha-night"):
        copy_json = json.loads((review / "packages-sky-texture-gain" / case / "scene.sh3d_render.json").read_text())
        assert copy_json["environment"]["sky"]["texture"]["gain"] == 1
    assert result["runs"]["sky-texture-gain"]["override"] == {"sky.textureGain": 1}
    assert result["runs"]["sky-texture-gain"]["cases"] == ["alpha", "alpha-night"]
    assert {p: p.read_bytes() for p in (review / "packages").rglob("*") if p.is_file()} == before
    # its summary is still against the baseline of the whole pack
    summary = [c for c in fake.summaries() if "sky-texture-gain" in option(c, "--summary")][0]
    assert option(summary, "--previous") == result["runs"]["baseline"]["run"]


def test_BL_135_a_family_mixing_package_and_renderer_keys_is_an_error(review, tmp_path):
    ledger = copy.deepcopy(LEDGER)
    ledger.append(record("render.radianceClamp", 90000, 1000, "sky-texture-gain"))  # a renderer key in that family
    with pytest.raises(ReviewError, match="sky-texture-gain.*both"):
        run_review(review, FakeCompare(tmp_path / "runs-out"), ledger=ledger, families=["sky-texture-gain"])


# ---- a family the exporter clamps (R9) ----

def reexport_review(tmp_path, with_packages=True, cases=("alpha", "alpha-night", "beta")):
    """A review folder holding the pack, and packages-roughness-floor/ holding `cases` exported with the floor off."""
    folder = tmp_path / "settings-test"
    make_case(folder / "packages", "alpha")
    make_case(folder / "packages", "alpha-night", sun=False)
    make_case(folder / "packages", "beta", texture=False)
    if with_packages:
        for case in cases:
            make_case(folder / "packages-roughness-floor", case, export_overrides=FLOOR_OFF)
    return folder


def test_BL_135_a_family_the_exporter_clamps_refuses_to_run_without_its_reexport(tmp_path):
    folder = reexport_review(tmp_path, with_packages=False)
    fake = FakeCompare(tmp_path / "runs-out")
    with pytest.raises(ReviewError) as error:
        run_review(folder, fake, ledger=LEDGER + [ROUGHNESS], families=["roughness-floor"])
    message = str(error.value)
    assert "roughness-floor" in message and str(folder / "packages-roughness-floor") in message
    assert "-Dsunroom.compare.exportOverrides=roughnessFloor=0" in message
    assert "init" in message and "--family roughness-floor" in message
    assert fake.calls == [] and not (folder / "review.json").exists()  # not even the baseline rendered


def test_BL_135_a_reexported_family_renders_its_own_packages_with_its_override(tmp_path):
    folder = reexport_review(tmp_path)
    fake = FakeCompare(tmp_path / "runs-out")
    result = run_review(folder, fake, ledger=LEDGER + [ROUGHNESS], families=["roughness-floor"])

    call = [c for c in fake.renders() if option(c, "--tag") == "settings-roughness-floor"][0]
    assert option(call, "--cases-root") == str(folder / "packages-roughness-floor")
    assert option(call, "--tunables") == str(folder / "overrides" / "roughness-floor.json")  # the renderer's clamp off too
    assert json.loads((folder / "overrides" / "roughness-floor.json").read_text()) == {"roughnessFloor": 0}
    assert option(call, "--cases").split(",") == ["alpha", "alpha-night", "beta"]
    assert result["runs"]["roughness-floor"]["status"] == "complete"
    baseline = [c for c in fake.renders() if option(c, "--tag") == "settings-baseline"][0]
    assert option(baseline, "--cases-root") == str(folder / "packages")  # the baseline is the pack as exported today
    summary = [c for c in fake.summaries() if "roughness-floor" in option(c, "--summary")][0]
    assert option(summary, "--previous") == result["runs"]["baseline"]["run"]


def test_BL_135_a_reexported_family_needs_every_case_of_its_scope(tmp_path):
    folder = reexport_review(tmp_path, cases=("alpha", "beta"))  # the night case was not re-exported
    fake = FakeCompare(tmp_path / "runs-out")
    with pytest.raises(ReviewError, match="alpha-night") as error:
        run_review(folder, fake, ledger=LEDGER + [ROUGHNESS], families=["roughness-floor"])
    assert "--family roughness-floor" in str(error.value)
    assert fake.calls == []


def test_BL_135_a_complete_reexported_run_is_skipped_without_its_packages(tmp_path):
    folder = reexport_review(tmp_path)
    run_review(folder, FakeCompare(tmp_path / "runs-out"), ledger=LEDGER + [ROUGHNESS], families=["roughness-floor"])
    import shutil
    shutil.rmtree(folder / "packages-roughness-floor")
    again = FakeCompare(tmp_path / "runs-again")
    run_review(folder, again, ledger=LEDGER + [ROUGHNESS], families=["roughness-floor"])
    assert again.calls == []


def test_BL_135_init_family_copies_into_the_familys_own_folder(tmp_path, capsys):
    source = tmp_path / "windows-out" / "compare"
    make_case(source, "alpha", export_overrides=FLOOR_OFF)
    make_case(source, "beta", sun=False, export_overrides=FLOOR_OFF)
    folder = tmp_path / "settings-x"

    names = settings_review.init(source, folder, family="roughness-floor", ledger=LEDGER + [ROUGHNESS])

    assert names == ["alpha", "beta"]
    assert sorted(p.name for p in (folder / "packages-roughness-floor").iterdir()) == ["alpha", "beta"]
    assert not (folder / "packages").exists()  # the pack's own folder is not touched
    for name in ("case.json", "scene.glb", "scene.sh3d_render.json"):
        assert (folder / "packages-roughness-floor" / "alpha" / name).read_bytes() == (source / "alpha" / name).read_bytes()
    # a second export (the review homes) adds to it, and never replaces a case it holds
    other = tmp_path / "review-export"
    make_case(other, "bedroom", export_overrides=FLOOR_OFF)
    settings_review.init(other, folder, family="roughness-floor", ledger=LEDGER + [ROUGHNESS])
    assert sorted(p.name for p in (folder / "packages-roughness-floor").iterdir()) == ["alpha", "bedroom", "beta"]
    with pytest.raises(ReviewError, match="alpha.*already"):
        settings_review.init(source, folder, family="roughness-floor", ledger=LEDGER + [ROUGHNESS])


def test_BL_135_init_family_refuses_an_unknown_family_and_one_that_needs_no_reexport(tmp_path):
    source = tmp_path / "export"
    make_case(source, "alpha", export_overrides=FLOOR_OFF)
    ledger = LEDGER + [ROUGHNESS]
    with pytest.raises(ReviewError, match="no-such-family.*roughness-floor"):
        settings_review.init(source, tmp_path / "f1", family="no-such-family", ledger=ledger)
    with pytest.raises(ReviewError, match="night-clamp.*no re-export"):
        settings_review.init(source, tmp_path / "f2", family="night-clamp", ledger=ledger)
    assert not (tmp_path / "f1").exists() and not (tmp_path / "f2").exists()


def test_BL_135_init_family_refuses_a_source_exported_without_the_override(tmp_path):
    source = tmp_path / "export"
    make_case(source, "alpha", export_overrides=FLOOR_OFF)
    make_case(source, "beta")  # a plain export: its roughness floor is today's
    make_case(source, "gamma", export_overrides={"roughnessFloor": 0.05})
    folder = tmp_path / "settings-x"
    with pytest.raises(ReviewError, match="beta") as error:
        settings_review.init(source, folder, family="roughness-floor", ledger=LEDGER + [ROUGHNESS])
    assert "-Dsunroom.compare.exportOverrides=roughnessFloor=0" in str(error.value)
    assert not (folder / "packages-roughness-floor").exists()  # nothing copied
    (source / "beta").rename(tmp_path / "beta-aside")
    with pytest.raises(ReviewError, match="gamma"):
        settings_review.init(source, folder, family="roughness-floor", ledger=LEDGER + [ROUGHNESS])


def test_BL_135_init_family_on_the_command_line_reads_the_real_ledger(tmp_path, capsys):
    source = tmp_path / "export"
    make_case(source, "alpha", export_overrides=FLOOR_OFF)
    folder = tmp_path / "settings-x"
    assert settings_review.main(["init", "--folder", str(folder), "--family", "roughness-floor", str(source)]) == 0
    assert capsys.readouterr().out.strip() == str(folder)
    assert (folder / "packages-roughness-floor" / "alpha" / "case.json").is_file()
    with pytest.raises(SystemExit, match="no-such-family"):
        settings_review.main(["init", "--folder", str(folder), "--family", "no-such-family", str(source)])


# ---- init ----

def test_BL_135_init_copies_every_case_folder(tmp_path, capsys):
    source = tmp_path / "windows-out" / "compare"
    make_case(source, "alpha")
    make_case(source, "beta", sun=False)
    (source / "stray-file.txt").write_text("not a case")
    (source / "empty-folder").mkdir()
    folder = tmp_path / "settings-x"

    assert settings_review.main(["init", "--folder", str(folder), str(source)]) == 0

    assert capsys.readouterr().out.strip() == str(folder)
    assert sorted(p.name for p in (folder / "packages").iterdir()) == ["alpha", "beta"]
    for case in ("alpha", "beta"):
        for name in ("case.json", "scene.glb", "scene.sh3d_render.json"):
            assert (folder / "packages" / case / name).read_bytes() == (source / case / name).read_bytes()
    # a second source adds its cases to the same folder (the pack's export, then the review export)
    other = tmp_path / "review-export"
    make_case(other, "bedroom")
    assert settings_review.main(["init", "--folder", str(folder), str(other)]) == 0
    assert sorted(p.name for p in (folder / "packages").iterdir()) == ["alpha", "bedroom", "beta"]


def test_BL_135_init_never_overwrites_a_case_it_already_holds(tmp_path):
    source = tmp_path / "export"
    make_case(source, "alpha")
    folder = tmp_path / "settings-x"
    settings_review.init(source, folder)
    (folder / "packages" / "alpha" / "scene.glb").write_bytes(b"changed since")
    with pytest.raises(ReviewError, match="alpha.*already"):
        settings_review.init(source, folder)
    assert (folder / "packages" / "alpha" / "scene.glb").read_bytes() == b"changed since"


def test_BL_135_init_of_a_folder_with_no_case_is_an_error(tmp_path):
    (tmp_path / "export").mkdir()
    with pytest.raises(ReviewError, match="no case"):
        settings_review.init(tmp_path / "export", tmp_path / "settings-x")


def test_BL_135_run_without_init_is_an_error(tmp_path):
    with pytest.raises(ReviewError, match="init"):
        run_review(tmp_path / "empty", FakeCompare(tmp_path / "runs-out"), families=[])


# ---- the real runner ----

def test_BL_135_the_real_runner_calls_compare_py_and_returns_its_stdout(monkeypatch):
    seen = {}

    class Done:
        returncode, stdout = 1, '{"ok": true}'

    def fake_run(command, **kwargs):
        seen["command"], seen["kwargs"] = command, kwargs
        return Done()

    monkeypatch.setattr(settings_review.subprocess, "run", fake_run)
    assert settings_review.run_compare(["--summary", "RUN"]) == (1, '{"ok": true}')
    assert seen["command"][1:] == [str(settings_review.COMPARE), "--summary", "RUN"]
    assert seen["kwargs"]["text"] is True and seen["kwargs"]["stdin"] is not None
    assert "stderr" not in seen["kwargs"]  # compare's progress goes to the console: the run is hours long
