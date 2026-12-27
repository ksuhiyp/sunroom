# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/prewarm_coverage.py (BL-033, AC-04-3): what counts as a problem in a coverage report, on hand-made reports,
and that the report never names the user's home folder. No GPU."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import prewarm_coverage as coverage  # noqa: E402

GAP_MAX_S, TH03_S = 5.0, 600.0


def prewarm(cold: bool, wall_s: float, kind: str = "prewarmed") -> dict:
    lines = [{"type": "prewarm", "phase": "checking"}]
    if cold:
        lines.append({"type": "prewarm", "phase": "compiling"})
    if kind == "prewarmed":
        lines.append({"type": "prewarmed", "gpu": True, "cold": cold, "seconds": wall_s - 1})
    else:
        lines.append({"type": "error", "code": "prewarm-failed", "message": "boom"})
    return {"lines": lines, "exitCode": 0 if kind == "prewarmed" else 1, "wall_s": wall_s}


def render(first_sample_s: float = 3.0, **changes) -> dict:
    return {"phases": ["loading", "rendering", "finishing"], "status": "done", "device": "gpu", "samples": 30,
            "firstSample_s": first_sample_s, "finalPngMax": 255} | changes


def report(first: dict | None = None, second: dict | None = None, prewarms: list | None = None) -> dict:
    return {"prewarm": prewarms or [prewarm(True, 134.0), prewarm(False, 2.0)],
            "cases": {"example7": {"first": first or render(), "second": second or render()}}}


def problems(made: dict) -> list[str]:
    return coverage.problems(made, GAP_MAX_S, TH03_S)


def test_AC_04_3_a_clean_report_has_no_problems():
    assert problems(report()) == []


def test_a_slow_cold_prewarm_is_a_problem():
    found = problems(report(prewarms=[prewarm(True, 600.1), prewarm(False, 2.0)]))
    assert len(found) == 1 and "600.1" in found[0]
    assert problems(report(prewarms=[prewarm(True, 600.0), prewarm(False, 2.0)])) == []
    assert len(problems(report(prewarms=[prewarm(False, 2.0), prewarm(False, 2.0)]))) == 1  # first was not cold
    assert len(problems(report(prewarms=[prewarm(True, 9.0, "error"), prewarm(False, 2.0)]))) == 1


def test_a_second_prewarm_that_compiles_is_a_problem():
    found = problems(report(prewarms=[prewarm(True, 134.0), prewarm(True, 134.0)]))
    assert len(found) == 1 and "second prewarm" in found[0]


def test_BL_033_a_first_render_that_prepares_the_gpu_is_a_problem():
    slow = render(phases=["loading", "preparing-gpu", "rendering", "finishing"])
    found = problems(report(first=slow))
    assert len(found) == 1 and "preparing-gpu" in found[0] and "example7" in found[0]


def test_BL_033_a_first_frame_gap_over_the_bar_is_a_problem():
    assert problems(report(first=render(8.0), second=render(3.0))) == []
    found = problems(report(first=render(8.01), second=render(3.0)))
    assert len(found) == 1 and "5.01" in found[0]


def test_a_black_or_cpu_render_is_a_problem():
    for bad in ({"finalPngMax": 0}, {"device": "cpu"}, {"samples": 0}, {"status": "error"}, {"finalPngMax": None}):
        for which in ("first", "second"):
            found = problems(report(**{which: render(**bad)}))
            assert len(found) == 1 and which in found[0], (which, bad, found)


def test_a_changed_user_cache_is_a_problem():
    found = problems(report() | {"userCachesUnchanged": {"luxcore": True, "cuda": False}})
    assert len(found) == 1 and "cuda" in found[0]


def test_the_report_writes_the_home_folders_as_tilde():
    homes = coverage.home_forms("C:\\Users\\Someone", Path("/mnt/c/Users/Someone"), "/home/someone")
    made = {"a": "C:\\Users\\Someone\\AppData\\x", "b": ["/mnt/c/Users/Someone/AppData", "/home/someone/.cache"],
            "c": {"d": "c:/users/someone/y", "e": 3, "f": None}}
    assert coverage.scrub(made, homes) == {"a": "~\\AppData\\x", "b": ["~/AppData", "~/.cache"],
                                           "c": {"d": "~/y", "e": 3, "f": None}}


def test_the_home_folder_is_scrubbed_from_problem_lines_too():
    homes = coverage.home_forms("C:\\Users\\Zoé", Path("/mnt/c/Users/Zoé"), "/home/zoé")
    compiled = prewarm(True, 134.0)
    compiled["lines"][-1]["kernelCache"] = "C:\\Users\\Zoé\\AppData\\Local\\Sunroom\\cache"
    failed = prewarm(False, 2.0, "error")
    failed["lines"][-1]["message"] = f"OSError: {'C:' + chr(92) + 'Users' + chr(92) + 'ZOÉ' + chr(92) + 'x'!r}"
    for second in (compiled, failed):
        made = report(prewarms=[prewarm(True, 134.0), second])
        made["problems"] = problems(made)
        made["stderr"] = "c:/users/zoé/y /mnt/c/Users/Zoé/z /home/zoé/w"
        assert len(made["problems"]) == 1
        written = str(coverage.scrub(made, homes)).lower()
        assert "zoé" not in written and "zo\\u00e9" not in written and "~" in written
