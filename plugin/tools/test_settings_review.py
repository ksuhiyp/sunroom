# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The settings review's `init` and `run` (BL-135; Phase 2 Plan 9 part 3, spec 2026-12-06 §5.2): the exported case folders
copied into a review folder, then the baseline, a seed run and one comparison run per fitted family of the ledger. A
fake runner stands in for compare.py: it records its argument list and writes the run folders a render would, so no
GPU and no renderer are used.
Run with render-core/.venv/bin/pytest (NumPy and the renderer's package come from that venv)."""
import copy
import json
import shutil
from pathlib import Path

import pytest
from PIL import Image

import compare
import delta_e
import eye_questions
import settings_ledger
import settings_review
import verdict_page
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


def make_case(root: Path, case_id: str, sun: bool = True, texture: bool = True, export_overrides=None,
              sha: str | None = None) -> Path:
    """An exported case folder: case.json (with `exportOverrides` when given, as ComparisonWinTest writes it, and the
    home's `homeSha256` when given), the package and its glb."""
    folder = root / case_id
    folder.mkdir(parents=True)
    info = {"id": case_id, "variant": "day" if sun else "night"}
    if export_overrides is not None:
        info["exportOverrides"] = export_overrides
    if sha is not None:
        info["homeSha256"] = sha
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


def test_BL_135_a_summary_records_the_run_it_was_made_against(review, tmp_path):
    result = run_review(review, FakeCompare(tmp_path / "runs-out"), families=["night-clamp"])
    held = lambda name: json.loads((review / "runs" / f"{name}.summary.json").read_text(encoding="utf-8"))  # noqa: E731
    assert held("baseline")["summaryPrevious"] is None  # the baseline has nothing to be compared with
    assert held("night-clamp")["summaryPrevious"] == result["runs"]["baseline"]["run"]  # `judge` checks this
    assert held("night-clamp")["summaryRun"] == result["runs"]["night-clamp"]["run"]  # and this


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


def test_BL_135_the_real_ledgers_families_against_the_real_tunables():
    """The review's verdicts are applied (BL-135): a family that was kept is still at its fitted value, so it makes an
    override (a leaf each) against the real tunables; one that was dropped is at its default, so its override is empty and
    `family_override` says there is nothing to test."""
    ledger = settings_ledger.load(settings_review.LEDGER)
    tunables = json.loads(settings_review.TUNABLES.read_text(encoding="utf-8"))
    families = settings_review.fitted_families(ledger)
    assert "sky-texture-gain" in families and "lamp-glow" not in families
    assert [name for name, members in families.items() if settings_review.needs_reexport(members)] == \
        ["roughness-floor"]  # R9: the keys the exporter applies into the package (EXPORT_CLAMPED)
    dropped = [name for name, members in families.items() if all(m.get("verdict") == "dropped" for m in members)]
    kept = [name for name in families if name not in dropped]
    assert "roughness-floor" in dropped and "sky-texture-gain" in kept
    for name in kept:
        override = settings_review.family_override(name, families[name], tunables)
        assert override, name
        assert all(not isinstance(v, dict) for v in override.values()), name
    for name in dropped:
        with pytest.raises(ReviewError, match=f"{name}: default equals today: nothing to test"):
            settings_review.family_override(name, families[name], tunables)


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


def extra_file(tmp_path, override, name="interaction.json"):
    path = tmp_path / name
    path.write_text(json.dumps(override), encoding="utf-8")
    return path


def test_BL_135_an_extra_with_the_exporter_clamped_key_renders_the_reexported_packages(tmp_path):
    folder = reexport_review(tmp_path)
    override = {"tone.adaptation": 1, "roughnessFloor": 0}  # the interaction run: a dropped default of each kind
    extra = extra_file(tmp_path, override)
    fake = FakeCompare(tmp_path / "runs-out")

    result = run_review(folder, fake, ledger=LEDGER + [ROUGHNESS], families=[], extras={"interaction": extra})

    call = [c for c in fake.renders() if option(c, "--tag") == "settings-interaction"][0]
    assert option(call, "--cases-root") == str(folder / "packages-roughness-floor")
    assert option(call, "--tunables") == str(extra)  # the file as it is: the renderer's own clamp at 0 is a no-op
    assert json.loads(extra.read_text(encoding="utf-8")) == override
    assert option(call, "--cases").split(",") == ["alpha", "alpha-night", "beta"]
    assert result["runs"]["interaction"]["status"] == "complete" and result["runs"]["interaction"]["override"] == override
    baseline = [c for c in fake.renders() if option(c, "--tag") == "settings-baseline"][0]
    assert option(baseline, "--cases-root") == str(folder / "packages")  # only the extra moves to the re-export


FLOOR_OFF_TUNABLES = {**TUNABLES, "roughnessFloor": 0}  # the shipped tunables once the floor is dropped (its default)


def base_spec(folder, extra):
    cases = [settings_review.ReviewCase(case, folder / "packages" / case, sun, texture)
             for case, sun, texture in (("alpha", True, True), ("alpha-night", False, True), ("beta", True, False))]
    return settings_review.Spec("base", "extra", cases, file=extra)


def test_BL_135_a_no_op_extra_of_exporter_clamped_keys_selects_the_re_exported_packages(tmp_path):
    """The base run of Task 14: roughnessFloor is at its default in today's tunables, so `{"roughnessFloor": 0}` changes
    no tunable, but it selects packages-roughness-floor/ (exported with the shipped plugin's floor), not packages/."""
    folder = reexport_review(tmp_path)
    extra = extra_file(tmp_path, {"roughnessFloor": 0}, "base.json")
    fitted = settings_review.fitted_families(LEDGER + [ROUGHNESS])
    spec = base_spec(folder, extra)

    override = settings_review.resolve_override(spec, FLOOR_OFF_TUNABLES, folder, fitted)

    assert override == {"roughnessFloor": 0}
    assert spec.packages_of == "roughness-floor" and spec.reexport is True

    fake = FakeCompare(tmp_path / "runs-out")
    result = run_review(folder, fake, ledger=LEDGER + [ROUGHNESS], tunables=FLOOR_OFF_TUNABLES, families=[],
                        extras={"base": extra})
    call = [c for c in fake.renders() if option(c, "--tag") == "settings-base"][0]
    assert option(call, "--cases-root") == str(folder / "packages-roughness-floor")
    assert result["runs"]["base"]["status"] == "complete" and result["runs"]["base"]["override"] == {"roughnessFloor": 0}


def test_BL_135_a_no_op_extra_mixing_a_clamped_key_with_another_key_is_still_refused(tmp_path):
    folder = reexport_review(tmp_path)
    fitted = settings_review.fitted_families(LEDGER + [ROUGHNESS])
    for override in ({"roughnessFloor": 0, "tone.adaptation": 0.816},  # a clamped key and a no-op tunable
                     {"tone.adaptation": 0.816}):  # no clamped key at all
        extra = extra_file(tmp_path, override, "mixed.json")
        with pytest.raises(ReviewError, match="base: default equals today: nothing to test"):
            settings_review.resolve_override(base_spec(folder, extra), FLOOR_OFF_TUNABLES, folder, fitted)
        fake = FakeCompare(tmp_path / "runs-out")
        with pytest.raises(ReviewError, match="nothing to test"):
            run_review(folder, fake, ledger=LEDGER + [ROUGHNESS], tunables=FLOOR_OFF_TUNABLES, families=[],
                       extras={"mixed": extra})
        assert fake.calls == []


def test_BL_135_an_extra_without_an_exporter_clamped_key_renders_the_pack(tmp_path):
    folder = reexport_review(tmp_path)  # the re-exported packages are there and are not used
    extra = extra_file(tmp_path, {"tone.adaptation": 1}, "cap-only.json")
    fake = FakeCompare(tmp_path / "runs-out")

    run_review(folder, fake, ledger=LEDGER + [ROUGHNESS], families=[], extras={"cap-only": extra})

    call = [c for c in fake.renders() if option(c, "--tag") == "settings-cap-only"][0]
    assert option(call, "--cases-root") == str(folder / "packages")
    assert option(call, "--tunables") == str(extra)


def test_BL_135_an_extra_needs_the_reexport_a_family_run_needs(tmp_path):
    folder = reexport_review(tmp_path, with_packages=False)
    fake = FakeCompare(tmp_path / "runs-out")
    extra = extra_file(tmp_path, {"roughnessFloor": 0})
    with pytest.raises(ReviewError) as error:
        run_review(folder, fake, ledger=LEDGER + [ROUGHNESS], families=[], extras={"interaction": extra})
    message = str(error.value)
    assert "roughness-floor" in message and str(folder / "packages-roughness-floor") in message
    assert "-Dsunroom.compare.exportOverrides=roughnessFloor=0" in message
    assert "init" in message and "--family roughness-floor" in message
    assert fake.calls == [] and not (folder / "review.json").exists()  # not even the baseline rendered

    partial = reexport_review(tmp_path / "partial", cases=("alpha", "beta"))  # the night case was not re-exported
    with pytest.raises(ReviewError, match="alpha-night") as error:
        run_review(partial, fake, ledger=LEDGER + [ROUGHNESS], families=[], extras={"interaction": extra})
    assert "--family roughness-floor" in str(error.value) and fake.calls == []


def test_BL_135_an_extra_holds_the_exporter_clamped_key_at_its_default_only(tmp_path):
    folder = reexport_review(tmp_path)
    fake = FakeCompare(tmp_path / "runs-out")
    extra = extra_file(tmp_path, {"roughnessFloor": 0.02})  # the re-exported packages hold the default, not 0.02
    with pytest.raises(ReviewError, match="roughnessFloor.*0.02.*default 0|roughnessFloor.*default"):
        run_review(folder, fake, ledger=LEDGER + [ROUGHNESS], families=[], extras={"interaction": extra})
    assert fake.calls == [] and not (folder / "review.json").exists()


def test_BL_135_an_extra_with_clamped_keys_of_two_families_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_review, "EXPORT_CLAMPED", {"roughnessFloor", "render.radianceClampNight"})
    folder = reexport_review(tmp_path)
    fake = FakeCompare(tmp_path / "runs-out")
    extra = extra_file(tmp_path, {"roughnessFloor": 0, "render.radianceClampNight": 90000})
    with pytest.raises(ReviewError, match="roughness-floor.*night-clamp|night-clamp.*roughness-floor"):
        run_review(folder, fake, ledger=LEDGER + [ROUGHNESS], families=[], extras={"interaction": extra})
    assert fake.calls == []


def test_BL_135_a_complete_extra_is_skipped_without_the_reexported_packages(tmp_path):
    folder = reexport_review(tmp_path)
    extra = extra_file(tmp_path, {"roughnessFloor": 0})
    run_review(folder, FakeCompare(tmp_path / "runs-out"), ledger=LEDGER + [ROUGHNESS], families=[],
               extras={"interaction": extra})
    shutil.rmtree(folder / "packages-roughness-floor")
    again = FakeCompare(tmp_path / "runs-again")
    run_review(folder, again, ledger=LEDGER + [ROUGHNESS], families=[], extras={"interaction": extra})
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


# ---- judge and apply: rule A (spec §4) ----

SHA = {"example7": "e" * 64, "modern-flat": "f" * 64, "alps-hotel": "a" * 64, "bedroom": "b" * 64,
       "factory-house": "c" * 64}
HOMES = {sha: home for home, sha in SHA.items()}  # {sha256: home id}, as `home_shas` reads golden/scenes.json
GREY, LIGHT = (100, 100, 100), (200, 200, 200)  # a render, and one that differs from it in every pixel


def mark(passes):
    """A mark of `compare.py --summary`: {value, bar, pass}; no value for no verdict."""
    return {"value": None if passes is None else 1.0, "bar": 1.0, "pass": passes}


def checks_of(marks: dict) -> dict:
    return {"checks": {name: mark(passes) for name, passes in marks.items()}}


def home(marks=(), pick=None, incomplete=False, visible=False):
    """What `decide` is given for a home: its mark defects, its pick, whether it is incomplete (the flat form: one
    group, `visible` when a case of it differs visibly)."""
    return {"marks": list(marks), "pick": pick, "incomplete": incomplete, "visible": visible}


def fitted(*homes):
    return {"fittedOn": list(homes) if homes else None}


def test_BL_135_mark_flip_pass_to_fail_only():
    baseline = checks_of({"tm5:a": True, "tm6:a": False, "c:a": True, "wallB:a": None, "ex1:a": True, "cw1:b": True})
    other = checks_of({"tm5:a": False, "tm6:a": False, "c:a": True, "wallB:a": False, "ex1:a": None, "cw1:b": False,
                       "tm6:c": False})
    # pass -> fail: tm5:a and cw1:b. fail -> fail (tm6:a), pass -> pass, no verdict before (wallB:a) or after (ex1:a),
    # and a mark the baseline lacks (tm6:c) are no defect
    assert settings_review.mark_defects(baseline, other) == {"a": ["tm5:a"], "b": ["cw1:b"]}
    assert settings_review.mark_defects(baseline, baseline) == {}


def test_BL_135_comparative_noise_mark_counts():
    """`noise:` and `nightW:` compare `other`'s run with the baseline's run: a failing one is a defect whatever the
    baseline's summary says of its own marks of that name (a lamp case's, against its glow-off render)."""
    baseline = checks_of({"tm5:a": True, "noise:lamp": False, "noise:lamp2": True})
    other = checks_of({"tm5:a": True, "noise:a": False, "noise:b": True, "nightW:n": False, "noise:lamp": False,
                       "noise:lamp2": False})
    other["checks"]["noise:nofigures"] = {"value": None, "bar": None, "pass": False}  # its render is missing
    assert settings_review.mark_defects(baseline, other) == {"a": ["noise:a"], "n": ["nightW:n"],
                                                             "lamp": ["noise:lamp"], "lamp2": ["noise:lamp2"]}


def test_BL_135_home_of_reads_the_hash_of_the_case():
    assert settings_review.home_of({"id": "example7-night", "homeSha256": SHA["example7"]}, HOMES) == "example7"
    with pytest.raises(ReviewError, match="x-night.*homeSha256"):
        settings_review.home_of({"id": "x-night"}, HOMES)
    with pytest.raises(ReviewError, match="x.*dddddddddddd.*golden/scenes.json"):
        settings_review.home_of({"id": "x", "homeSha256": "d" * 64}, HOMES)


def test_BL_135_home_shas_reads_both_scene_files(tmp_path):
    (tmp_path / "golden").mkdir()
    entry = lambda name, sha: {"id": name, "sha256": sha}  # noqa: E731
    (tmp_path / "golden" / "scenes.json").write_text(json.dumps({"scenes": [entry("one", "1" * 64)]}), encoding="utf-8")
    assert settings_review.home_shas(tmp_path) == {"1" * 64: "one"}  # no local file: the golden ones
    (tmp_path / "golden" / "local-scenes.json").write_text(json.dumps({"scenes": [entry("two", "2" * 64)]}),
                                                           encoding="utf-8")
    assert settings_review.home_shas(tmp_path) == {"1" * 64: "one", "2" * 64: "two"}
    (tmp_path / "golden" / "local-scenes.json").write_text(json.dumps({"scenes": [entry("three", "1" * 64)]}),
                                                           encoding="utf-8")
    with pytest.raises(ReviewError, match="one.*three|three.*one"):  # one file under two ids: a home is a file
        settings_review.home_shas(tmp_path)


def test_BL_135_kept_needs_two_homes_one_unfitted():
    pack = {"example7", "modern-flat", "rent-A9"}
    record = fitted("example7", "modern-flat")
    decide = lambda homes: settings_review.decide(record, homes, pack)  # noqa: E731
    assert decide({"example7": home(["tm5:a"]), "bedroom": home(["tm5:b"])}) == "kept"  # two homes, one not fitted on
    assert decide({"example7": home(["tm5:a"]), "bedroom": home(pick="today")}) == "kept"  # a pick for today's counts
    assert decide({"bedroom": home(["tm5:b"])}) == "dropped"  # one home is not enough
    assert decide({"example7": home(["tm5:a"]), "modern-flat": home(["tm5:b"])}) != "kept"  # both fitted on
    assert decide({"example7": home(["tm5:a"]), "rent-A9": home(["tm5:b"])}) == "kept"  # rent-A9 is not in fittedOn
    assert decide({"example7": home(), "bedroom": home()}) == "dropped"  # no defect anywhere


def test_BL_135_null_fitted_means_every_pack_home():
    pack = {"example7", "modern-flat", "rent-A9"}
    record = fitted()  # fittedOn null: the strict reading, fitted on the whole pack
    two_pack = {"example7": home(["a"]), "modern-flat": home(["b"])}
    assert settings_review.decide(record, two_pack, pack) == "conflict"  # not kept: both are pack homes
    one_each = {"example7": home(["a"]), "bedroom": home(["b"])}
    assert settings_review.decide(record, one_each, pack) == "kept"
    assert settings_review.decide(record, {"bedroom": home(["a"]), "factory-house": home(["b"])}, pack) == "kept"


def test_BL_135_pick_same_or_default_is_no_defect():
    record, pack = fitted("example7"), {"example7"}
    for pick in ("same", "default", "none"):
        homes = {"example7": home(["tm5:a"]), "bedroom": home(pick=pick, visible=True)}
        assert settings_review.decide(record, homes, pack) == "dropped", pick  # answered, and not for today's
    homes = {"example7": home(["tm5:a"]), "bedroom": home(pick="today", visible=True)}
    assert settings_review.decide(record, homes, pack) == "kept"


def test_BL_135_conflict_when_only_fitted_homes_fail_marks():
    record, pack = fitted("example7", "modern-flat"), {"example7", "modern-flat"}
    homes = {"example7": home(["a"]), "modern-flat": home(["b"]), "bedroom": home(pick="same", visible=True)}
    assert settings_review.decide(record, homes, pack) == "conflict"
    assert settings_review.decide(record, {"example7": home(["a"]), "modern-flat": home()}, pack) == "dropped"


def test_BL_135_incomplete_home_decides_nothing():
    record, pack = fitted("example7", "modern-flat"), {"example7", "modern-flat"}
    homes = {"example7": home(["a"]), "bedroom": home(incomplete=True)}
    assert settings_review.decide(record, homes, pack) == "incomplete"  # not dropped: the home may show a defect
    homes["modern-flat"] = home(["b"])
    assert settings_review.decide(record, homes, pack) == "incomplete"  # nor a conflict: bedroom may make it kept
    homes["factory-house"] = home(["c"])
    assert settings_review.decide(record, homes, pack) == "kept"  # evidence enough already: more cannot undo it


def test_BL_135_needs_picks_for_a_visible_unpicked_group_of_an_unfitted_home():
    record, pack = fitted("example7"), {"example7"}
    decide = lambda homes: settings_review.decide(record, homes, pack)  # noqa: E731
    assert decide({"example7": home(["a"]), "bedroom": home(visible=True)}) == "needs-picks"
    assert decide({"example7": home(["a"]), "bedroom": home(visible=False)}) == "dropped"  # nothing to see
    assert decide({"example7": home(visible=True), "modern-flat": home(["a"], visible=True)}) == "dropped"  # has marks
    # a fitted home's pair is never asked (a pick on it is not needed for the rule)
    assert decide({"example7": home(["a"], visible=True), "bedroom": home()}) == "dropped"
    # a home's views share their (day or night) group's pick: one pick per group
    groups = lambda day, night: {"marks": [], "incomplete": False, "groups": {  # noqa: E731
        "day": {"visible": True, "pick": day}, "night": {"visible": True, "pick": night}}}
    assert decide({"example7": home(["a"]), "bedroom": groups("same", None)}) == "needs-picks"  # night unpicked
    assert decide({"example7": home(["a"]), "bedroom": groups("same", "none")}) == "dropped"
    assert decide({"example7": home(["a"]), "bedroom": groups("same", "today")}) == "kept"


class Folder:
    """A review folder `judge` reads: the cases in packages/ (case.json with the home's hash), a baseline run, a seed run
    (the baseline's marks again, by default), one run per family with its summary, and review.json. A run's PNGs are
    grey, or light where the case is in `differs`."""

    def __init__(self, tmp_path, cases: dict, baseline_checks=None):
        self.folder, self.out = tmp_path / "settings-judge", tmp_path / "runs-out"
        for case, (home_id, sun) in cases.items():
            make_case(self.folder / "packages", case, sun=sun, texture=False, sha=SHA[home_id])
        self.review = {"runs": {}}
        self.add_run("baseline", list(cases), baseline_checks or {}, previous=None)
        self.add_run("seed", list(cases), baseline_checks or {})

    def add_run(self, name, cases, checks, differs=(), previous="baseline", complete=True):
        run = self.out / f"{len(self.review['runs']) + 1:02d}-{name}"
        for case in cases:
            png = run / case / "gpu" / "final.png"
            png.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (16, 12), LIGHT if case in differs else GREY).save(png)
        self.review["runs"][name] = {"run": str(run), "status": "complete" if complete else "incomplete",
                                     "failedCases": [] if complete else [cases[0]], "override": {}, "cases": list(cases)}
        used = None if previous is None else self.review["runs"][previous]["run"]
        summary = {"run": str(run), "summaryRun": str(run), "summaryPrevious": used, **checks_of(checks)}
        settings_review.write_json(self.folder / "runs" / f"{name}.summary.json", summary)
        self.save()
        return run

    def save(self, **more):
        self.review.update(more)
        settings_review.write_json(self.folder / "review.json", self.review)

    def judge(self, ledger, pack, runner=None, **kwargs):
        def never(argv):
            raise AssertionError(f"compare.py was called: {argv}")
        return settings_review.judge(self.folder, runner or never, ledger, HOMES, pack, **kwargs)


def fitted_record(key, family, fitted_on, scope="all"):
    return dict(record(key, 1, 0, family, scope), fittedOn=fitted_on)


def marks_all(cases, name="tm5", passes=True):
    return {f"{name}:{case}": passes for case in cases}


EXAMPLE7 = ["example7", "example7-night", "example7-dusk", "example7-low-sun", "example7-twilight", "example7-lamps-day",
            "example7-lamps-night", "example7-pendant-day", "example7-dof", "example7-panorama"]


def test_BL_135_ten_example7_cases_are_one_home(tmp_path):
    cases = {**{case: ("example7", "night" not in case) for case in EXAMPLE7}, "modern-flat": ("modern-flat", True),
             "bedroom": ("bedroom", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    flips = {**marks_all(EXAMPLE7, passes=False), "tm5:modern-flat": True, "tm5:bedroom": True}
    folder.add_run("adaptation", list(cases), flips)
    ledger = [fitted_record("tone.adaptation", "adaptation", None)]  # fitted on every pack home
    pack = EXAMPLE7 + ["modern-flat"]  # bedroom is a review home, not in the pack

    judged = folder.judge(ledger, pack)["adaptation"]

    assert sorted(judged["homes"]) == ["bedroom", "example7", "modern-flat"]
    assert sorted(judged["homes"]["example7"]["marks"]) == sorted(f"tm5:{case}" for case in EXAMPLE7)
    assert judged["homes"]["modern-flat"]["marks"] == [] and judged["homes"]["bedroom"]["marks"] == []
    assert judged["outcome"] == "dropped"  # ten flips are one defect home, and one is not enough
    assert judged["fittedOn"] == ["example7", "modern-flat"]  # null: the pack's homes (bedroom is not in it)

    flips["tm5:bedroom"] = False  # a second home, one the setting was not fitted on
    folder.add_run("adaptation", list(cases), flips)
    assert folder.judge(ledger, pack)["adaptation"]["outcome"] == "kept"


def test_BL_135_judge_writes_the_judged_shape(tmp_path):
    cases = {"alpha": ("example7", True), "alpha-night": ("example7", False), "beta": ("bedroom", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    run = folder.add_run("adaptation", list(cases), {**marks_all(cases), "tm5:beta": False}, differs=("alpha-night",))
    ledger = [fitted_record("tone.adaptation", "adaptation", ["example7"])]

    judged = folder.judge(ledger, ["alpha", "alpha-night"])["adaptation"]

    saved = read_review_json(folder.folder)
    assert saved["judged"] == {"adaptation": judged} and saved["runs"] == folder.review["runs"]  # the rest kept
    assert judged["against"] == "baseline" and judged["run"] == str(run)
    assert judged["againstRun"] == folder.review["runs"]["baseline"]["run"]
    assert judged["threshold"] == 3.0 and judged["fittedOn"] == ["example7"] and judged["outcome"] == "dropped"
    assert judged["cases"] == {
        "alpha": {"home": "example7", "group": "day", "share": 0.0, "floor": 0.0, "excess": 0.0, "visible": False,
                  "marks": [], "seedNoise": [], "pick": None, "incomplete": False},
        "alpha-night": {"home": "example7", "group": "night", "share": 1.0, "floor": 0.0, "excess": 1.0,
                        "visible": True, "marks": [], "seedNoise": [], "pick": None, "incomplete": False},
        "beta": {"home": "bedroom", "group": "day", "share": 0.0, "floor": 0.0, "excess": 0.0, "visible": False,
                 "marks": ["tm5:beta"], "seedNoise": [], "pick": None, "incomplete": False}}
    assert judged["homes"] == {
        "example7": {"marks": [], "incomplete": False,
                     "groups": {"day": {"visible": False, "pick": None}, "night": {"visible": True, "pick": None}}},
        "bedroom": {"marks": ["tm5:beta"], "incomplete": False, "groups": {"day": {"visible": False, "pick": None}}}}


def test_BL_135_a_mark_that_flips_on_the_seed_run_is_no_defect(tmp_path):
    """R11: the seed run is the baseline rendered again with another seed: a mark that flips there flips by chance."""
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True)}
    base = {**marks_all(cases), **marks_all(cases, "tm6"), **marks_all(cases, "cw1")}  # all pass in the baseline
    folder = Folder(tmp_path, cases, base)
    folder.add_run("seed", list(cases), {**base, "tm5:alpha": False, "noise:alpha": False})  # chance flips on alpha
    ledger = [fitted_record("tone.adaptation", "adaptation", ["example7"])]
    pack = ["alpha"]

    # alpha fails tm5 and a noise mark in the family's run as it did in the seed run: chance; beta fails tm5: a defect
    folder.add_run("adaptation", list(cases), {**base, "tm5:alpha": False, "noise:alpha": False, "tm5:beta": False,
                                               "noise:beta": False})
    judged = folder.judge(ledger, pack)["adaptation"]

    alpha, beta = judged["cases"]["alpha"], judged["cases"]["beta"]
    assert alpha["marks"] == [] and sorted(alpha["seedNoise"]) == ["noise:alpha", "tm5:alpha"]
    assert sorted(beta["marks"]) == ["noise:beta", "tm5:beta"] and beta["seedNoise"] == []  # the seed run passed them: defects
    assert judged["homes"]["example7"]["marks"] == []
    assert judged["outcome"] == "dropped"  # only bedroom shows a defect: with the chance flips counted it was kept

    # a mark that fails in the family's run but passed in the seed run is a defect all the same
    folder.add_run("adaptation", list(cases), {**base, "tm5:alpha": False, "cw1:alpha": False, "tm5:beta": False})
    judged = folder.judge(ledger, pack)["adaptation"]
    assert judged["cases"]["alpha"]["marks"] == ["cw1:alpha"] and judged["cases"]["alpha"]["seedNoise"] == ["tm5:alpha"]
    assert judged["outcome"] == "kept"


def test_BL_135_a_seed_flip_of_one_case_is_not_noise_for_another(tmp_path):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    folder.add_run("seed", list(cases), {"tm5:alpha": False, "tm5:beta": True})
    folder.add_run("adaptation", list(cases), {"tm5:alpha": True, "tm5:beta": False})
    judged = folder.judge([fitted_record("tone.adaptation", "adaptation", ["example7"])], ["alpha"])["adaptation"]
    assert judged["cases"]["beta"]["marks"] == ["tm5:beta"] and judged["cases"]["alpha"]["seedNoise"] == []


def test_BL_135_without_the_seed_run_every_family_is_incomplete(tmp_path):
    cases = {"alpha": ("example7", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    folder.add_run("adaptation", list(cases), marks_all(cases))
    ledger = [fitted_record("tone.adaptation", "adaptation", None),
              fitted_record("render.radianceClampNight", "night-clamp", None, "night")]

    del folder.review["runs"]["seed"]
    folder.save()
    judged = folder.judge(ledger, ["alpha"])
    assert {name: entry["outcome"] for name, entry in judged.items()} == {"adaptation": "incomplete",
                                                                          "night-clamp": "incomplete"}
    assert all("seed run missing" in entry["reason"] for entry in judged.values())  # the one run that was made too

    folder.review["runs"]["seed"] = {"run": None, "status": "incomplete", "failedCases": ["alpha"], "override": {},
                                     "cases": ["alpha"]}  # a seed run cut short
    folder.save()
    judged = folder.judge(ledger, ["alpha"])
    assert all(entry["outcome"] == "incomplete" and "seed run missing" in entry["reason"] for entry in judged.values())
    assert read_review_json(folder.folder)["judged"]["adaptation"]["outcome"] == "incomplete"

    folder.add_run("seed", list(cases), marks_all(cases))  # rendered again: the families are judged
    assert folder.judge(ledger[:1], ["alpha"])["adaptation"]["outcome"] == "dropped"


def test_BL_135_the_interaction_run_is_judged_with_the_seed_noise_too(tmp_path):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    folder.add_run("seed", list(cases), {"tm5:alpha": False, "tm5:beta": True})
    folder.add_run("cap-only", list(cases), marks_all(cases))
    folder.add_run("interaction", list(cases), {})
    (folder.folder / "runs" / "interaction.summary.json").unlink()
    ledger = [dict(fitted_record("tone.adaptation", "adaptation", ["example7"]), verdict="dropped")]

    def runner(argv):
        return 1, json.dumps(checks_of({"tm5:alpha": False, "tm5:beta": False}))

    entry = folder.judge(ledger, ["alpha"], runner, baseline="cap-only")["interaction"]
    assert entry["cases"]["alpha"]["marks"] == [] and entry["cases"]["alpha"]["seedNoise"] == ["tm5:alpha"]
    assert entry["cases"]["beta"]["marks"] == ["tm5:beta"]
    del folder.review["runs"]["seed"]
    folder.save()
    assert folder.judge(ledger, ["alpha"], runner, baseline="cap-only")["interaction"]["outcome"] == "incomplete"


def test_BL_135_judge_uses_the_threshold_of_review_json_and_the_picks(tmp_path):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True), "beta-view2": ("bedroom", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    folder.add_run("adaptation", list(cases), marks_all(cases), differs=("beta", "beta-view2"))
    ledger = [fitted_record("tone.adaptation", "adaptation", ["example7"])]
    pack = ["alpha"]

    assert folder.judge(ledger, pack)["adaptation"]["outcome"] == "needs-picks"  # beta differs everywhere

    folder.save(threshold=50.0)  # the ΔE00 between the two greys is about 34
    judged = folder.judge(ledger, pack)["adaptation"]
    assert judged["threshold"] == 50.0 and judged["cases"]["beta"]["share"] == 0.0
    assert judged["outcome"] == "dropped"

    folder.save(threshold=3.0, picks={"adaptation": {"beta": "today"}})  # the pick of a case counts for its group
    judged = folder.judge(ledger, pack)["adaptation"]
    assert judged["cases"]["beta"]["pick"] == "today" and judged["cases"]["beta-view2"]["pick"] == "today"
    assert judged["homes"]["bedroom"]["groups"] == {"day": {"visible": True, "pick": "today"}}
    assert judged["outcome"] == "dropped"  # one defect home (bedroom) only

    folder.save(picks={"adaptation": {"beta": "sometimes"}})
    with pytest.raises(ReviewError, match="beta.*sometimes"):
        folder.judge(ledger, pack)


def test_BL_135_picks_inside_one_group_must_agree(tmp_path):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True), "beta-view2": ("bedroom", True),
             "beta-night": ("bedroom", False)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    folder.add_run("adaptation", list(cases), marks_all(cases), differs=("beta", "beta-view2", "beta-night"))
    ledger = [fitted_record("tone.adaptation", "adaptation", ["example7"])]
    folder.save(picks={"adaptation": {"beta": "today", "beta-view2": "same"}})
    with pytest.raises(ReviewError, match=r"bedroom.*day.*beta: today.*beta-view2: same"):
        folder.judge(ledger, ["alpha"])
    assert "judged" not in read_review_json(folder.folder)  # nothing was written

    folder.save(picks={"adaptation": {"beta": "same", "beta-view2": "same", "beta-night": "today"}})
    judged = folder.judge(ledger, ["alpha"])["adaptation"]  # agreeing picks, and another group's, are fine
    assert judged["homes"]["bedroom"]["groups"] == {"day": {"visible": True, "pick": "same"},
                                                    "night": {"visible": True, "pick": "today"}}


def test_BL_135_judge_resummarises_a_summary_made_against_another_baseline(tmp_path):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    folder.add_run("adaptation", list(cases), marks_all(cases))
    summary_path = folder.folder / "runs" / "adaptation.summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["summaryPrevious"] = "/an/older/baseline"  # the baseline was rendered again since
    summary["checks"]["tm5:beta"]["pass"] = True
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    ledger = [fitted_record("tone.adaptation", "adaptation", ["example7"])]
    calls = []

    def runner(argv):
        calls.append(argv)
        return 1, json.dumps(checks_of({**marks_all(cases), "tm5:beta": False}))

    judged = folder.judge(ledger, ["alpha"], runner)["adaptation"]

    base_run = folder.review["runs"]["baseline"]["run"]
    assert calls == [["--summary", folder.review["runs"]["adaptation"]["run"], "--previous", base_run]]
    assert json.loads(summary_path.read_text(encoding="utf-8"))["summaryPrevious"] == base_run
    assert judged["homes"]["bedroom"]["marks"] == ["tm5:beta"]  # judged on the new summary, not the stale one
    assert folder.judge(ledger, ["alpha"])["adaptation"] == judged  # current now: nothing to run again


def test_BL_135_judge_resummarises_a_summary_of_an_older_run_of_the_family(tmp_path):
    cases = {"alpha": ("example7", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    folder.add_run("adaptation", list(cases), marks_all(cases))
    path = folder.folder / "runs" / "adaptation.summary.json"
    held = json.loads(path.read_text(encoding="utf-8"))
    held["summaryRun"] = "/the/run/before/it/was/rendered/again"  # an incomplete or lost run was rendered again since
    path.write_text(json.dumps(held), encoding="utf-8")
    calls = []

    def runner(argv):
        calls.append(argv)
        return 0, json.dumps(checks_of(marks_all(cases)))

    folder.judge([fitted_record("tone.adaptation", "adaptation", None)], ["alpha"], runner)
    assert calls == [["--summary", folder.review["runs"]["adaptation"]["run"], "--previous",
                      folder.review["runs"]["baseline"]["run"]]]


def test_BL_135_judge_an_old_summary_without_its_previous_is_made_again(tmp_path):
    cases = {"alpha": ("example7", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    folder.add_run("adaptation", list(cases), marks_all(cases))
    path = folder.folder / "runs" / "baseline.summary.json"
    old = json.loads(path.read_text(encoding="utf-8"))
    del old["summaryPrevious"]  # a summary of Task 7's time: it does not say what it was made against
    path.write_text(json.dumps(old), encoding="utf-8")
    calls = []

    def runner(argv):
        calls.append(argv)
        return 0, json.dumps(checks_of(marks_all(cases)))

    folder.judge([fitted_record("tone.adaptation", "adaptation", None)], ["alpha"], runner)
    assert calls == [["--summary", folder.review["runs"]["baseline"]["run"]]]  # the baseline has no --previous


def test_BL_135_judge_an_incomplete_family_run_is_incomplete_not_dropped(tmp_path):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    folder.add_run("adaptation", ["alpha", "beta"], {}, complete=False)
    (folder.folder / "runs" / "adaptation.summary.json").unlink()  # an incomplete run is never summarised
    ledger = [fitted_record("tone.adaptation", "adaptation", None), fitted_record("render.radianceClampNight",
                                                                                     "night-clamp", None, "night")]
    judged = folder.judge(ledger, ["alpha"])
    assert judged["adaptation"]["outcome"] == "incomplete" and "alpha" in judged["adaptation"]["reason"]
    assert judged["night-clamp"]["outcome"] == "incomplete" and "not run" in judged["night-clamp"]["reason"]

    folder.review["runs"]["adaptation"]["status"] = "complete"  # the run is whole, but one image is gone
    folder.add_run("adaptation", ["alpha", "beta"], marks_all(cases))
    (Path(folder.review["runs"]["adaptation"]["run"]) / "beta" / "gpu" / "final.png").unlink()
    judged = folder.judge(ledger[:1], ["alpha"])["adaptation"]
    assert judged["homes"]["bedroom"]["incomplete"] is True and judged["outcome"] == "incomplete"
    assert judged["cases"]["beta"]["share"] is None and judged["cases"]["beta"]["incomplete"] is True


def test_BL_135_judge_refuses_an_incomplete_baseline_and_an_unknown_home(tmp_path):
    cases = {"alpha": ("example7", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    ledger = [fitted_record("tone.adaptation", "adaptation", None)]
    folder.review["runs"]["baseline"]["status"] = "incomplete"
    folder.save()
    with pytest.raises(ReviewError, match="baseline.*not complete"):
        folder.judge(ledger, ["alpha"])

    folder.review["runs"]["baseline"]["status"] = "complete"
    folder.save()
    info = folder.folder / "packages" / "alpha" / "case.json"
    info.write_text(json.dumps({"id": "alpha", "homeSha256": "d" * 64}), encoding="utf-8")
    with pytest.raises(ReviewError, match="alpha.*golden/scenes.json"):
        folder.judge(ledger, ["alpha"])


def test_BL_135_judge_needs_every_pack_case_to_know_the_packs_homes(tmp_path):
    cases = {"alpha": ("example7", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    folder.add_run("adaptation", list(cases), marks_all(cases))
    ledger = [fitted_record("tone.adaptation", "adaptation", None)]
    with pytest.raises(ReviewError, match="modern-flat.*pack"):
        folder.judge(ledger, ["alpha", "modern-flat"])  # a pack case that init never copied


def test_BL_135_judge_an_interaction_run_against_cap_only(tmp_path):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True), "gamma": ("modern-flat", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    folder.add_run("cap-only", list(cases), marks_all(cases))
    interaction = folder.add_run("interaction", list(cases), {}, differs=("beta",), previous="baseline")
    (folder.folder / "runs" / "interaction.summary.json").unlink()  # the run's own summary is of the baseline
    ledger = [dict(fitted_record("tone.adaptation", "adaptation", ["example7"]), verdict="dropped"),
              dict(fitted_record("render.radianceClampNight", "night-clamp", ["modern-flat"], "night"), verdict="kept")]
    calls = []

    def runner(argv):
        calls.append(argv)
        return 1, json.dumps(checks_of({**marks_all(cases), "tm5:beta": False, "noise:alpha": False}))

    judged = folder.judge(ledger, ["alpha", "gamma"], runner, baseline="cap-only")

    cap_run = folder.review["runs"]["cap-only"]["run"]
    assert calls == [["--summary", str(interaction), "--previous", cap_run]]  # comparative marks against cap-only
    assert (folder.folder / "runs" / "interaction.vs-cap-only.summary.json").is_file()
    entry = judged["interaction"]
    assert list(judged) == ["interaction"] and entry["against"] == "cap-only" and entry["againstRun"] == cap_run
    assert entry["fittedOn"] == ["example7"]  # the dropped setting's, not the kept one's
    assert sorted(entry["homes"]["bedroom"]["marks"]) == ["tm5:beta"]
    assert entry["homes"]["example7"]["marks"] == ["noise:alpha"]
    assert entry["cases"]["beta"]["share"] == 1.0 and entry["outcome"] == "kept"  # two homes, one unfitted: a defect
    assert read_review_json(folder.folder)["judged"]["interaction"] == entry


def test_BL_135_cap_onlys_own_noise_mark_does_not_excuse_the_interaction_run(tmp_path):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    # the cap-only summary was made --previous the baseline: its noise:alpha is cap-only against the baseline, and fails
    folder.add_run("cap-only", list(cases), {**marks_all(cases), "noise:alpha": False})
    folder.add_run("interaction", list(cases), {})
    (folder.folder / "runs" / "interaction.summary.json").unlink()
    ledger = [dict(fitted_record("tone.adaptation", "adaptation", ["example7"]), verdict="dropped")]

    def runner(argv):  # the interaction run against cap-only: its noise:alpha fails too, and beta's tm5
        return 1, json.dumps(checks_of({**marks_all(cases), "noise:alpha": False, "tm5:beta": False}))

    entry = folder.judge(ledger, ["alpha"], runner, baseline="cap-only")["interaction"]
    assert entry["cases"]["alpha"]["marks"] == ["noise:alpha"]  # two different comparisons: not masked
    assert entry["outcome"] == "kept"  # example7 and bedroom (not fitted on) both show a defect


def test_BL_135_judge_an_interaction_run_needs_a_dropped_setting(tmp_path):
    folder = Folder(tmp_path, {"alpha": ("example7", True)}, {})
    folder.add_run("cap-only", ["alpha"], {})
    folder.add_run("interaction", ["alpha"], {})
    with pytest.raises(ReviewError, match="no dropped"):
        folder.judge([fitted_record("tone.adaptation", "adaptation", None)], ["alpha"], baseline="cap-only")


def test_BL_135_judge_on_the_command_line(tmp_path, monkeypatch, capsys):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True)}
    folder = Folder(tmp_path, cases, marks_all(cases))
    folder.add_run("adaptation", list(cases), {**marks_all(cases), "tm5:alpha": False, "tm5:beta": False})
    ledger_path = tmp_path / "ledger.json"
    settings_ledger.save(ledger_path, [fitted_record("tone.adaptation", "adaptation", ["example7"])],
                         description="toy")
    monkeypatch.setattr(settings_review, "LEDGER", ledger_path)
    monkeypatch.setattr(settings_review, "home_shas", lambda repo=None: HOMES)
    monkeypatch.setattr(settings_review, "pack_cases", lambda: ["alpha"])

    assert settings_review.main(["judge", "--folder", str(folder.folder)]) == 0
    assert json.loads(capsys.readouterr().out) == {"adaptation": "kept"}


# ---- pairs and answers: the blind today-or-default pairs (Task 9) ----

PAIRS_CASES = {"alpha": ("example7", True), "beta": ("bedroom", True), "gamma": ("factory-house", True),
               "delta": ("modern-flat", True), "epsilon": ("alps-hotel", True)}
FAMILIES = [fitted_record("tone.adaptation", "adaptation", ["example7"]),
            fitted_record("tone.skyBounceMoveMax", "sky-bounce", ["example7"], "day")]


def shaded(folder, run, case, rows):
    """Case `case` of run `run` as its render: the top `rows` of its 12 rows light, the rest grey (share rows / 12)."""
    png = Path(folder.review["runs"][run]["run"]) / case / "gpu" / "final.png"
    image = Image.new("RGB", (16, 12), GREY)
    image.paste(LIGHT, (0, 0, 16, rows))
    image.save(png)


def pairs_folder(tmp_path, cases=None, rows=None, marks=None, ledger=FAMILIES, pack=("alpha",)):
    """A judged review folder: `rows[family][case]` rows of the family's render differ from the baseline's; `marks`
    are the family's mark flips (none: every mark passes)."""
    cases = cases or PAIRS_CASES
    folder = Folder(tmp_path, cases, marks_all(cases))
    for family, shown in (rows or {}).items():
        folder.add_run(family, list(cases), (marks or {}).get(family, marks_all(cases)))
        for case, count in shown.items():
            shaded(folder, family, case, count)
    judged = folder.judge(ledger, list(pack))
    return folder, judged


def read_bank(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_BL_135_pairs_order_and_max(tmp_path):
    folder, judged = pairs_folder(tmp_path, rows={
        "adaptation": {"alpha": 12, "beta": 12, "gamma": 6, "delta": 1},  # alpha is fitted on: never asked
        "sky-bounce": {"beta": 3}})
    assert judged["adaptation"]["outcome"] == "needs-picks" and judged["sky-bounce"]["outcome"] == "needs-picks"

    made = settings_review.pairs(folder.folder)

    assert made["round"] == 1 and made["folder"] == str(folder.folder / "pairs-1")
    assert [(entry["family"], entry["case"]) for entry in made["pairs"]] == [
        ("adaptation", "beta"), ("adaptation", "gamma"), ("sky-bounce", "beta"), ("adaptation", "delta")]
    assert [entry["share"] for entry in made["pairs"]] == pytest.approx([1.0, 0.5, 0.25, 1 / 12])  # biggest first
    assert made["notAsked"] == 0
    bank = read_bank(folder.folder / "pairs-1" / "bank.json")
    assert bank["mode"] == "settings" and bank["run"] == "pairs-1"
    assert [picture["questions"][0]["id"] for picture in bank["pictures"]] == [
        "adaptation--beta", "adaptation--gamma", "sky-bounce--beta", "adaptation--delta"]
    first = bank["pictures"][0]
    assert first["title"] == "Two versions of one room" and first["case"] == "adaptation--beta"
    assert first["questions"] == [{"id": "adaptation--beta", "kind": "pair", "against": "default",
                                   "text": "Which picture looks more like a real room?",
                                   "boxes": [{"label": "A", "box": [0, 0, 16, 12], "subject": "frame"}]}]
    eye_questions.validate_settings_bank(bank)
    # today's render and the default's, copied
    today = Path(folder.review["runs"]["baseline"]["run"]) / "beta" / "gpu" / "final.png"
    default = Path(folder.review["runs"]["adaptation"]["run"]) / "beta" / "gpu" / "final.png"
    base = folder.folder / "pairs-1" / "adaptation--beta"
    assert (base / "gpu" / "final.png").read_bytes() == today.read_bytes()
    assert (base / "default" / "final.png").read_bytes() == default.read_bytes()
    assert not (folder.folder / "pairs-1" / "adaptation--alpha").exists()

    limited = settings_review.pairs(folder.folder, limit=2)  # a round of at most 2: the biggest two
    assert limited["round"] == 2 and [(e["family"], e["case"]) for e in limited["pairs"]] == [
        ("adaptation", "beta"), ("adaptation", "gamma")]
    assert limited["notAsked"] == 2
    assert sorted(path.name for path in (folder.folder / "pairs-2").iterdir() if path.is_dir()) == [
        "adaptation--beta", "adaptation--gamma"]
    with pytest.raises(ReviewError, match="pairs-1 already"):
        settings_review.pairs(folder.folder, round_n=1)
    assert settings_review.pairs(folder.folder, round_n=7)["round"] == 7


def test_BL_135_second_view_adds_no_pair(tmp_path, monkeypatch):
    """A home's second view is in its group already: the pair comes from the view with the larger share, and its pick
    decides both."""
    cases = {"alpha": ("example7", True), "bedroom": ("bedroom", True), "bedroom-view2": ("bedroom", True),
             "bedroom-night": ("bedroom", False)}
    folder, judged = pairs_folder(tmp_path, cases, {"adaptation": {"alpha": 12, "bedroom": 4, "bedroom-view2": 9,
                                                                    "bedroom-night": 2}}, ledger=FAMILIES[:1])
    made = page_of(monkeypatch, folder)
    # one pair for the bedroom's day group (the second view: the larger share) and one for its night group
    assert [(e["case"], e["group"]) for e in made["pairs"]] == [("bedroom-view2", "day"), ("bedroom-night", "night")]
    assert not (folder.folder / "pairs-1" / "adaptation--bedroom").exists()

    answered = answer_file(folder.folder, 1, {"adaptation--bedroom-view2": "today", "adaptation--bedroom-night": "same"})
    result = settings_review.answers(folder.folder, 1, answered, never, FAMILIES[:1], HOMES, ["alpha"])
    adaptation = result["judged"]["adaptation"]
    assert adaptation["cases"]["bedroom"]["pick"] == "today" and adaptation["cases"]["bedroom-view2"]["pick"] == "today"
    assert adaptation["cases"]["bedroom-night"]["pick"] == "same"
    assert read_review_json(folder.folder)["picks"] == {"adaptation": {"bedroom-view2": "today",
                                                                       "bedroom-night": "same"}}
    assert adaptation["outcome"] == "dropped"  # one defect home (the bedroom's pick) is not enough
    assert settings_review.pairs(folder.folder)["pairs"] == []  # both groups are picked: nothing left to ask


# ---- the noise floor: visible means above a case's repeat noise (R17, Task 11 fix) ----

FLOOR_FAMILIES = [fitted_record("tone.adaptation", "fam-a", ["example7"]),
                  fitted_record("tone.skyBounceMoveMax", "fam-b", ["example7"]),
                  fitted_record("render.radianceClampNight", "fam-c", ["example7"]),
                  fitted_record("sky.textureGain", "fam-d", ["example7"])]


def floor_folder(tmp_path, rows, cases=None, held=None, seed_rows=None, extra_rows=None):
    """A review folder with a baseline, a seed run, a run per family of `rows` (`rows[family][case]` rows of the 12 differ
    from the baseline's) and an extra run per `extra_rows`; a run holds the cases of `held[run]` (default: every case).
    Nothing is judged yet."""
    cases = cases or PAIRS_CASES
    folder = Folder(tmp_path, cases, marks_all(cases))
    for run, shown in {**rows, **(extra_rows or {})}.items():
        folder.add_run(run, list((held or {}).get(run, cases)), marks_all(cases))
        for case, count in shown.items():
            shaded(folder, run, case, count)
    for case, count in (seed_rows or {}).items():
        shaded(folder, "seed", case, count)
    return folder


def test_BL_135_noise_floor_is_the_median_over_family_runs_without_baseline_seed_and_extras(tmp_path):
    folder = floor_folder(tmp_path, {"fam-a": {"beta": 3}, "fam-b": {"beta": 6}, "fam-c": {"beta": 9}},
                          seed_rows={"beta": 12}, extra_rows={"my-extra": {"beta": 12}, "cap-only": {"beta": 12}})

    judged = folder.judge(FLOOR_FAMILIES[:3], ["alpha"])

    block = read_review_json(folder.folder)["noiseFloor"]
    assert block["threshold"] == 3.0
    assert block["runs"] == ["fam-a", "fam-b", "fam-c"]  # no baseline, no seed, no extra, in the review's order
    assert block["cases"]["beta"] == pytest.approx(0.5)  # the median of 0.25, 0.5, 0.75 (the extras would make it 0.75)
    assert {case: floor for case, floor in block["cases"].items() if case != "beta"} == {
        "alpha": 0.0, "gamma": 0.0, "delta": 0.0, "epsilon": 0.0}
    assert block["seedShares"] == {"alpha": 0.0, "beta": 1.0, "gamma": 0.0, "delta": 0.0, "epsilon": 0.0}
    beta = {family: judged[family]["cases"]["beta"] for family in ("fam-a", "fam-b", "fam-c")}
    assert [found["floor"] for found in beta.values()] == pytest.approx([0.5, 0.5, 0.5])
    assert [found["share"] for found in beta.values()] == pytest.approx([0.25, 0.5, 0.75])
    assert [found["excess"] for found in beta.values()] == pytest.approx([-0.25, 0.0, 0.25])
    assert [found["visible"] for found in beta.values()] == [False, False, True]
    assert judged["fam-c"]["cases"]["alpha"]["floor"] == 0.0 and judged["fam-c"]["cases"]["alpha"]["excess"] == 0.0


def test_BL_135_a_case_held_by_fewer_than_three_family_runs_has_floor_zero(tmp_path):
    rows = {"fam-a": {"alpha": 6, "beta": 6}, "fam-b": {"alpha": 6, "beta": 6}, "fam-c": {"alpha": 6}}
    folder = floor_folder(tmp_path / "three", rows, held={"fam-c": ["alpha"]})  # beta is in two runs, alpha in three

    judged = folder.judge(FLOOR_FAMILIES[:3], ["alpha"])

    block = read_review_json(folder.folder)["noiseFloor"]
    assert block["cases"]["alpha"] == pytest.approx(0.5) and block["cases"]["beta"] == 0.0
    beta = judged["fam-a"]["cases"]["beta"]
    assert beta["floor"] == 0.0 and beta["excess"] == pytest.approx(0.5) and beta["visible"] is True
    assert judged["fam-a"]["cases"]["alpha"]["visible"] is False  # alpha's 0.5 is its floor

    two = floor_folder(tmp_path / "two", {"fam-a": {"alpha": 6, "beta": 6}, "fam-b": {"alpha": 6, "beta": 6}})
    judged = two.judge(FLOOR_FAMILIES[:2], ["alpha"])
    assert set(read_review_json(two.folder)["noiseFloor"]["cases"].values()) == {0.0}  # two runs: no floor anywhere
    assert judged["fam-a"]["cases"]["alpha"]["visible"] is True


def test_BL_135_a_case_at_its_floor_in_every_family_is_neither_visible_nor_paired(tmp_path):
    rows = {family: {"beta": 6} for family in ("fam-a", "fam-b", "fam-c", "fam-d")}  # 0.5 of beta differs every time
    folder = floor_folder(tmp_path, rows)

    judged = folder.judge(FLOOR_FAMILIES, ["alpha"])

    for family in ("fam-a", "fam-b", "fam-c", "fam-d"):
        beta = judged[family]["cases"]["beta"]
        assert beta["share"] == pytest.approx(0.5) and beta["floor"] == pytest.approx(0.5)
        assert beta["excess"] == pytest.approx(0.0) and beta["visible"] is False
        assert judged[family]["homes"]["bedroom"]["groups"]["day"]["visible"] is False
        assert judged[family]["outcome"] == "dropped"  # the old rule: visible, an unfitted home, and so `needs-picks`
    made = settings_review.pairs(folder.folder)
    assert made["round"] is None and made["pairs"] == [] and not (folder.folder / "pairs-1").exists()


def test_BL_135_a_family_above_a_cases_floor_is_visible_and_paired(tmp_path):
    rows = {"fam-a": {"beta": 6}, "fam-b": {"beta": 6}, "fam-c": {"beta": 6}, "fam-d": {"beta": 8}}  # fam-d: one row more
    folder = floor_folder(tmp_path, rows)

    judged = folder.judge(FLOOR_FAMILIES, ["alpha"])

    assert [judged[family]["outcome"] for family in ("fam-a", "fam-b", "fam-c", "fam-d")] == [
        "dropped", "dropped", "dropped", "needs-picks"]
    beta = judged["fam-d"]["cases"]["beta"]  # the median of 0.5, 0.5, 0.5 and 0.667 is 0.5
    assert beta["floor"] == pytest.approx(0.5) and beta["share"] == pytest.approx(8 / 12)
    assert beta["excess"] == pytest.approx(8 / 12 - 0.5) and beta["visible"] is True
    made = settings_review.pairs(folder.folder)
    assert [(entry["family"], entry["case"]) for entry in made["pairs"]] == [("fam-d", "beta")]
    assert made["pairs"][0]["share"] == pytest.approx(8 / 12) and made["pairs"][0]["excess"] == pytest.approx(1 / 6)


def test_BL_135_pair_requests_asks_a_floor_plus_two_per_cent_and_not_a_floor_plus_half_a_per_cent():
    def case(share, floor):
        return {"home": "bedroom", "group": "day", "share": share, "floor": floor, "excess": share - floor,
                "visible": share - floor >= settings_review.VISIBLE_SHARE, "marks": [], "seedNoise": [], "pick": None,
                "incomplete": False}

    def entry(outcome, cases):
        homes = {"bedroom": {"marks": [], "incomplete": False,
                             "groups": {"day": {"visible": any(c["visible"] for c in cases.values()), "pick": None}}}}
        return {"against": "baseline", "againstRun": "/base", "run": "/run", "fittedOn": ["example7"],
                "outcome": outcome, "cases": cases, "homes": homes}

    asked, not_paired = settings_review.pair_requests(
        {"fam": entry("needs-picks", {"beta": case(0.55, 0.53)}), "other": entry("needs-picks", {"beta": case(0.54, 0.535)})})
    assert [(e["family"], e["case"]) for e in asked] == [("fam", "beta")] and not_paired == []
    assert asked[0]["share"] == 0.55 and asked[0]["excess"] == pytest.approx(0.02)
    # a conflicting home whose case is above the floor by less than VISIBLE_SHARE is no question
    asked, not_paired = settings_review.pair_requests({"fam": dict(
        entry("conflict", {"beta": case(0.54, 0.535)}),
        homes={"bedroom": {"marks": ["tm5:beta"], "incomplete": False, "groups": {"day": {"visible": False, "pick": None}}}})})
    assert asked == [] and not_paired == [{"family": "fam", "home": "bedroom", "reason": "not visible"}]


def test_BL_135_pairs_are_ordered_by_excess_and_the_case_of_a_group_is_the_largest_excess(tmp_path):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True), "beta-view2": ("bedroom", True),
             "gamma": ("factory-house", True)}
    everyone = list(cases)
    held = {"fam-a": ["alpha", "beta"], "fam-b": ["alpha", "beta"], "fam-c": ["alpha", "beta"], "fam-d": everyone}
    rows = {"fam-a": {"beta": 11}, "fam-b": {"beta": 11}, "fam-c": {"beta": 11},  # beta's floor is 11/12
            "fam-d": {"beta": 12, "beta-view2": 9, "gamma": 6}}  # beta-view2 and gamma are held by fam-d alone: no floor
    folder = floor_folder(tmp_path, rows, cases, held)

    judged = folder.judge(FLOOR_FAMILIES, ["alpha"])

    assert judged["fam-d"]["cases"]["beta"]["share"] == pytest.approx(1.0)  # the largest share of the bedroom ...
    assert judged["fam-d"]["cases"]["beta"]["excess"] == pytest.approx(1 / 12)
    assert judged["fam-d"]["cases"]["beta-view2"]["excess"] == pytest.approx(0.75)  # ... and its largest excess
    made = settings_review.pairs(folder.folder)
    # the bedroom's pair is its second view (excess 0.75 against beta's 1/12, though beta's share is the larger)
    assert [(e["family"], e["case"]) for e in made["pairs"]] == [("fam-d", "beta-view2"), ("fam-d", "gamma")]
    assert [e["excess"] for e in made["pairs"]] == pytest.approx([0.75, 0.5])
    assert [e["share"] for e in made["pairs"]] == pytest.approx([0.75, 0.5])


def test_BL_135_pairs_go_by_excess_not_by_share(tmp_path):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True), "gamma": ("factory-house", True)}
    held = {family: ["alpha", "beta"] for family in ("fam-a", "fam-b", "fam-c")}
    rows = {"fam-a": {"beta": 6}, "fam-b": {"beta": 6}, "fam-c": {"beta": 6},  # beta's floor is 0.5
            "fam-d": {"beta": 12, "gamma": 9}}  # beta: share 1.0, excess 0.5; gamma: share 0.75, no floor, excess 0.75
    folder = floor_folder(tmp_path, rows, cases, held)
    folder.judge(FLOOR_FAMILIES, ["alpha"])

    made = settings_review.pairs(folder.folder)

    assert [(e["case"], round(e["share"], 2), round(e["excess"], 2)) for e in made["pairs"]] == [
        ("gamma", 0.75, 0.75), ("beta", 1.0, 0.5)]  # the biggest share comes second


def test_BL_135_the_stored_noise_floor_is_reused_until_the_runs_or_the_threshold_change(tmp_path, monkeypatch):
    rows = {family: {"beta": 6} for family in ("fam-a", "fam-b", "fam-c")}
    folder = floor_folder(tmp_path, rows)
    counted = []
    real = settings_review.delta_e.visible_share

    def counting(png_a, png_b, threshold=3.0):
        counted.append((png_a, threshold))
        return real(png_a, png_b, threshold)

    monkeypatch.setattr(settings_review.delta_e, "visible_share", counting)
    cases = len(PAIRS_CASES)

    folder.judge(FLOOR_FAMILIES[:3], ["alpha"])
    assert len(counted) == cases * 4  # three family runs and the seed run, each case's share once (judged ones reused)
    assert len({png for png, _ in counted}) == len(counted)

    review = read_review_json(folder.folder)
    review["noiseFloor"]["cases"]["beta"] = 0.25  # a stored block that no render would give
    settings_review.write_json(folder.folder / "review.json", review)
    counted.clear()
    judged = folder.judge(FLOOR_FAMILIES[:3], ["alpha"])
    assert judged["fam-a"]["cases"]["beta"]["floor"] == 0.25  # the same threshold and runs: the block is reused
    assert len(counted) == cases * 3  # only the judged shares: no floor, no seed share

    folder.save(noiseFloor=read_review_json(folder.folder)["noiseFloor"])  # Folder.save writes its own dict: keep the block
    folder.add_run("fam-d", list(PAIRS_CASES), marks_all(PAIRS_CASES))  # one more family run: the list changes
    shaded(folder, "fam-d", "beta", 6)
    counted.clear()
    judged = folder.judge(FLOOR_FAMILIES, ["alpha"])
    block = read_review_json(folder.folder)["noiseFloor"]
    assert block["runs"] == ["fam-a", "fam-b", "fam-c", "fam-d"] and block["cases"]["beta"] == pytest.approx(0.5)
    assert judged["fam-a"]["cases"]["beta"]["floor"] == pytest.approx(0.5)

    review = read_review_json(folder.folder)
    review["noiseFloor"]["cases"]["beta"] = 0.25
    review["threshold"] = 50.0  # another threshold: the stored shares are of another ΔE
    settings_review.write_json(folder.folder / "review.json", review)
    judged = folder.judge(FLOOR_FAMILIES, ["alpha"])
    assert read_review_json(folder.folder)["noiseFloor"]["threshold"] == 50.0
    assert judged["fam-a"]["cases"]["beta"]["floor"] == 0.0  # the greys differ by about 34: none above 50


def test_BL_135_an_incomplete_family_run_is_no_run_of_the_floor(tmp_path):
    rows = {"fam-a": {"beta": 6}, "fam-b": {"beta": 6}, "fam-c": {"beta": 6}}
    folder = floor_folder(tmp_path, rows)
    folder.review["runs"]["fam-c"]["status"] = "incomplete"
    folder.save()

    folder.judge(FLOOR_FAMILIES[:3], ["alpha"])

    block = read_review_json(folder.folder)["noiseFloor"]
    assert block["runs"] == ["fam-a", "fam-b"] and set(block["cases"].values()) == {0.0}  # two runs: no floor


def test_BL_135_the_interaction_run_is_judged_above_the_same_floors(tmp_path):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True)}
    folder = floor_folder(tmp_path, {family: {"beta": 6} for family in ("fam-a", "fam-b", "fam-c")}, cases,
                          extra_rows={"cap-only": {}, "interaction": {"beta": 6}})  # beta: 0.5 against cap-only
    ledger = [dict(FLOOR_FAMILIES[0], verdict="dropped"), *FLOOR_FAMILIES[1:3]]

    def runner(argv):
        return 0, json.dumps(checks_of(marks_all(cases)))

    entry = folder.judge(ledger, ["alpha"], runner, baseline="cap-only")["interaction"]

    block = read_review_json(folder.folder)["noiseFloor"]
    assert block["runs"] == ["fam-a", "fam-b", "fam-c"] and block["cases"]["beta"] == pytest.approx(0.5)  # vs `baseline`
    beta = entry["cases"]["beta"]
    assert beta["share"] == pytest.approx(0.5) and beta["floor"] == pytest.approx(0.5)  # the share is against cap-only
    assert beta["excess"] == pytest.approx(0.0) and beta["visible"] is False


def test_BL_135_a_run_rendered_again_makes_the_stored_floors_stale(tmp_path):
    rows = {family: {"beta": 6} for family in ("fam-a", "fam-b", "fam-c")}
    folder = floor_folder(tmp_path, rows)
    folder.judge(FLOOR_FAMILIES[:3], ["alpha"])
    stored = read_review_json(folder.folder)["noiseFloor"]
    runs = folder.review["runs"]
    assert stored["folders"] == {name: runs[name]["run"] for name in ("baseline", "seed", "fam-a", "fam-b", "fam-c")}

    legacy = {key: value for key, value in stored.items() if key != "folders"}  # a block made before `folders`
    legacy["cases"] = {**stored["cases"], "beta": 0.25}
    folder.save(noiseFloor=legacy)
    judged = folder.judge(FLOOR_FAMILIES[:3], ["alpha"])
    assert judged["fam-a"]["cases"]["beta"]["floor"] == pytest.approx(0.5)  # made again, once
    assert read_review_json(folder.folder)["noiseFloor"]["folders"] == stored["folders"]

    stored["cases"]["beta"] = 0.25  # a block that no render would give, with the folders of now
    folder.save(noiseFloor=stored)
    assert folder.judge(FLOOR_FAMILIES[:3], ["alpha"])["fam-a"]["cases"]["beta"]["floor"] == 0.25  # reused

    again = folder.add_run("fam-a", list(PAIRS_CASES), marks_all(PAIRS_CASES))  # rendered again: a new folder
    shaded(folder, "fam-a", "beta", 6)
    assert str(again) != stored["folders"]["fam-a"]
    judged = folder.judge(FLOOR_FAMILIES[:3], ["alpha"])
    assert judged["fam-a"]["cases"]["beta"]["floor"] == pytest.approx(0.5)  # the same run names, but made again
    assert read_review_json(folder.folder)["noiseFloor"]["folders"]["fam-a"] == str(again)


def test_BL_135_a_baseline_rendered_again_makes_the_stored_floors_stale(tmp_path):
    rows = {family: {"beta": 6} for family in ("fam-a", "fam-b", "fam-c")}
    folder = floor_folder(tmp_path, rows)
    folder.judge(FLOOR_FAMILIES[:3], ["alpha"])
    stored = read_review_json(folder.folder)["noiseFloor"]
    stored["cases"]["beta"] = 0.25
    folder.save(noiseFloor=stored)

    again = folder.add_run("baseline", list(PAIRS_CASES), marks_all(PAIRS_CASES), previous=None)  # only its folder changes

    def runner(argv):  # the summaries of the runs made against the old baseline are made again
        return 0, json.dumps(checks_of(marks_all(PAIRS_CASES)))

    judged = folder.judge(FLOOR_FAMILIES[:3], ["alpha"], runner)
    block = read_review_json(folder.folder)["noiseFloor"]
    assert block["runs"] == stored["runs"] and block["folders"]["baseline"] == str(again)
    assert judged["fam-a"]["cases"]["beta"]["floor"] == pytest.approx(0.5) and block["cases"]["beta"] == pytest.approx(0.5)


def test_BL_135_judge_calls_a_case_visible_at_floor_plus_two_per_cent_and_not_at_half_a_per_cent(tmp_path, monkeypatch):
    cases = {"alpha": ("example7", True), "beta": ("bedroom", True), "gamma": ("factory-house", True)}
    folder = floor_folder(tmp_path, {family: {} for family in ("fam-a", "fam-b", "fam-c", "fam-d")}, cases)
    scripted = {("fam-a", "beta"): 0.5, ("fam-b", "beta"): 0.5, ("fam-c", "beta"): 0.5, ("fam-d", "beta"): 0.52,
                ("fam-a", "gamma"): 0.3, ("fam-b", "gamma"): 0.3, ("fam-c", "gamma"): 0.3, ("fam-d", "gamma"): 0.305}
    monkeypatch.setattr(settings_review.Shares, "of", lambda self, name, against, case: scripted.get((name, case), 0.0))

    judged = folder.judge(FLOOR_FAMILIES, ["alpha"])

    beta, gamma = judged["fam-d"]["cases"]["beta"], judged["fam-d"]["cases"]["gamma"]
    assert beta["floor"] == pytest.approx(0.5) and beta["excess"] == pytest.approx(0.02) and beta["visible"] is True
    assert gamma["floor"] == pytest.approx(0.3) and gamma["excess"] == pytest.approx(0.005) and gamma["visible"] is False
    assert judged["fam-d"]["outcome"] == "needs-picks"  # the bedroom's, not the factory house's
    assert judged["fam-d"]["homes"]["factory-house"]["groups"]["day"]["visible"] is False


def test_BL_135_pairs_of_a_review_judged_before_the_noise_floor_say_to_judge_again(tmp_path):
    folder = floor_folder(tmp_path, {"fam-a": {"beta": 6}})
    judged = folder.judge(FLOOR_FAMILIES[:1], ["alpha"])
    assert judged["fam-a"]["outcome"] == "needs-picks"
    review = read_review_json(folder.folder)
    for found in review["judged"]["fam-a"]["cases"].values():  # the judged block as judge made it before R17
        del found["floor"], found["excess"]
    settings_review.write_json(folder.folder / "review.json", review)

    with pytest.raises(ReviewError, match="fam-a.*`excess`.*run `settings_review.py judge` again"):
        settings_review.pairs(folder.folder)
    with pytest.raises(ReviewError, match="judge"):
        settings_review.pair_requests(review["judged"])
    assert not (folder.folder / "pairs-1").exists()
    review["judged"]["fam-a"]["outcome"] = "dropped"  # a family that asks nothing is not read
    assert settings_review.pair_requests(review["judged"]) == ([], [])


def never(argv):
    raise AssertionError(f"compare.py was called: {argv}")


def answer_file(folder, round_n, choices, run=None):
    """The answers file the page downloads, written as the page does: its ids are the page's opaque ones, found through
    the key; `choices` is {bank question id: "today" | "default" | "same" | "cant-see" | "not-sure"} (today and default
    are named by the side the key says)."""
    key = json.loads((folder / f"pairs-{round_n}" / "look" / "verdicts-key.json").read_text(encoding="utf-8"))
    by_question = {entry["question"]: (page_id, entry["gpu"]) for page_id, entry in key.items()}
    answers = {}
    for question, wanted in choices.items():
        page_id, gpu = by_question[question]
        choice = {"today": gpu, "default": "right" if gpu == "left" else "left"}.get(wanted, wanted)
        answers[page_id] = {"choice": choice, "words": "", "at": "2026-12-06T10:00:00.000Z"}
    path = folder / f"answers-{run or f'pairs-{round_n}'}.json"
    path.write_text(json.dumps({"run": run or f"pairs-{round_n}", "build": "b", "answers": answers}), encoding="utf-8")
    return path


def page_of(monkeypatch, folder, **kwargs):
    """`pairs` then the page, as the command line does it (the page's Windows path stands in for wslpath)."""
    monkeypatch.setattr(compare, "windows_path", lambda path: "C:\\Sunroom\\" + path.name)
    made = settings_review.pairs(folder.folder, **kwargs)
    bank = folder.folder / f"pairs-{made['round']}" / "bank.json"
    assert verdict_page.main([str(bank.parent), "--bank", str(bank)]) == 0
    return made


def test_BL_135_answers_map_sides_to_today_default_same(tmp_path, monkeypatch, capsys):
    folder, judged = pairs_folder(tmp_path, rows={
        "adaptation": {"beta": 12, "gamma": 10, "delta": 8, "epsilon": 6}, "sky-bounce": {"beta": 4}})
    page_of(monkeypatch, folder)
    capsys.readouterr()
    choices = {"adaptation--beta": "today", "adaptation--gamma": "default", "adaptation--delta": "same",
               "adaptation--epsilon": "cant-see", "sky-bounce--beta": "not-sure"}
    answered = answer_file(folder.folder, 1, choices)
    # a page id the key does not know is listed, never guessed at
    data = json.loads(answered.read_text(encoding="utf-8"))
    data["answers"]["feedfacecafe"] = {"choice": "left", "words": ""}
    answered.write_text(json.dumps(data), encoding="utf-8")

    result = settings_review.answers(folder.folder, 1, answered, never, FAMILIES, HOMES, ["alpha"])

    assert read_review_json(folder.folder)["picks"] == {
        "adaptation": {"beta": "today", "gamma": "default", "delta": "same", "epsilon": "none"},
        "sky-bounce": {"beta": "none"}}
    assert result["unknown"] == ["feedfacecafe"]
    assert result["picks"] == read_review_json(folder.folder)["picks"]
    assert {name: entry["outcome"] for name, entry in result["judged"].items()} == {
        "adaptation": "dropped", "sky-bounce": "dropped"}  # judged again with the picks: nothing is left to ask
    cases = read_review_json(folder.folder)["judged"]["adaptation"]["cases"]
    assert [cases[case]["pick"] for case in ("beta", "gamma", "delta", "epsilon")] == ["today", "default", "same", "none"]


def test_BL_135_a_pick_of_today_on_an_unfitted_home_counts_as_its_defect(tmp_path, monkeypatch):
    folder, _ = pairs_folder(tmp_path, rows={"adaptation": {"beta": 12, "gamma": 12}}, ledger=FAMILIES[:1],
                             marks={"adaptation": {**marks_all(PAIRS_CASES), "tm5:alpha": False}})
    assert read_review_json(folder.folder)["judged"]["adaptation"]["outcome"] == "needs-picks"  # example7's mark: 1 home
    page_of(monkeypatch, folder)
    answered = answer_file(folder.folder, 1, {"adaptation--beta": "today", "adaptation--gamma": "today"})
    result = settings_review.answers(folder.folder, 1, answered, never, FAMILIES[:1], HOMES, ["alpha"])
    assert result["judged"]["adaptation"]["outcome"] == "kept"  # three defect homes, two of them not fitted on


def test_BL_135_answers_refuse_another_round_a_bad_choice_and_a_missing_key(tmp_path, monkeypatch):
    folder, _ = pairs_folder(tmp_path, rows={"adaptation": {"beta": 12}}, ledger=FAMILIES[:1])
    page_of(monkeypatch, folder)
    wrong_run = answer_file(folder.folder, 1, {"adaptation--beta": "today"}, run="pairs-2")
    with pytest.raises(ReviewError, match="pairs-2.*pairs-1"):
        settings_review.answers(folder.folder, 1, wrong_run, never, FAMILIES[:1], HOMES, ["alpha"])
    odd = answer_file(folder.folder, 1, {"adaptation--beta": "maybe"})
    with pytest.raises(ReviewError, match="maybe"):
        settings_review.answers(folder.folder, 1, odd, never, FAMILIES[:1], HOMES, ["alpha"])
    assert "picks" not in read_review_json(folder.folder)  # nothing written
    good = answer_file(folder.folder, 1, {"adaptation--beta": "today"})
    (folder.folder / "pairs-1" / "look" / "verdicts-key.json").unlink()
    with pytest.raises(ReviewError, match="verdicts-key.json"):
        settings_review.answers(folder.folder, 1, good, never, FAMILIES[:1], HOMES, ["alpha"])
    with pytest.raises(ReviewError, match="answers"):
        settings_review.answers(folder.folder, 1, folder.folder / "nothing.json", never, FAMILIES[:1], HOMES, ["alpha"])


def test_BL_135_an_answer_replaces_an_older_pick_of_its_group(tmp_path, monkeypatch):
    cases = {"alpha": ("example7", True), "bedroom": ("bedroom", True), "bedroom-view2": ("bedroom", True)}
    folder, _ = pairs_folder(tmp_path, cases, {"adaptation": {"alpha": 12, "bedroom": 4, "bedroom-view2": 9}},
                             ledger=FAMILIES[:1])
    page_of(monkeypatch, folder)
    review = read_review_json(folder.folder)
    review["picks"] = {"adaptation": {"bedroom": "today"}, "sky-bounce": {"bedroom": "same"}}  # an old pick, by hand
    settings_review.write_json(folder.folder / "review.json", review)
    answered = answer_file(folder.folder, 1, {"adaptation--bedroom-view2": "default"})
    settings_review.answers(folder.folder, 1, answered, never, FAMILIES[:1], HOMES, ["alpha"])
    # the group's older pick gives way to the newer answer (the same group in another family is not touched)
    assert read_review_json(folder.folder)["picks"] == {"adaptation": {"bedroom-view2": "default"},
                                                         "sky-bounce": {"bedroom": "same"}}


def test_BL_135_pairs_for_a_conflict_ask_each_conflicting_home_once(tmp_path):
    cases = {"alpha": ("example7", True), "alpha-two": ("example7", True), "delta": ("modern-flat", True),
             "beta": ("bedroom", True)}
    ledger = [fitted_record("tone.adaptation", "adaptation", ["example7", "modern-flat"])]
    flips = {**marks_all(cases), "tm5:alpha": False, "tm5:delta": False}  # two fitted homes fail a mark: a conflict
    folder, judged = pairs_folder(tmp_path, cases, {"adaptation": {"alpha": 3, "alpha-two": 6, "delta": 9, "beta": 12}},
                                  marks={"adaptation": flips}, ledger=ledger, pack=["alpha", "delta"])
    assert judged["adaptation"]["outcome"] == "needs-picks"  # the bedroom's visible change comes first
    review = read_review_json(folder.folder)
    review["picks"] = {"adaptation": {"beta": "default"}}
    settings_review.write_json(folder.folder / "review.json", review)
    judged = folder.judge(ledger, ["alpha", "delta"])
    assert judged["adaptation"]["outcome"] == "conflict"

    made = settings_review.pairs(folder.folder)

    # the largest-share case of each conflicting home (alpha-two, not alpha); the bedroom has its pick and no mark
    assert [(e["family"], e["case"], e["kind"]) for e in made["pairs"]] == [
        ("adaptation", "delta", "conflict"), ("adaptation", "alpha-two", "conflict")]
    # a conflicting home whose group holds a pick is not asked again
    review["picks"]["adaptation"]["delta"] = "same"
    settings_review.write_json(folder.folder / "review.json", review)
    judged = folder.judge(ledger, ["alpha", "delta"])
    assert judged["adaptation"]["outcome"] == "conflict"
    assert [(e["case"]) for e in settings_review.pairs(folder.folder)["pairs"]] == ["alpha-two"]


def conflict_folder(tmp_path, rows):
    """A judged folder whose family is a conflict: example7 and modern-flat (both fitted on) fail a mark, and the
    bedroom (not fitted on) is picked already. `rows` are the family's differing rows per case."""
    cases = {"alpha": ("example7", True), "alpha-two": ("example7", True), "delta": ("modern-flat", True),
             "beta": ("bedroom", True)}
    ledger = [fitted_record("tone.adaptation", "adaptation", ["example7", "modern-flat"])]
    flips = {**marks_all(cases), "tm5:alpha": False, "tm5:delta": False}
    folder, _ = pairs_folder(tmp_path, cases, {"adaptation": rows}, marks={"adaptation": flips}, ledger=ledger,
                             pack=["alpha", "delta"])
    review = read_review_json(folder.folder)
    review["picks"] = {"adaptation": {"beta": "default"}}
    settings_review.write_json(folder.folder / "review.json", review)
    judged = folder.judge(ledger, ["alpha", "delta"])
    assert judged["adaptation"]["outcome"] == "conflict"
    return folder


def test_BL_135_conflict_below_visible_share_is_not_paired(tmp_path):
    """A conflicting home whose largest-share case differs by less than a visible share would show two near-identical
    pictures: it is not asked, and `pairs` says so (the conflict is then put to Suhayb as a plain question)."""
    folder = conflict_folder(tmp_path, {"alpha": 3, "alpha-two": 6, "beta": 12})  # modern-flat's delta is identical
    made = settings_review.pairs(folder.folder)
    assert [(e["family"], e["case"]) for e in made["pairs"]] == [("adaptation", "alpha-two")]
    assert made["notPaired"] == [{"family": "adaptation", "home": "modern-flat", "reason": "not visible"}]
    assert not (folder.folder / "pairs-1" / "adaptation--delta").exists()
    assert [picture["questions"][0]["id"] for picture in read_bank(folder.folder / "pairs-1" / "bank.json")["pictures"]] == [
        "adaptation--alpha-two"]

    # the bar is VISIBLE_SHARE itself: just under it is not paired, exactly at it is
    review = read_review_json(folder.folder)
    cases = review["judged"]["adaptation"]["cases"]
    cases["delta"].update(share=settings_review.VISIBLE_SHARE - 0.001, excess=settings_review.VISIBLE_SHARE - 0.001)
    settings_review.write_json(folder.folder / "review.json", review)
    assert [e["case"] for e in settings_review.pairs(folder.folder)["pairs"]] == ["alpha-two"]
    cases["delta"].update(share=settings_review.VISIBLE_SHARE, excess=settings_review.VISIBLE_SHARE)
    settings_review.write_json(folder.folder / "review.json", review)
    made = settings_review.pairs(folder.folder)
    assert [e["case"] for e in made["pairs"]] == ["alpha-two", "delta"] and made["notPaired"] == []

    # nothing visible anywhere: no round, and the unpaired homes are listed
    for case in ("alpha", "alpha-two", "delta"):
        cases[case].update(share=0.0, excess=0.0)
    settings_review.write_json(folder.folder / "review.json", review)
    made = settings_review.pairs(folder.folder)
    assert made["round"] is None and made["pairs"] == []
    assert sorted(entry["home"] for entry in made["notPaired"]) == ["example7", "modern-flat"]
    # a conflicting home whose group has a pick is neither asked nor listed: it was asked already
    review["picks"]["adaptation"]["delta"] = "same"
    settings_review.write_json(folder.folder / "review.json", review)
    folder.judge([fitted_record("tone.adaptation", "adaptation", ["example7", "modern-flat"])], ["alpha", "delta"])
    made = settings_review.pairs(folder.folder)  # judged again from the renders: delta's share is 0 and its group picked
    assert [e["case"] for e in made["pairs"]] == ["alpha-two"] and made["notPaired"] == []


def test_BL_135_a_failed_bank_or_copy_leaves_no_half_made_round(tmp_path, monkeypatch):
    folder, _ = pairs_folder(tmp_path, rows={"adaptation": {"beta": 12, "gamma": 6}}, ledger=FAMILIES[:1])
    monkeypatch.setattr(settings_review, "PAIRS_TEXT", "Is the white point right?")  # a bank that does not validate
    with pytest.raises(ReviewError, match="white point"):
        settings_review.pairs(folder.folder)
    assert not list(folder.folder.glob("pairs-*"))  # validated before any file was copied

    monkeypatch.undo()
    real, calls = shutil.copyfile, []

    def failing(source, target, **kwargs):
        calls.append(target)
        if len(calls) == 3:
            raise OSError("disk full")
        return real(source, target, **kwargs)

    monkeypatch.setattr(settings_review.shutil, "copyfile", failing)
    with pytest.raises(ReviewError, match="disk full"):
        settings_review.pairs(folder.folder)
    assert len(calls) == 3 and not list(folder.folder.glob("pairs-*"))  # the copies made were taken away again
    monkeypatch.undo()
    assert settings_review.pairs(folder.folder)["round"] == 1  # and the round number is free again


def test_BL_135_a_failed_page_build_removes_the_round(tmp_path, monkeypatch, capsys):
    folder, _ = pairs_folder(tmp_path, rows={"adaptation": {"beta": 12}}, ledger=FAMILIES[:1])
    monkeypatch.setattr(verdict_page, "main", lambda argv: 1)
    assert settings_review.main(["pairs", "--folder", str(folder.folder)]) == 1
    assert not list(folder.folder.glob("pairs-*")) and "page" in capsys.readouterr().err

    def crash(argv):
        raise RuntimeError("boom")

    monkeypatch.setattr(verdict_page, "main", crash)
    with pytest.raises(RuntimeError, match="boom"):
        settings_review.main(["pairs", "--folder", str(folder.folder)])
    assert not list(folder.folder.glob("pairs-*"))
    monkeypatch.undo()
    monkeypatch.setattr(compare, "windows_path", lambda path: "C:\\Sunroom\\" + path.name)
    assert settings_review.main(["pairs", "--folder", str(folder.folder)]) == 0  # the same round, built again
    assert (folder.folder / "pairs-1" / "look" / "verdicts.html").is_file()


def test_BL_135_pairs_need_a_judged_review_and_say_when_nothing_is_to_ask(tmp_path):
    folder = Folder(tmp_path, PAIRS_CASES, marks_all(PAIRS_CASES))
    with pytest.raises(ReviewError, match="judge"):
        settings_review.pairs(folder.folder)
    folder.add_run("adaptation", list(PAIRS_CASES), marks_all(PAIRS_CASES))  # nothing differs: nothing is visible
    folder.judge(FAMILIES[:1], ["alpha"])
    made = settings_review.pairs(folder.folder)
    assert made["round"] is None and made["pairs"] == [] and not (folder.folder / "pairs-1").exists()


def test_BL_135_only_needs_picks_and_conflicts_are_asked_and_a_case_without_a_share_is_skipped(tmp_path):
    folder, _ = pairs_folder(tmp_path, rows={"adaptation": {"beta": 12, "gamma": 6}}, ledger=FAMILIES[:1])
    review = read_review_json(folder.folder)
    for outcome in ("kept", "dropped", "incomplete"):  # a visible, unpicked case in a family that is not asking
        review["judged"]["adaptation"]["outcome"] = outcome
        settings_review.write_json(folder.folder / "review.json", review)
        assert settings_review.pairs(folder.folder)["pairs"] == [], outcome
    review["judged"]["adaptation"]["outcome"] = "needs-picks"
    review["judged"]["adaptation"]["cases"]["beta"]["share"] = None  # a render that could not be read: not asked
    settings_review.write_json(folder.folder / "review.json", review)
    assert [entry["case"] for entry in settings_review.pairs(folder.folder)["pairs"]] == ["gamma"]


def test_BL_135_pairs_on_the_command_line_builds_the_page(tmp_path, monkeypatch, capsys):
    folder, _ = pairs_folder(tmp_path, rows={"adaptation": {"beta": 12, "gamma": 6}}, ledger=FAMILIES[:1])
    monkeypatch.setattr(compare, "windows_path", lambda path: "C:\\Sunroom\\" + path.name)
    assert settings_review.main(["pairs", "--folder", str(folder.folder), "--max", "1"]) == 0
    seen = capsys.readouterr()
    assert json.loads(seen.out)["page"] == "C:\\Sunroom\\verdicts.html"
    assert "1 pair" in seen.err and "1 more" in seen.err
    page = folder.folder / "pairs-1" / "look" / "verdicts.html"
    assert page.is_file() and (folder.folder / "pairs-1" / "look" / "verdicts-key.json").is_file()
    assert "adaptation" not in page.read_text(encoding="utf-8")


def test_BL_135_answers_on_the_command_line(tmp_path, monkeypatch, capsys):
    folder, _ = pairs_folder(tmp_path, rows={"adaptation": {"beta": 12}}, ledger=FAMILIES[:1])
    ledger_path = tmp_path / "ledger.json"
    settings_ledger.save(ledger_path, FAMILIES[:1], description="toy")
    monkeypatch.setattr(settings_review, "LEDGER", ledger_path)
    monkeypatch.setattr(settings_review, "home_shas", lambda repo=None: HOMES)
    monkeypatch.setattr(settings_review, "pack_cases", lambda: ["alpha"])
    page_of(monkeypatch, folder)
    capsys.readouterr()
    answered = answer_file(folder.folder, 1, {"adaptation--beta": "same"})
    assert settings_review.main(["answers", "--folder", str(folder.folder), "--round", "1", str(answered)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["picks"] == {"adaptation": {"beta": "same"}} and printed["outcomes"] == {"adaptation": "dropped"}
    with pytest.raises(SystemExit, match="settings_review: .*pairs-1"):
        settings_review.main(["answers", "--folder", str(folder.folder), "--round", "2", str(answered)])


# ---- apply ----

APPLY_TUNABLES = {**TUNABLES, "materials": {"albedoCap": 1.0}, "lamps": {"glow": 1}}
TUNABLE_CAP = APPLY_TUNABLES["materials"]["albedoCap"]  # `apply` without --cap takes the tunables' own cap
CAP_RECORD = {"key": "materials.albedoCap", "where": "tunables", "side": "render", "group": 1, "value": 1.0,
              "default": None, "defaultSource": None, "source": "white paint, 0.8 to 0.9", "fittedOn": None,
              "test": "none", "verdict": None, "evidence": None}


def apply_setup(tmp_path, judged, decisions=None, ledger=None, tunables=None, **review_keys):
    """A review folder, a ledger file and a tunables file (a toy of each), as `apply` reads them."""
    folder = tmp_path / "settings-apply"
    folder.mkdir(parents=True)
    (folder / "review.json").write_text(json.dumps({"runs": {}, "judged": judged, "decisions": decisions or {},
                                                    **review_keys}), encoding="utf-8")
    ledger_path, tunables_path = tmp_path / "ledger.json", tmp_path / "tunables.json"
    settings_ledger.save(ledger_path, copy.deepcopy(ledger if ledger is not None else LEDGER + [CAP_RECORD]),
                         description="toy")
    tunables_path.write_text(json.dumps(tunables or APPLY_TUNABLES, indent=2) + "\n", encoding="utf-8")
    return folder, ledger_path, tunables_path


def outcome(name, what):
    return {"outcome": what, "run": f"/runs/20261207-{name}"}


def records_of(path):
    return {rec["key"]: rec for rec in settings_ledger.load(path)}


def test_BL_135_apply_writes_interaction_overrides(tmp_path):
    judged = {"adaptation": outcome("adaptation", "dropped"), "night-clamp": outcome("night-clamp", "kept"),
              "sky-bounce": outcome("sky-bounce", "conflict"), "sky-texture-gain": outcome("gain", "dropped"),
              "lamp-glow": outcome("lamp-glow", "dropped")}  # the last is no family of the review: it is ignored
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged, decisions={"sky-bounce": "drop"})

    result = settings_review.apply_verdicts(folder, ledger_path, tunables_path, package_dir=None)

    read = lambda name: json.loads((folder / "overrides" / name).read_text(encoding="utf-8"))  # noqa: E731
    assert read("cap-only.json") == {"materials.albedoCap": TUNABLE_CAP}
    assert read("interaction.json") == {  # every dropped default (the inert one at its own value) and the cap
        "tone.adaptation": 1, "tone.skyBounceMoveMax": 0, "tone.skyBounceDuvMax": 0.005, "sky.textureGain": 1,
        "materials.albedoCap": TUNABLE_CAP}
    ledger = records_of(ledger_path)
    assert {key: (ledger[key]["verdict"], ledger[key]["evidence"]) for key in (
        "tone.adaptation", "render.radianceClampNight", "tone.skyBounceMoveMax", "sky.textureGain")} == {
        "tone.adaptation": ("dropped", "compare\\20261207-adaptation"),  # the run folder under the compare folder,
        "render.radianceClampNight": ("kept", "compare\\20261207-night-clamp"),  # never the home's absolute path
        "tone.skyBounceMoveMax": ("dropped", "compare\\20261207-sky-bounce"),
        "sky.textureGain": ("dropped", "compare\\20261207-gain")}
    assert ledger["tone.adaptation"]["value"] == 0.816  # the values change only with --write-tunables
    assert json.loads(tunables_path.read_text(encoding="utf-8")) == APPLY_TUNABLES
    assert result["verdicts"] == {"adaptation": "dropped", "night-clamp": "kept", "sky-bounce": "dropped",
                                  "sky-texture-gain": "dropped"}
    assert result["cap"] == TUNABLE_CAP and read_review_json(folder)["albedoCap"] == TUNABLE_CAP
    # the keys that --tunables cannot apply in the interaction run (the package's own gain) are said
    assert any("sky.textureGain" in note and "package" in note for note in result["notes"])


def test_BL_135_apply_says_the_interaction_run_renders_the_reexported_packages(tmp_path):
    judged = {"adaptation": outcome("adaptation", "kept"), "roughness-floor": outcome("roughness-floor", "dropped")}
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged, ledger=[LEDGER[0], ROUGHNESS, CAP_RECORD])

    result = settings_review.apply_verdicts(folder, ledger_path, tunables_path, package_dir=None)

    assert json.loads((folder / "overrides" / "interaction.json").read_text(encoding="utf-8")) == \
        {"roughnessFloor": 0, "materials.albedoCap": TUNABLE_CAP}
    notes = [note for note in result["notes"] if "roughnessFloor" in note]
    assert len(notes) == 1 and "packages-roughness-floor/" in notes[0] and "interaction run renders" in notes[0]
    assert "cannot apply" not in notes[0]


def test_BL_135_apply_takes_the_cap_Suhayb_chose(tmp_path):
    judged = {"adaptation": outcome("adaptation", "dropped")}
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged, ledger=[LEDGER[0], CAP_RECORD])
    settings_review.apply_verdicts(folder, ledger_path, tunables_path, cap=0.8, package_dir=None)
    assert json.loads((folder / "overrides" / "cap-only.json").read_text(encoding="utf-8")) == \
        {"materials.albedoCap": 0.8}
    # the next call (--write-tunables) takes the cap of the first unless one is given again
    settings_review.apply_verdicts(folder, ledger_path, tunables_path, write_tunables=True, package_dir=None)
    assert json.loads(tunables_path.read_text(encoding="utf-8"))["materials"]["albedoCap"] == 0.8


def test_BL_135_apply_writes_the_evidence_relative_to_the_compare_folder(tmp_path):
    for n, (run, written) in enumerate((("/mnt/c/Users/someone/AppData/Local/Sunroom/compare/20261206-230038-settings-adaptation",
                          "compare\\20261206-230038-settings-adaptation"),
                         ("C:\\Users\\someone\\AppData\\Local\\Sunroom\\compare\\20261206-230038-settings-adaptation\\",
                          "compare\\20261206-230038-settings-adaptation"),
                         (None, None))):
        where = tmp_path / str(n)
        judged = {"adaptation": {"outcome": "kept", "run": run}}
        folder, ledger_path, tunables_path = apply_setup(where, judged, ledger=[LEDGER[0], CAP_RECORD])
        settings_review.apply_verdicts(folder, ledger_path, tunables_path, package_dir=None)
        assert records_of(ledger_path)["tone.adaptation"]["evidence"] == written
    # a run only review.json's "runs" holds (judged names none) is written the same way
    folder, ledger_path, tunables_path = apply_setup(tmp_path / "runs", {"adaptation": {"outcome": "kept"}},
                                                     ledger=[LEDGER[0], CAP_RECORD], runs={"adaptation": {
                                                         "run": "/mnt/c/x/compare/20261206-1-settings-adaptation"}})
    settings_review.apply_verdicts(folder, ledger_path, tunables_path, package_dir=None)
    assert records_of(ledger_path)["tone.adaptation"]["evidence"] == "compare\\20261206-1-settings-adaptation"


def test_BL_135_apply_without_a_cap_takes_the_tunables_cap(tmp_path):
    judged = {"adaptation": outcome("adaptation", "kept")}
    tunables = {**APPLY_TUNABLES, "materials": {"albedoCap": 0.9}}  # neither 1.0 nor the 0.85 the code once copied
    ledger = [LEDGER[0], dict(CAP_RECORD, value=0.9)]
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged, ledger=ledger, tunables=tunables)
    result = settings_review.apply_verdicts(folder, ledger_path, tunables_path, package_dir=None)
    assert result["cap"] == 0.9 and read_review_json(folder)["albedoCap"] == 0.9
    assert json.loads((folder / "overrides" / "cap-only.json").read_text(encoding="utf-8")) == \
        {"materials.albedoCap": 0.9}
    # a cap an earlier call recorded in review.json comes before the tunables', and --cap before both
    again = settings_review.apply_verdicts(folder, ledger_path, tunables_path, package_dir=None)
    assert again["cap"] == 0.9
    tunables_path.write_text(json.dumps({**APPLY_TUNABLES, "materials": {"albedoCap": 0.8}}), encoding="utf-8")
    assert settings_review.apply_verdicts(folder, ledger_path, tunables_path, package_dir=None)["cap"] == 0.9
    assert settings_review.apply_verdicts(folder, ledger_path, tunables_path, cap=0.7, package_dir=None)["cap"] == 0.7
    assert not hasattr(settings_review, "ALBEDO_CAP")  # the number lives in config/tunables.json only


def test_BL_135_apply_refuses_while_a_family_is_undecided(tmp_path):
    judged = {"adaptation": outcome("adaptation", "dropped"), "night-clamp": outcome("night-clamp", "conflict"),
              "sky-bounce": outcome("sky-bounce", "needs-picks"), "sky-texture-gain": outcome("gain", "incomplete")}
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged)  # no decision for the conflict
    before = ledger_path.read_text(encoding="utf-8")
    with pytest.raises(ReviewError) as error:
        settings_review.apply_verdicts(folder, ledger_path, tunables_path, package_dir=None)
    for text in ("night-clamp: conflict", "sky-bounce: needs-picks", "sky-texture-gain: incomplete"):
        assert text in str(error.value)
    assert ledger_path.read_text(encoding="utf-8") == before and not (folder / "overrides").exists()  # nothing written

    del judged["night-clamp"]
    judged["night-clamp"] = outcome("night-clamp", "dropped")
    (folder / "review.json").write_text(json.dumps({"runs": {}, "judged": judged, "decisions": {"sky-bounce": "maybe"}}),
                                        encoding="utf-8")
    with pytest.raises(ReviewError, match="sky-bounce.*maybe|needs-picks"):
        settings_review.apply_verdicts(folder, ledger_path, tunables_path, package_dir=None)


def test_BL_135_a_decision_only_settles_a_conflict(tmp_path):
    judged = {"adaptation": outcome("adaptation", "dropped"), "night-clamp": outcome("night-clamp", "conflict"),
              "sky-bounce": outcome("sky-bounce", "kept"), "sky-texture-gain": outcome("gain", "kept")}
    folder, ledger_path, tunables_path = apply_setup(
        tmp_path, judged, decisions={"night-clamp": "keep", "adaptation": "keep", "sky-bounce": "drop"})
    result = settings_review.apply_verdicts(folder, ledger_path, tunables_path, package_dir=None)
    assert result["verdicts"] == {"adaptation": "dropped", "night-clamp": "kept", "sky-bounce": "kept",
                                  "sky-texture-gain": "kept"}  # the rule decides but a conflict


def test_BL_135_AC_11_4_kept_feature_never_dropped(tmp_path):
    """AC-11-4: a lamp that is on glows; the feature stays whatever a run or a decision says (spec §3)."""
    glow = next(rec for rec in LEDGER if rec["key"] == "lamps.glow")
    inconsistent = dict(glow, test="off-run")  # a kept-feature record that is also named for an off-run
    ledger = [rec for rec in LEDGER if rec["key"] != "lamps.glow"] + [inconsistent, CAP_RECORD]
    judged = {"adaptation": outcome("adaptation", "dropped"), "night-clamp": outcome("night-clamp", "kept"),
              "sky-bounce": outcome("sky-bounce", "kept"), "sky-texture-gain": outcome("gain", "kept"),
              "lamp-glow": outcome("lamp-glow", "dropped")}
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged, decisions={"lamp-glow": "drop"}, ledger=ledger)

    result = settings_review.apply_verdicts(folder, ledger_path, tunables_path, write_tunables=True, package_dir=None)

    kept = records_of(ledger_path)["lamps.glow"]
    assert kept["verdict"] == "kept-feature" and kept["value"] == 1 and kept["evidence"] is None
    assert json.loads(tunables_path.read_text(encoding="utf-8"))["lamps"] == {"glow": 1}
    assert "lamps.glow" not in json.loads((folder / "overrides" / "interaction.json").read_text(encoding="utf-8"))
    assert "lamp-glow" not in result["verdicts"]


def test_BL_135_apply_writes_the_checked_files_before_the_overrides(tmp_path, monkeypatch):
    judged = {"adaptation": outcome("adaptation", "dropped"), "night-clamp": outcome("night-clamp", "kept"),
              "sky-bounce": outcome("sky-bounce", "kept"), "sky-texture-gain": outcome("gain", "kept")}
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged)

    def cut(path, data):
        raise OSError("disk full")

    monkeypatch.setattr(settings_review, "write_json", cut)  # the overrides and review.json cannot be written
    with pytest.raises(OSError):
        settings_review.apply_verdicts(folder, ledger_path, tunables_path, write_tunables=True, package_dir=None)
    assert json.loads(tunables_path.read_text(encoding="utf-8"))["tone"]["adaptation"] == 1  # the pair was written
    assert records_of(ledger_path)["tone.adaptation"]["verdict"] == "dropped"
    assert records_of(ledger_path)["tone.adaptation"]["value"] == 1
    assert not (folder / "overrides").exists() and "albedoCap" not in read_review_json(folder)


def test_BL_135_apply_write_tunables_sets_the_dropped_defaults(tmp_path):
    judged = {"adaptation": outcome("adaptation", "dropped"), "night-clamp": outcome("night-clamp", "kept"),
              "sky-bounce": outcome("sky-bounce", "dropped"), "sky-texture-gain": outcome("gain", "kept")}
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged)
    result = settings_review.apply_verdicts(folder, ledger_path, tunables_path, write_tunables=True, package_dir=None)

    tunables = json.loads(tunables_path.read_text(encoding="utf-8"))
    assert tunables["tone"] == {"adaptation": 1, "skyBounceMoveMax": 0, "skyBounceDuvMax": 0.005}
    assert tunables["render"] == TUNABLES["render"] and tunables["sky"] == TUNABLES["sky"]  # kept: as they were
    assert tunables["materials"] == {"albedoCap": TUNABLE_CAP}
    ledger = records_of(ledger_path)
    assert (ledger["tone.adaptation"]["value"], ledger["tone.skyBounceMoveMax"]["value"],
            ledger["materials.albedoCap"]["value"], ledger["sky.textureGain"]["value"]) == (1, 0, TUNABLE_CAP, 24281)
    assert result["wroteTunables"] is True and result["notes"] == []  # nothing export-side was dropped


def test_BL_135_apply_write_tunables_names_a_dropped_export_side_setting(tmp_path):
    judged = {"adaptation": outcome("adaptation", "kept"), "night-clamp": outcome("night-clamp", "kept"),
              "sky-bounce": outcome("sky-bounce", "kept"), "sky-texture-gain": outcome("gain", "dropped")}
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged)
    result = settings_review.apply_verdicts(folder, ledger_path, tunables_path, write_tunables=True, package_dir=None)
    assert any("sky.textureGain" in note and "plugin" in note for note in result["notes"])  # packed into the plugin


def test_BL_135_apply_write_tunables_needs_the_cap_in_both_files(tmp_path):
    judged = {"adaptation": outcome("adaptation", "dropped")}
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged, ledger=[LEDGER[0]])  # no cap record
    with pytest.raises(ReviewError, match="materials.albedoCap.*ledger"):
        settings_review.apply_verdicts(folder, ledger_path, tunables_path, write_tunables=True, package_dir=None)
    tunables = {k: v for k, v in APPLY_TUNABLES.items() if k != "materials"}
    folder, ledger_path, tunables_path = apply_setup(tmp_path / "again", judged, ledger=[LEDGER[0], CAP_RECORD],
                                                     tunables=tunables)
    with pytest.raises(ReviewError, match="materials.albedoCap"):
        settings_review.apply_verdicts(folder, ledger_path, tunables_path, package_dir=None)  # an override key it lacks


def test_BL_135_patching_a_leaf_keeps_the_files_own_formatting():
    text = settings_review.TUNABLES.read_text(encoding="utf-8")
    old = json.loads(text)
    leaves = {"render.radianceClampNight": 1600, "sky.textureGain": 1, "tone.adaptation": 1, "roughnessFloor": 0.05}
    assert (old["render"]["radianceClampNight"], old["sky"]["textureGain"], old["tone"]["adaptation"],
            old["roughnessFloor"]) != tuple(leaves.values())  # each patch moves a line, whichever review the file is at
    patched = settings_review.patch_json_leaves(text, leaves)
    new = json.loads(patched)
    assert (new["render"]["radianceClampNight"], new["sky"]["textureGain"], new["tone"]["adaptation"],
            new["roughnessFloor"]) == tuple(leaves.values())
    new["render"]["radianceClampNight"], new["sky"]["textureGain"] = old["render"]["radianceClampNight"], \
        old["sky"]["textureGain"]
    new["tone"]["adaptation"], new["roughnessFloor"] = old["tone"]["adaptation"], old["roughnessFloor"]
    assert new == old  # nothing else moved
    changed = [(a, b) for a, b in zip(text.splitlines(), patched.splitlines()) if a != b]
    assert len(changed) == 4 and len(text.splitlines()) == len(patched.splitlines())  # four lines, none re-wrapped
    assert '"ceilingLight": {"radius_m": 0.20, "belowCeiling_m": 0.25},' in patched  # 0.20 is not 0.2
    with pytest.raises(ReviewError, match="lamps.nothing"):
        settings_review.patch_json_leaves(text, {"lamps.nothing": 1})
    with pytest.raises(ReviewError, match="presets"):  # a branch is no leaf
        settings_review.patch_json_leaves(text, {"presets": 1})


def test_BL_135_patching_leaves_in_a_small_text():
    text = '{\n  "a": {"b": 1, "c": [1, {"d": 2}], "e": "x,}"},\n  "f": 2.50\n}\n'
    patched = settings_review.patch_json_leaves(text, {"a.b": 10, "f": 3, "a.e": "y"})
    assert patched == '{\n  "a": {"b": 10, "c": [1, {"d": 2}], "e": "y"},\n  "f": 3\n}\n'


def test_BL_135_the_ledger_is_saved_in_its_own_format():
    path = settings_review.LEDGER
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert settings_ledger.dumps(doc["description"], doc["records"]) == path.read_text(encoding="utf-8")


def test_BL_135_apply_write_tunables_keeps_the_real_ledger_valid(tmp_path):
    """The brief's own check: after --write-tunables the ledger and the tunables still pass `settings_ledger.problems`."""
    ledger_doc = json.loads(settings_review.LEDGER.read_text(encoding="utf-8"))
    ledger = ledger_doc["records"]
    if not any(rec["key"] == "materials.albedoCap" for rec in ledger):  # Task 10 adds it; the copies need it now
        ledger.append(dict(CAP_RECORD))
    text = settings_review.TUNABLES.read_text(encoding="utf-8")
    if "albedoCap" not in text:
        text = text.replace('"specularDivisor": 2.0}', '"specularDivisor": 2.0, "albedoCap": 1.0}')
    families = settings_review.reviewable_families(ledger)
    names = list(families)
    judged = {name: outcome(name, "dropped" if i % 2 == 0 else "kept") for i, name in enumerate(names)}
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged, ledger=ledger)
    tunables_path.write_text(text, encoding="utf-8")
    real_cap = settings_ledger.load_json(tunables_path)["materials"]["albedoCap"]  # the default cap is the file's own
    homes, complete = settings_ledger.known_homes(settings_ledger.REPO)

    def problems():
        return settings_ledger.problems(settings_ledger.load(ledger_path), settings_ledger.load_json(tunables_path),
                                        settings_ledger.PACKAGE, homes=homes, homes_complete=complete)

    assert problems() == []
    settings_review.apply_verdicts(folder, ledger_path, tunables_path, write_tunables=True)
    assert problems() == []
    dropped = [rec for name in names[::2] for rec in families[name]]
    tunables = settings_ledger.load_json(tunables_path)
    now = records_of(ledger_path)
    for rec in dropped:
        assert now[rec["key"]]["verdict"] == "dropped" and now[rec["key"]]["value"] == rec["default"]
    assert tunables["materials"]["albedoCap"] == real_cap and now["materials.albedoCap"]["value"] == real_cap
    assert '"ceilingLight": {"radius_m": 0.20, "belowCeiling_m": 0.25},' in tunables_path.read_text(encoding="utf-8")


def test_BL_135_apply_checks_the_dropped_values_only_once_it_writes_them(tmp_path):
    """Without --write-tunables a dropped verdict stands over the value as it was (the next call writes it); the check
    that a dropped record holds its default (settings_ledger) applies to the written pair."""
    night_factor = record("sky.textureNightFactor", 0.0001, 0.0001, "sky-texture-gain", side="export")
    ledger = LEDGER + [CAP_RECORD, ROUGHNESS, night_factor]
    tunables = {**APPLY_TUNABLES}
    judged = {name: outcome(name, "kept") for name in
              ("night-clamp", "sky-bounce", "sky-texture-gain", "roughness-floor")}
    judged["adaptation"] = outcome("adaptation", "dropped")
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged, ledger=ledger, tunables=tunables)
    package = tmp_path / "sunroom_render"
    package.mkdir()

    settings_review.apply_verdicts(folder, ledger_path, tunables_path, package_dir=package)
    now = records_of(ledger_path)
    assert now["tone.adaptation"]["verdict"] == "dropped" and now["tone.adaptation"]["value"] == 0.816
    assert settings_ledger.problems(settings_ledger.load(ledger_path), settings_ledger.load_json(tunables_path),
                                    package) == ["tone.adaptation: dropped, so its value must be its default 1, "
                                                 "not 0.816"]  # the build's own check says so until it is written
    settings_review.apply_verdicts(folder, ledger_path, tunables_path, write_tunables=True, package_dir=package)
    assert settings_ledger.problems(settings_ledger.load(ledger_path), settings_ledger.load_json(tunables_path),
                                    package) == []


def test_BL_135_apply_never_writes_a_ledger_that_fails_the_check(tmp_path):
    ledger = [dict(rec) for rec in LEDGER + [CAP_RECORD]]
    ledger[0]["source"] = ""  # a record without its source: the build's check fails
    judged = {"adaptation": outcome("adaptation", "dropped"), "night-clamp": outcome("night-clamp", "kept"),
              "sky-bounce": outcome("sky-bounce", "kept"), "sky-texture-gain": outcome("gain", "kept")}
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged, ledger=ledger)
    before = (ledger_path.read_text(encoding="utf-8"), tunables_path.read_text(encoding="utf-8"))
    with pytest.raises(ReviewError, match="tone.adaptation: no `source`"):
        settings_review.apply_verdicts(folder, ledger_path, tunables_path, write_tunables=True,
                                       package_dir=settings_ledger.PACKAGE)
    assert (ledger_path.read_text(encoding="utf-8"), tunables_path.read_text(encoding="utf-8")) == before


def test_BL_135_apply_on_the_command_line(tmp_path, monkeypatch, capsys):
    judged = {"adaptation": outcome("adaptation", "dropped"), "night-clamp": outcome("night-clamp", "kept"),
              "sky-bounce": outcome("sky-bounce", "kept"), "sky-texture-gain": outcome("gain", "kept")}
    folder, ledger_path, tunables_path = apply_setup(tmp_path, judged)
    monkeypatch.setattr(settings_review, "LEDGER", ledger_path)
    monkeypatch.setattr(settings_review, "TUNABLES", tunables_path)
    monkeypatch.setattr(settings_review, "CHECKED_PACKAGE", None)  # the toy ledger is not the renderer's
    assert settings_review.main(["apply", "--folder", str(folder), "--cap", "0.9"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["verdicts"]["adaptation"] == "dropped" and printed["cap"] == 0.9
    assert records_of(ledger_path)["tone.adaptation"]["verdict"] == "dropped"
