# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/vram_spike.py (P3-3 Task 1, AC-09-2, BL-024): the memory model's fit, pure (no LuxCore, no GPU). The fit
recovers the figures a synthetic grid was made from, its reserve makes every prediction cover its measurement, and the
stop criterion names each job the model under-predicts or over-predicts by more than max(512 MB, 10 % of its need)."""
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import vram_spike  # noqa: E402

MIB = 1 << 20
SIZES = ((1024, 768), (2048, 1536), (4096, 3072), (5120, 3840))
TRIANGLES = (0, 400_000, 1_800_000, 3_600_000)  # the fixture room to a large home, as LuxCore counts them


def synthetic_grid(base=900, film=None, per_triangle=180, noise_mb=0, seed=1):
    """Rows as `vram_spike measure` writes them, each measured as the model says plus a noise in [-noise_mb, noise_mb]:
    every set of `film` (bytes per pixel; "plain" in every row) on every size and triangle count, `base` MiB, and
    `per_triangle` bytes."""
    film = {"plain": 60, "denoise": 12, "glass": 4} if film is None else film
    extras = [name for name in film if name != "plain"]
    rng = np.random.default_rng(seed)
    rows = []
    combos = [("plain",)] + [("plain", name) for name in extras] + [("plain", *extras)]
    for (width, height), triangles, outputs in itertools.product(SIZES, TRIANGLES, combos):
        pixels = width * height
        need = base + sum(film[name] for name in outputs) * pixels / MIB + per_triangle * triangles / MIB
        rows.append({"job": f"t{triangles}/{'+'.join(outputs)}/{width}x{height}/auto", "package": f"t{triangles}",
                     "outputs": list(outputs), "width": width, "height": height, "triangles": triangles,
                     "tasks": "auto", "textureBytes": 0,
                     "measuredMB": need + (rng.uniform(-noise_mb, noise_mb) if noise_mb else 0.0)})
    return rows


def test_fit_recovers_known_figures():
    grid = synthetic_grid(base=900, film={"plain": 60, "denoise": 12, "glass": 4}, per_triangle=180, noise_mb=0)
    fit = vram_spike.fit(grid, total_mb=8192)
    assert fit["baseMB"] == pytest.approx(900, abs=1)
    assert fit["filmBytesPerPixel"]["plain"] == pytest.approx(60, rel=0.01)
    assert fit["bytesPerTriangle"] == pytest.approx(180, rel=0.01)


def test_the_reserve_makes_every_prediction_cover_its_measurement():
    fit = vram_spike.fit(synthetic_grid(noise_mb=150), total_mb=8192)
    assert all(row["predictedMB"] >= row["measuredMB"] for row in fit["rows"])
    assert fit["reserveMB"] % 64 == 0


def test_the_stop_criterion_names_each_miss():
    rows = [{"job": "a", "predictedMB": 1000, "measuredMB": 1100},    # under
            {"job": "b", "predictedMB": 9000, "measuredMB": 6000},    # over by more than max(512, 10 %)
            {"job": "c", "predictedMB": 1400, "measuredMB": 1000}]    # over by 400: within 512
    assert [m["job"] for m in vram_spike.misses(rows)] == ["a", "b"]


def test_without_double_rows_the_reserve_share_is_0():
    """Ruling of 24 Dec 2026: the share covers a card with twice the reference's tasks, measured only by `double` rows."""
    assert vram_spike.fit(synthetic_grid(), total_mb=8192)["reserveShare"] == 0


def test_double_rows_give_the_reserve_share_their_extra_base():
    """`reserveShare` = (base at `double` - base at `auto`) / the GPU's total MiB, rounded up to 0.01: 300 MiB of 8192 is
    0.0366, so 0.04; the double rows are then covered by the share, with no reserveMB of their own."""
    auto = synthetic_grid()
    double = [dict(row, job=row["job"].replace("/auto", "/double"), tasks="double", measuredMB=row["measuredMB"] + 300)
              for row in auto]
    fit = vram_spike.fit(auto + double, total_mb=8192)
    assert fit["reserveShare"] == pytest.approx(0.04)
    assert fit["reserveMB"] == 0
    assert all(row["predictedMB"] >= row["measuredMB"] for row in fit["rows"])


def test_texture_bytes_per_mode_come_from_the_logged_buffer():
    """D2: a package whose textures are all of one mode gives that mode's bytes per texel, LuxCore's logged ImageMaps
    buffer over the texels; the model's texture bytes are each row's texels by mode times them."""
    rows = [{"textureTexels": {"RGB": 4 * 4096 ** 2}, "textureBytesLogged": 3 * 4 * 4096 ** 2},
            {"textureTexels": {"L": 4 * 4096 ** 2}, "textureBytesLogged": 4 * 4096 ** 2},
            {"textureTexels": {"RGB": 10, "L": 10}, "textureBytesLogged": 40}]  # two modes: not a D2 point
    table = vram_spike.bytes_per_texel(rows)
    assert table == {"RGB": 3.0, "L": 1.0}
    assert vram_spike.texture_bytes({"RGB": 100, "L": 50}, table) == 350


def test_the_largest_size_is_the_last_that_fits():
    fit = vram_spike.fit(synthetic_grid(), total_mb=8192)
    width, height = vram_spike.largest_size(fit, ["plain"], triangles=0, texture_bytes=0, in_use_mb=2000,
                                            total_mb=8192, aspect=(4, 3))
    assert width * 3 == height * 4

    def need(w, h):
        return vram_spike.predict(fit, ["plain"], w * h, 0, 0) + fit["reserveMB"] + fit["reserveShare"] * 8192

    assert 2000 + need(width, height) <= 8192 < 2000 + need(width + 4 * vram_spike.SIZE_STEP, height + 3 * vram_spike.SIZE_STEP)


def test_a_deadline_fit_covers_every_measured_stretch():
    """D5: startStop_s = base + perMB x package MB + perMP x megapixels, non-negative, its base raised so that no
    measured stretch lies above it."""
    rows = [{"packageMB": mb, "megapixels": mp, "seconds": 0.2 + 0.03 * mb + 0.1 * mp + noise}
            for (mb, mp), noise in zip(itertools.product((1, 90, 170), (0.8, 3.1, 12.6)),
                                       (0.05, -0.02, 0.0, 0.1, -0.05, 0.02, 0.0, 0.03, -0.01))]
    fitted = vram_spike.fit_deadline(rows, ("packageMB", "megapixels"))
    assert fitted["coefficients"]["packageMB"] == pytest.approx(0.03, rel=0.2)
    assert all(fitted["base"] + sum(fitted["coefficients"][k] * row[k] for k in ("packageMB", "megapixels"))
               >= row["seconds"] - 1e-9 for row in rows)


def test_d2_leaves_out_the_buffer_luxcore_allocates_without_textures():
    """LuxCore logs an ImageMaps buffer for a scene with no textures too (3 MiB for the fixture room): a mode with one
    texel count is measured above it, a mode with several by the slope."""
    empty = 3 * MIB
    rows = [{"textureTexels": {}, "textureBytesLogged": empty},
            {"textureTexels": {"L": 4 * 4096 ** 2}, "textureBytesLogged": empty + 4 * 4096 ** 2},
            *[{"textureTexels": {"RGB": n * 4096 ** 2}, "textureBytesLogged": empty + 3 * n * 4096 ** 2 + 1024}
              for n in (4, 8, 16)]]
    assert vram_spike.bytes_per_texel(rows) == {"L": 1.0, "RGB": 3.0}


def test_the_start_stop_fit_recovers_the_per_texture_gib_figure():
    """Task 1b: stopWithin_s gains a texture term. A D5 row without texel counts (Task 1's) takes its package's from the
    grid rows; a package of the new run carries its own."""
    table = {"RGB": 3.0}
    texels = {"golden-a": 0, "golden-b": 8_000_000, "hog-4": 4 * 4096 ** 2, "hog-16": 16 * 4096 ** 2,
              "hog-64": 64 * 4096 ** 2}
    old = [{"package": name, "textureTexels": {"RGB": n} if n else {}} for name, n in texels.items()
           if name != "hog-64"]
    d5 = [{"package": name, "packageMB": mb, "megapixels": mp,
           "startStop_s": 0.5 + 0.004 * mb + 0.2 * mp + 3.5 * n * 3 / 2 ** 30}
          for (name, n), mb in zip(texels.items(), (90, 170, 1, 2, 3)) for mp in (0.8, 12.6)]
    for row in d5:
        if row["package"] == "hog-64":
            row["textureTexels"] = {"RGB": texels["hog-64"]}
    fitted = vram_spike.fit_start_stop(d5, old, table)
    client = vram_spike.proposed_blocks({"baseMB": 1, "filmBytesPerPixel": {}, "bytesPerTriangle": 1,
                                         "buildTriangleFactor": None, "textureBytesPerTexel": table, "reserveMB": 0,
                                         "reserveShare": 0, "assumedInUseMB": None},
                                        {"D5": {"fits": {"startStop": fitted}}})["client"]
    assert client["startStopPerTextureGB_s"] == pytest.approx(3.5, rel=0.01)
    assert client["startStopPerMP_s"] == pytest.approx(0.2, rel=0.01)


def _d4_run(stop_s, reads, marks=None):
    """A D4 run as `measure` records it: `Stop()`'s time in phase render, film output reads in the preview and final
    phases (and one in the mirror pass, which is another session's), and the job's marks."""
    return {"phases": {"render": {"Stop": {"n": 1, "total_s": stop_s, "max_s": stop_s}},
                       "preview": {f"read {kind}": {"n": 3, "total_s": 3 * s, "max_s": s} for kind, s in reads.items()}
                       | {"read_sky_layers": {"n": 3, "total_s": 9.0, "max_s": 3.0}},
                       "final": {"read RGB": {"n": 1, "total_s": 0.1, "max_s": 0.1}},
                       "mirror": {"read ALBEDO": {"n": 1, "total_s": 5.0, "max_s": 5.0}}},
            "figures": {"marks": marks or {}}}


def test_the_stop_halt_rows_add_the_longest_unstoppable_stretch_to_the_slowest_stop():
    """Ruling R34 (P3-3 final review): from a stop to LuxCore's halt the render loop finishes the step it is in (one film
    output read, D4's `read <output>` steps; or a poll, D4's stop -> Stop() marks where renderer 0.12.0 polled alone),
    then calls Stop() (D3's three orders, D4's two runs). One row per size: the slowest of each, added. A composite
    reader (`read_sky_layers`) is not one read, the mirror pass is another session, and a `sessionStop` mark before the
    `stop` one is the mirror pass's Stop()."""
    timings = {
        "D3": {"rows": [{"width": 4000, "height": 3000, "stopOnly": {"stop_s": 0.9}, "A": {"stop_s": 0.8},
                         "B": {"stop_s": 0.85}}]},
        "D4": {"rows": [
            {"width": 4000, "height": 3000, "megapixels": 12.0,
             "stopped": _d4_run(0.88, {"RGB_TONEMAPPED[0]": 0.4}, {"sessionStop": 5.0, "stop": 80.0}),
             "finished": _d4_run(0.95, {"RGB_TONEMAPPED[0]": 0.3})},
            {"width": 6000, "height": 5000, "megapixels": 30.0,
             "stopped": _d4_run(1.3, {"RGB_TONEMAPPED[0]": 0.5}, {"stop": 90.0, "sessionStop": 90.7}),
             "finished": _d4_run(1.4, {"RGB_TONEMAPPED[0]": 0.45})}]}}
    rows = vram_spike.stop_halt_rows(timings)
    assert rows == [{"megapixels": 12.0, "seconds": pytest.approx(0.4 + 0.95)},
                    {"megapixels": 30.0, "seconds": pytest.approx(0.7 + 1.4)}]


def test_R41_the_halt_rows_add_each_measured_stop_path_of_R38():
    """Ruling R41 (P3-3 Task 6 fix round 1): R38 measured whole stops at 23.5 to 24.9 MP, `stop` to `stopping` as the
    client saw it (the LuxCore call the stop waited for, then Stop()), above the spike's line. Each is a row of its own
    at its size, after D3 and D4's; fit_deadline keeps the slowest of each size."""
    timings = {"D3": {"rows": [{"width": 4000, "height": 3000, "stopOnly": {"stop_s": 0.9}}]},
               "D4": {"rows": [{"width": 4000, "height": 3000, "megapixels": 12.0,
                                "stopped": _d4_run(0.88, {"RGB_TONEMAPPED[0]": 0.4}),
                                "finished": _d4_run(0.95, {"RGB_TONEMAPPED[0]": 0.3})}]},
               "R38": {"rows": [{"width": 5000, "height": 5000, "stopToStopping_s": 2.5},
                                {"width": 5000, "height": 5000, "stopToStopping_s": 2.9}]}}
    rows = vram_spike.stop_halt_rows(timings)
    assert rows == [{"megapixels": 12.0, "seconds": pytest.approx(0.4 + 0.95)},
                    {"megapixels": 25.0, "seconds": 2.5}, {"megapixels": 25.0, "seconds": 2.9}]
    fitted = vram_spike.fit_deadline(rows, ("megapixels",))
    assert fitted["points"] == 2 and fitted["base"] + 25.0 * fitted["coefficients"]["megapixels"] >= 2.9 - 1e-9


def test_R44_the_halt_rows_add_each_measured_stop_of_R43():
    """Ruling R44 (BL-230): the stops of the 25 Dec re-runs under the reading by size, above R41's line at 22.2 MP, are
    rows like R38's, after them."""
    timings = {"D3": {"rows": [{"width": 4000, "height": 3000, "stopOnly": {"stop_s": 0.9}}]},
               "D4": {"rows": [{"width": 4000, "height": 3000, "megapixels": 12.0,
                                "stopped": _d4_run(0.88, {"RGB_TONEMAPPED[0]": 0.4}),
                                "finished": _d4_run(0.95, {"RGB_TONEMAPPED[0]": 0.3})}]},
               "R38": {"rows": [{"width": 5000, "height": 5000, "stopToStopping_s": 2.5}]},
               "R43": {"rows": [{"width": 5440, "height": 4080, "stopToStopping_s": 3.353}]}}
    rows = vram_spike.stop_halt_rows(timings)
    assert rows == [{"megapixels": 12.0, "seconds": pytest.approx(0.4 + 0.95)},
                    {"megapixels": 25.0, "seconds": 2.5}, {"megapixels": pytest.approx(22.1952), "seconds": 3.353}]


def test_R41_halt_refits_the_record_in_place(tmp_path, capsys):
    """`vram_spike.py halt RECORD` refits `timings.D5.fits.stopHalt` and `fit.proposed.client`'s two halt figures from
    the record's own timings, keeps the rest, and no row lies above the line it prints."""
    record = {"source": "x", "grid": [{"job": "a"}], "fit": {"proposed": {"client": {"finishBase_s": 0.2,
                                                                                    "stopHaltBase_s": 1.0,
                                                                                    "stopHaltPerMP_s": 0.01}}},
              "timings": {"D3": {"rows": [{"width": 4000, "height": 3000, "stopOnly": {"stop_s": 0.9}}]},
                          "D4": {"rows": [{"width": 4000, "height": 3000, "megapixels": 12.0,
                                           "stopped": _d4_run(0.88, {"RGB_TONEMAPPED[0]": 0.4}),
                                           "finished": _d4_run(0.95, {"RGB_TONEMAPPED[0]": 0.3})}]},
                          "R38": {"rows": [{"width": 5000, "height": 5000, "stopToStopping_s": 2.9}]}}}
    path = tmp_path / "model.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    assert vram_spike.main(["halt", str(path)]) == 0
    written = json.loads(path.read_text(encoding="utf-8"))
    client = written["fit"]["proposed"]["client"]
    assert client["finishBase_s"] == 0.2 and written["grid"] == [{"job": "a"}]
    assert written["timings"]["D5"]["fits"]["stopHalt"]["points"] == 2
    for mp, seconds in ((12.0, 1.35), (25.0, 2.9)):
        assert client["stopHaltBase_s"] + client["stopHaltPerMP_s"] * mp >= seconds - 1e-3
    assert json.loads(capsys.readouterr().out)["lowestLineOverRow"] >= 0.999


def test_the_stop_halt_fit_is_a_proposed_client_figure():
    fitted = vram_spike.fit_deadline([{"megapixels": 12.0, "seconds": 1.35}, {"megapixels": 30.0, "seconds": 2.1}],
                                     ("megapixels",))
    client = vram_spike.proposed_blocks({"baseMB": 1, "filmBytesPerPixel": {}, "bytesPerTriangle": 1,
                                         "buildTriangleFactor": None, "textureBytesPerTexel": {}, "reserveMB": 0,
                                         "reserveShare": 0, "assumedInUseMB": None},
                                        {"D5": {"fits": {"stopHalt": fitted}}})["client"]
    assert client == {"stopHaltBase_s": pytest.approx(0.85, abs=1e-3),
                      "stopHaltPerMP_s": pytest.approx(0.75 / 18, abs=1e-4)}
