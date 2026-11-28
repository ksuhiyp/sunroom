"""Tests for check_pages.py (standard library only).

Run from the repo root:
    python3 -m unittest discover -s docs/tools -p 'test_*.py' -v
"""

import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import check_pages
from check_pages import backlog_problems, page_data, page_problems, roadmap_problems

DATA_TAG = '<script type="application/json" id="data">'


def raw_page(block, script=""):
    """A page whose data block holds `block` exactly as given (no escaping)."""
    parts = [
        "<!doctype html>",
        '<html><head><meta charset="utf-8"><title>t</title></head><body>',
        DATA_TAG,
        block,
        "</script>",
    ]
    if script:
        parts += ["<script>", script, "</script>"]
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


def page(data, script=""):
    """A page holding `data` the way the writers do: one block, `<` escaped as \\u003c."""
    block = json.dumps(data).replace("<", "\\u003c")
    return raw_page(block, script)


def bl(id_="BL-001", **over):
    item = {
        "id": id_, "title": "Fix the thing", "kind": "bug", "area": "render", "phase": 2,
        "priority": "P2", "size": "S", "status": "open", "slot": None,
        "reqs": ["UC-1"], "source": "phase2-log.md", "note": "A short note.",
    }
    item.update(over)
    return item


def rplan(id_, items=(), status="planned", **over):
    plan = {
        "id": id_, "title": f"Title of {id_}", "goal": "The goal.", "items": list(items),
        "size": "M", "targetWeek": "2026-W49", "status": status,
    }
    plan.update(over)
    return plan


def rphase(number, plans, budget=None, **over):
    phase = {
        "phase": number, "title": f"Phase {number}", "milestone": "The milestone.",
        "gatePassed": None, "budget": budget, "plans": plans,
    }
    phase.update(over)
    return phase


def budget(plan_ids):
    return {"plans": list(plan_ids), "setBy": "Suhayb", "date": "2026-11-27"}


def done_plan(id_, phase=1, **over):
    plan = {
        "id": id_, "title": f"Title of {id_}", "phase": phase, "started": "2026-11-20",
        "merged": "2026-11-27", "commit": "7fcc891", "origin": "roadmap plan",
    }
    plan.update(over)
    return plan


def clean_pair():
    """A valid (backlog, roadmap): Phase 2 has a three-plan budget, BL-001 is a P1 slotted
    into the next plan, and one plan is done."""
    backlog = {"version": 1, "items": [
        bl("BL-001", priority="P1", status="planned", slot="lenses"),
        bl("BL-002", status="planned", slot="dry-run"),
        bl("BL-003", phase=3, priority="P3"),
    ]}
    roadmap = {
        "version": 1, "updated": "2026-11-27",
        "phases": [
            rphase(2, [
                rplan("lenses", ["BL-001"], "next"),
                rplan("dry-run", ["BL-002"]),
                rplan("fix", []),
            ], budget(["lenses", "dry-run", "fix"])),
            rphase(3, []),
        ],
        "done": [done_plan("lamps-lit")],
        "changelog": [{"date": "2026-11-27", "text": "Phase 2 budget set."}],
        "backtest": [{"plan": "lamps-lit", "finding": "sky behind glowing glass",
                      "gateCriterion": None, "wouldFail": True, "note": "Would have been caught."}],
    }
    return backlog, roadmap


class ProblemTestCase(unittest.TestCase):
    def assertProblem(self, problems, *fragments):
        self.assertTrue(
            any(all(f in p for f in fragments) for p in problems),
            f"no problem mentions {fragments!r}; problems were {problems!r}",
        )

    def assertClean(self, problems):
        self.assertEqual([], problems)


# ---------------------------------------------------------------- page_data


class PageDataTests(ProblemTestCase):
    def test_returns_the_parsed_block(self):
        data = {"version": 1, "items": [{"id": "BL-001"}]}
        self.assertEqual(data, page_data(page(data)))

    def test_names_a_missing_block(self):
        with self.assertRaisesRegex(ValueError, "no data block"):
            page_data("<html><body><script>var x = 1;</script></body></html>")

    def test_names_a_second_block(self):
        html = page({"a": 1}).replace("</body>", DATA_TAG + "{}</script></body>")
        with self.assertRaisesRegex(ValueError, "2 data blocks"):
            page_data(html)

    def test_names_the_line_of_invalid_json(self):
        html = raw_page('{"a": 1,\n"b": 2,\n"c": }')
        # the block's first line is page line 4, so the bad value is on page line 6
        with self.assertRaisesRegex(ValueError, "invalid JSON.*line 6"):
            page_data(html)

    def test_rejects_a_block_that_is_not_an_object(self):
        with self.assertRaisesRegex(ValueError, "JSON object"):
            page_data(raw_page("[1, 2]"))

    def test_a_note_with_angle_brackets_round_trips(self):
        note = "render <case></script>"
        html = page({"note": note})
        block = html.split(DATA_TAG)[1].split("</script>")[0]
        self.assertIn("\\u003c", block)
        self.assertNotIn("</", block)
        self.assertClean(page_problems(html))
        self.assertEqual(note, page_data(html)["note"])


# ------------------------------------------------------------ page_problems


class PageProblemsTests(ProblemTestCase):
    def with_head(self, extra, data=None):
        return page(data or {}).replace("</head>", extra + "</head>")

    def test_a_plain_page_is_clean(self):
        script = "const el = document.createElement('p'); el.textContent = 'hi <b>';"
        self.assertClean(page_problems(page({"a": 1}, script)))

    def test_local_links_and_data_urls_are_fine(self):
        html = self.with_head(
            '<link rel="icon" href="data:,"><style>a{background:url(data:image/png;base64,AAA)}</style>'
        )
        self.assertClean(page_problems(html))

    def test_flags_a_script_src(self):
        html = page({}).replace("</body>", '<script src="app.js"></script></body>')
        self.assertProblem(page_problems(html), "<script src=")

    def test_flags_a_link_to_http_or_https(self):
        for scheme in ("http", "https"):
            with self.subTest(scheme=scheme):
                html = self.with_head(f'<link rel="stylesheet" href="{scheme}://x.test/a.css">')
                self.assertProblem(page_problems(html), "<link", f"{scheme}:")

    def test_flags_an_import_of_http_or_https(self):
        for style in ("@import 'https://x.test/a.css';", '@import url("http://x.test/a.css");'):
            with self.subTest(style=style):
                html = self.with_head(f"<style>{style}</style>")
                self.assertProblem(page_problems(html), "@import")

    def test_flags_a_url_function_to_http_or_https(self):
        html = self.with_head("<style>body{background:url(https://x.test/a.png)}</style>")
        self.assertProblem(page_problems(html), "url(")

    def test_flags_a_protocol_relative_link(self):
        for href in ('"//x.test/a.css"', "'//x.test/a.css'", "//x.test/a.css"):
            with self.subTest(href=href):
                html = self.with_head(f"<link rel=stylesheet href={href}>")
                self.assertProblem(page_problems(html), "<link", "//x.test")

    def test_flags_a_protocol_relative_import(self):
        for style in ("@import '//x.test/a.css';", '@import "//x.test/a.css";',
                      "@import url(//x.test/a.css);", '@import url( "//x.test/a.css" );'):
            with self.subTest(style=style):
                html = self.with_head(f"<style>{style}</style>")
                self.assertProblem(page_problems(html), "@import", "//x.test")

    def test_flags_a_protocol_relative_url_function(self):
        for value in ("//x.test/a.png", '"//x.test/a.png"', "'//x.test/a.png'", ' "//x.test/a.png"'):
            with self.subTest(value=value):
                html = self.with_head(f"<style>body{{background:url({value})}}</style>")
                self.assertProblem(page_problems(html), "url(", "//x.test")

    def test_paths_with_slashes_inside_are_not_protocol_relative(self):
        html = self.with_head(
            '<link rel="stylesheet" href="/a.css"><link rel="icon" href="img//a.png">'
            "<style>@import 'sub//a.css'; a{background:url(images//a.png)} "
            "b{background:url(/a.png)}</style>"
        )
        self.assertClean(page_problems(html))

    def test_flags_fetch_and_xmlhttprequest(self):
        self.assertProblem(page_problems(page({}, "fetch('data.json')")), "fetch(")
        self.assertProblem(page_problems(page({}, "new XMLHttpRequest()")), "XMLHttpRequest")

    def test_flags_html_injection(self):
        scripts = {
            "innerHTML": "el.innerHTML = x;",
            "outerHTML": "el.outerHTML = x;",
            "insertAdjacentHTML": "el.insertAdjacentHTML('beforeend', x);",
            "document.write": "document.write(x);",
        }
        for construct, script in scripts.items():
            with self.subTest(construct=construct):
                self.assertProblem(page_problems(page({}, script)), construct)

    def test_a_problem_names_its_line(self):
        problems = page_problems(page({}, "var a = 1;\nel.innerHTML = a;"))
        self.assertProblem(problems, "innerHTML", "line 8")

    def test_flags_a_raw_angle_bracket_in_the_data_block(self):
        for note in ("render <case>", "render <case></div>", "a < b"):
            with self.subTest(note=note):
                html = raw_page(json.dumps({"note": note}))
                self.assertProblem(page_problems(html), "data block", "raw '<'", "\\u003c")

    def test_flags_a_comment_start_before_a_script_tag_in_the_data_block(self):
        # No "</" here, but "<!--" then "<script" puts the browser's script parser in the
        # double-escaped state, where the block's own </script> no longer ends it.
        note = "<!-- <script>"
        self.assertNotIn("</", note)
        self.assertProblem(page_problems(raw_page(json.dumps({"note": note}))), "data block", "raw '<'")
        self.assertClean(page_problems(page({"note": note})))

    def test_the_data_block_problem_names_the_page_line_of_the_bracket(self):
        html = raw_page('{"a": 1,\n"b": 2,\n"note": "<x>"}')
        # the block's first line is page line 4, so the bracket is on page line 6
        self.assertProblem(page_problems(html), "data block", "line 6")

    def test_a_note_that_only_mentions_a_banned_construct_is_inert(self):
        data = {"note": "the plugin used innerHTML and fetch( before; see url(https://x.test)"}
        self.assertClean(page_problems(page(data)))


# ---------------------------------------------------------- write_page_data


def real_pages():
    """The two pages under docs/: (name, path)."""
    return [(path.name, path) for path in check_pages._default_paths()]


def block_of(html):
    return html.split(DATA_TAG)[1].split("</script>")[0]


class WritePageDataTests(ProblemTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def copy_of(self, real):
        copy = self.dir / real.name
        copy.write_bytes(real.read_bytes())
        return copy

    def test_a_round_trip_reproduces_each_real_page_byte_for_byte(self):
        for name, real in real_pages():
            with self.subTest(page=name):
                copy = self.copy_of(real)
                check_pages.write_page_data(copy, page_data(copy.read_text(encoding="utf-8")))
                self.assertEqual(real.read_bytes(), copy.read_bytes())

    def test_a_note_with_angle_brackets_comes_back_unchanged_and_leaves_no_raw_bracket(self):
        note = "render <case></script> and <!-- <script>"
        for name, real in real_pages():
            with self.subTest(page=name):
                copy = self.copy_of(real)
                before = copy.read_text(encoding="utf-8")
                data = page_data(before)
                if "items" in data:
                    data["items"][0]["note"] = note
                else:
                    data["changelog"][0]["text"] = note
                check_pages.write_page_data(copy, data)
                after = copy.read_text(encoding="utf-8")
                self.assertNotIn("<", block_of(after))
                self.assertIn("\\u003c", block_of(after))
                self.assertEqual(data, page_data(after))
                self.assertClean(page_problems(after))
                # nothing outside the block moved
                self.assertEqual(before.split(DATA_TAG)[0], after.split(DATA_TAG)[0])
                self.assertEqual(before.split("</script>", 1)[1:], after.split("</script>", 1)[1:])

    def test_the_block_keeps_one_record_per_line(self):
        backlog, roadmap = clean_pair()
        path = self.dir / "roadmap.html"
        path.write_text(page(roadmap), encoding="utf-8")
        check_pages.write_page_data(path, roadmap)
        lines = block_of(path.read_text(encoding="utf-8")).strip("\n").split("\n")
        # the phases' plans, done plans, change-log and back-test lines are one per line
        for plan in ("lenses", "dry-run", "fix", "lamps-lit"):
            with self.subTest(plan=plan):
                self.assertEqual(1, sum(f'{{"id": "{plan}"' in line for line in lines))
        self.assertEqual(1, sum(line.startswith('{"phase": 2') and line.endswith('"plans": [')
                                for line in lines))
        self.assertEqual(1, sum(line.startswith('{"date": "2026-11-27"') for line in lines))
        self.assertEqual(1, sum('"finding": "sky behind glowing glass"' in line for line in lines))
        path.write_text(page(backlog), encoding="utf-8")
        check_pages.write_page_data(path, backlog)
        lines = block_of(path.read_text(encoding="utf-8")).strip("\n").split("\n")
        self.assertEqual(len(backlog["items"]) + 2, len(lines))
        self.assertEqual('{"version":1,"items":[', lines[0])
        self.assertEqual("]}", lines[-1])

    def test_it_changes_only_the_block_and_can_run_twice(self):
        backlog, _ = clean_pair()
        path = self.dir / "backlog.html"
        path.write_text(page({"version": 1, "items": []}, "var x = 1;"), encoding="utf-8")
        before = path.read_text(encoding="utf-8")
        check_pages.write_page_data(path, backlog)
        once = path.read_text(encoding="utf-8")
        check_pages.write_page_data(path, backlog)
        self.assertEqual(once, path.read_text(encoding="utf-8"))
        self.assertEqual(before.split(DATA_TAG)[0], once.split(DATA_TAG)[0])
        self.assertEqual(before.split("</script>", 1)[1], once.split("</script>", 1)[1])
        self.assertEqual(backlog, page_data(once))

    def test_a_page_without_one_data_block_is_left_alone_with_a_message(self):
        path = self.dir / "x.html"
        for html, message in (("<html><body></body></html>", "no data block"),
                              (page({"a": 1}) + DATA_TAG + "{}</script>", "2 data blocks")):
            with self.subTest(message=message):
                path.write_text(html, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, message):
                    check_pages.write_page_data(path, {"a": 2})
                self.assertEqual(html, path.read_text(encoding="utf-8"))


# ----------------------------------------------------------- backlog_problems


class BacklogProblemsTests(ProblemTestCase):
    def check(self, *items):
        return backlog_problems({"version": 1, "items": list(items)})

    def test_a_clean_backlog_has_no_problems(self):
        self.assertClean(self.check(bl("BL-001"), bl("BL-002", status="planned", slot="p"),
                                    bl("BL-003", reqs=["UC-4", "AC-4-1", "TH-9", "G2", "T10"])))

    def test_flags_a_wrong_version_and_a_non_list_items(self):
        self.assertProblem(backlog_problems({"version": 2, "items": []}), "version")
        self.assertProblem(backlog_problems({"version": 1, "items": {}}), "items")

    def test_flags_a_missing_key(self):
        item = bl("BL-007")
        del item["note"]
        self.assertProblem(self.check(item), "BL-007", "missing", "note")

    def test_flags_an_unexpected_key(self):
        self.assertProblem(self.check(bl("BL-008", owner="me")), "BL-008", "unexpected", "owner")

    def test_flags_an_id_that_does_not_match(self):
        for bad in ("BL-1", "bl-001", "BL-0001", "X-001"):
            with self.subTest(id=bad):
                self.assertProblem(self.check(bl(bad)), bad, "id")

    def test_flags_a_duplicate_id(self):
        self.assertProblem(self.check(bl("BL-004"), bl("BL-004")), "BL-004", "duplicate")

    def test_flags_a_value_outside_its_set(self):
        cases = {"kind": "chore", "priority": "P4", "size": "XL", "status": "wip"}
        for key, bad in cases.items():
            with self.subTest(key=key):
                self.assertProblem(self.check(bl("BL-005", **{key: bad})), "BL-005", key, bad)

    def test_flags_a_phase_outside_2_to_4(self):
        for bad in (1, 5, "2", 2.0, True, None):
            with self.subTest(phase=bad):
                self.assertProblem(self.check(bl("BL-006", phase=bad)), "BL-006", "phase")

    def test_flags_an_empty_text_field(self):
        for key in ("area", "title", "source", "note"):
            for bad in ("", "  ", None, 3):
                with self.subTest(key=key, bad=bad):
                    self.assertProblem(self.check(bl("BL-009", **{key: bad})), "BL-009", key)

    def test_flags_a_bad_req(self):
        for bad in ("UC41", "AC-1", "TH-", "G", "uc-1", "UC-1 "):
            with self.subTest(req=bad):
                self.assertProblem(self.check(bl("BL-010", reqs=[bad])), "BL-010", "reqs", repr(bad))
        self.assertProblem(self.check(bl("BL-010", reqs="UC-1")), "BL-010", "reqs")
        self.assertProblem(self.check(bl("BL-010", reqs=[7])), "BL-010", "reqs")

    def test_flags_a_slot_that_is_not_a_string_or_null(self):
        self.assertProblem(self.check(bl("BL-011", slot=5)), "BL-011", "slot")

    def test_planned_and_in_plan_need_a_slot(self):
        for status in ("planned", "in plan"):
            with self.subTest(status=status):
                self.assertProblem(self.check(bl("BL-012", status=status, slot=None)),
                                   "BL-012", status, "slot")
                self.assertClean(self.check(bl("BL-012", status=status, slot="p")))

    def test_flags_an_item_that_is_not_an_object(self):
        self.assertProblem(self.check("BL-001"), "items[0]")


# ---------------------------------------------------------- roadmap_problems


class RoadmapProblemsTests(ProblemTestCase):
    def setUp(self):
        self.backlog, self.roadmap = clean_pair()

    def problems(self):
        return roadmap_problems(self.roadmap, self.backlog)

    def phase(self, number):
        return next(p for p in self.roadmap["phases"] if p["phase"] == number)

    def at_the_gate(self):
        """The state after the last budget plan's checkpoint: all three budget plans are done, so
        Phase 2 lists no plan, nothing is `next`, and the items they closed are done."""
        self.phase(2)["plans"] = []
        self.roadmap["done"] += [done_plan(pid, phase=2) for pid in ("lenses", "dry-run", "fix")]
        self.backlog["items"][0].update(status="done", slot="lenses")
        self.backlog["items"][1].update(status="done", slot="dry-run")

    def after_the_go(self):
        """The state after Suhayb's go: Phase 2's gate has passed, Phase 3 is current with no
        budget and only proposed plans."""
        self.at_the_gate()
        self.phase(2)["gatePassed"] = "2026-12-20"
        self.phase(3)["plans"] = [rplan("later", [], "proposed")]

    def test_a_clean_pair_has_no_problems(self):
        self.assertClean(self.problems())

    # shape

    def test_flags_a_wrong_version_and_a_bad_updated_date(self):
        self.roadmap["version"] = 2
        self.roadmap["updated"] = "2026-13-01"
        problems = self.problems()
        self.assertProblem(problems, "version")
        self.assertProblem(problems, "updated", "2026-13-01")

    def test_flags_a_missing_top_level_key(self):
        del self.roadmap["backtest"]
        self.assertProblem(self.problems(), "roadmap", "missing", "backtest")

    def test_flags_a_missing_phase_key(self):
        del self.phase(3)["milestone"]
        self.assertProblem(self.problems(), "Phase 3", "missing", "milestone")

    def test_flags_a_phase_number_outside_0_to_4_and_a_repeated_one(self):
        self.phase(3)["phase"] = 7
        self.assertProblem(self.problems(), "7", "phase")
        self.phase(7)["phase"] = 2
        self.assertProblem(self.problems(), "Phase 2", "more than once")

    def test_flags_a_bad_budget(self):
        self.phase(2)["budget"]["date"] = "27 Nov"
        self.phase(2)["budget"]["setBy"] = ""
        problems = self.problems()
        self.assertProblem(problems, "Phase 2", "budget", "date")
        self.assertProblem(problems, "Phase 2", "budget", "setBy")
        self.phase(2)["budget"] = "lenses"
        self.assertProblem(self.problems(), "Phase 2", "budget")

    def test_flags_a_bad_plan_field(self):
        plan = self.phase(2)["plans"][1]
        plan["size"] = "XL"
        plan["targetWeek"] = "2026-W54"
        plan["status"] = "doing"
        plan["goal"] = ""
        plan["items"] = "BL-002"
        problems = self.problems()
        for key in ("size", "targetWeek", "status", "goal", "items"):
            with self.subTest(key=key):
                self.assertProblem(problems, "plan dry-run", key)

    def test_flags_a_bad_item_id_in_a_plan(self):
        self.phase(2)["plans"][2]["items"] = ["BL-1"]
        self.assertProblem(self.problems(), "plan fix", "BL-1")

    def test_flags_a_bad_done_plan(self):
        bad = done_plan("lamps-lit", phase=9, started="yesterday", merged="2026-02-30",
                        commit="xyz", origin="hunch")
        self.roadmap["done"] = [bad]
        problems = self.problems()
        for key in ("phase", "started", "merged", "commit", "origin"):
            with self.subTest(key=key):
                self.assertProblem(problems, "done plan lamps-lit", key)

    def test_a_commit_is_7_to_40_hex_characters(self):
        for good in ("7fcc891", "7" * 40, "7FCC891"):
            with self.subTest(commit=good):
                self.roadmap["done"] = [done_plan("lamps-lit", commit=good)]
                self.assertClean(self.problems())
        for bad in ("7fcc89", "7" * 41, "7fcc89g"):
            with self.subTest(commit=bad):
                self.roadmap["done"] = [done_plan("lamps-lit", commit=bad)]
                self.assertProblem(self.problems(), "done plan lamps-lit", "commit")

    def test_flags_a_bad_changelog_line(self):
        self.roadmap["changelog"] = [{"date": "2026-11-27", "text": ""}, {"date": "Nov 27", "text": "x"}]
        problems = self.problems()
        self.assertProblem(problems, "changelog[0]", "text")
        self.assertProblem(problems, "changelog[1]", "date")

    def test_flags_a_bad_backtest_line(self):
        self.roadmap["backtest"] = [{"plan": "lamps-lit", "finding": "f", "gateCriterion": 3,
                                     "wouldFail": "yes", "note": ""}]
        problems = self.problems()
        for key in ("gateCriterion", "wouldFail", "note"):
            with self.subTest(key=key):
                self.assertProblem(problems, "backtest[0]", key)

    def test_a_backtest_gate_criterion_may_be_text_or_null(self):
        self.roadmap["backtest"][0]["gateCriterion"] = "AC-11-4 holds in twilight"
        self.assertClean(self.problems())

    # plan ids, the budget, the current phase, `next`

    def test_flags_a_plan_id_used_twice(self):
        self.phase(3)["plans"] = [rplan("lenses", [], "planned")]
        self.assertProblem(self.problems(), "plan lenses", "more than once")

    def test_flags_a_plan_id_in_a_phase_and_in_done(self):
        self.roadmap["done"] = [done_plan("fix")]
        self.assertProblem(self.problems(), "plan fix", "more than once")

    def test_flags_a_plan_that_is_not_in_the_approved_budget(self):
        self.phase(2)["plans"].append(rplan("finding-fix", [], "proposed"))
        self.assertProblem(self.problems(),
                           "plan finding-fix is in Phase 2 but not in its approved budget")

    def test_flags_a_budget_plan_that_is_not_in_the_phase(self):
        self.phase(2)["budget"]["plans"].append("ghost")
        self.assertProblem(self.problems(), "plan ghost", "Phase 2", "budget", "not in")

    def test_a_done_plan_may_stay_in_the_budget(self):
        self.phase(2)["budget"]["plans"].insert(0, "lamps-lit")
        self.roadmap["done"] = [done_plan("lamps-lit", phase=2)]
        self.assertClean(self.problems())

    def test_a_later_phase_with_plans_needs_no_budget_yet(self):
        self.phase(3)["plans"] = [rplan("later", [], "proposed")]
        self.assertClean(self.problems())

    def test_flags_no_next_plan(self):
        self.phase(2)["plans"][0]["status"] = "planned"
        self.assertProblem(self.problems(), "exactly one", "next", "none")

    def test_flags_two_next_plans(self):
        self.phase(2)["plans"][1]["status"] = "next"
        self.assertProblem(self.problems(), "exactly one", "next", "lenses", "dry-run")

    def test_next_must_be_the_first_unfinished_budget_plan(self):
        self.phase(2)["plans"][0]["status"] = "planned"
        self.phase(2)["plans"][1]["status"] = "next"
        self.assertProblem(self.problems(), "plan dry-run has status next",
                           "first unfinished plan of the Phase 2 budget is lenses")

    def test_next_skips_a_done_budget_plan(self):
        self.phase(2)["budget"]["plans"].insert(0, "lamps-lit")
        self.roadmap["done"] = [done_plan("lamps-lit", phase=2)]
        self.assertClean(self.problems())
        self.phase(2)["plans"][0]["status"] = "planned"
        self.assertProblem(self.problems(), "exactly one", "next")

    # the gate: gatePassed, the current phase, what `next` means

    def test_flags_a_missing_and_a_bad_gate_passed(self):
        del self.phase(3)["gatePassed"]
        self.assertProblem(self.problems(), "Phase 3", "missing", "gatePassed")
        self.phase(3)["gatePassed"] = "27 Nov"
        self.assertProblem(self.problems(), "Phase 3", "gatePassed", "27 Nov", "date")
        self.phase(3)["gatePassed"] = 7
        self.assertProblem(self.problems(), "Phase 3", "gatePassed", "7")

    def test_the_state_at_the_gate_is_valid_with_no_next_plan(self):
        self.at_the_gate()
        self.assertClean(self.problems())

    def test_a_next_plan_is_flagged_once_the_budget_is_all_done(self):
        self.at_the_gate()
        self.phase(3)["plans"] = [rplan("later", [], "next")]
        self.phase(3)["budget"] = budget(["later"])
        self.assertProblem(self.problems(), "plan later has status next", "Phase 2 budget is done",
                           "the gate is next")

    def test_the_state_after_the_go_is_valid(self):
        self.after_the_go()
        self.assertClean(self.problems())

    def test_a_phase_whose_gate_passed_may_list_no_open_plan(self):
        self.phase(2)["gatePassed"] = "2026-12-20"
        problems = self.problems()
        for pid in ("lenses", "dry-run", "fix"):
            with self.subTest(plan=pid):
                self.assertProblem(problems, "Phase 2", "gate passed", f"plan {pid}")

    def test_the_current_phase_is_the_lowest_whose_gate_has_not_passed(self):
        self.after_the_go()
        self.phase(3)["plans"] = [rplan("later", [], "next")]
        self.phase(3)["budget"] = budget(["later"])
        self.assertClean(self.problems())

    def test_a_later_phase_cannot_have_the_next_plan_while_an_earlier_gate_is_open(self):
        self.phase(3)["plans"] = [rplan("later", [], "next")]
        self.phase(3)["budget"] = budget(["later"])
        self.assertProblem(self.problems(), "exactly one", "next", "lenses", "later")
        self.phase(2)["plans"][0]["status"] = "planned"
        self.assertProblem(self.problems(), "plan later has status next",
                           "first unfinished plan of the Phase 2 budget is lenses")

    def test_a_plan_in_a_phase_without_a_budget_must_be_proposed(self):
        for status in ("next", "planned"):
            with self.subTest(status=status):
                self.after_the_go()
                self.phase(3)["plans"] = [rplan("later", [], status)]
                self.assertProblem(self.problems(), "plan later", "Phase 3", "no approved budget",
                                   "proposed", status)

    def test_a_later_phase_without_a_budget_also_holds_only_proposed_plans(self):
        self.phase(3)["plans"] = [rplan("later", [], "planned")]
        self.assertProblem(self.problems(), "plan later", "Phase 3", "no approved budget", "proposed")

    def test_gate_dates_ascend_with_the_phase_number(self):
        self.roadmap["phases"].insert(0, rphase(1, [], gatePassed="2026-11-20"))
        self.phase(2)["gatePassed"] = "2026-11-18"
        self.phase(2)["plans"] = []
        problems = self.problems()
        self.assertProblem(problems, "Phase 2", "2026-11-18", "Phase 1", "2026-11-20")
        self.phase(2)["gatePassed"] = "2026-11-21"
        self.assertFalse(any("Phase 2" in p and "Phase 1" in p for p in self.problems()))

    def test_a_gate_cannot_pass_before_an_earlier_one(self):
        self.roadmap["phases"].insert(0, rphase(1, []))
        self.phase(2)["gatePassed"] = "2026-11-21"
        self.phase(2)["plans"] = []
        self.assertProblem(self.problems(), "Phase 2", "gate", "Phase 1", "not passed")

    def test_the_p1_rule_does_not_apply_at_the_gate(self):
        self.at_the_gate()
        self.backlog["items"].append(bl("BL-004", priority="P1"))
        self.assertClean(self.problems())

    # references between the pages

    def test_flags_a_plan_that_lists_a_missing_item(self):
        self.phase(2)["plans"][2]["items"] = ["BL-099"]
        self.assertProblem(self.problems(), "plan fix", "BL-099", "not in the backlog")

    def test_flags_a_slot_that_names_no_plan(self):
        self.backlog["items"][2]["slot"] = "nowhere"
        self.assertProblem(self.problems(), "BL-003", "slot", "nowhere")

    def test_flags_an_unfinished_item_slotted_to_a_done_plan(self):
        for status in ("open", "planned", "in plan"):
            with self.subTest(status=status):
                self.backlog["items"][2]["slot"] = "lamps-lit"
                self.backlog["items"][2]["status"] = status
                self.assertProblem(self.problems(), "BL-003", "lamps-lit", "already done")

    def test_a_done_or_dropped_item_may_keep_the_slot_of_the_done_plan_that_closed_it(self):
        for status in ("done", "dropped"):
            with self.subTest(status=status):
                self.backlog["items"][2]["slot"] = "lamps-lit"
                self.backlog["items"][2]["status"] = status
                self.assertClean(self.problems())

    def test_a_null_slot_is_fine_for_any_status(self):
        for status in ("open", "done", "dropped"):
            with self.subTest(status=status):
                self.backlog["items"][2]["status"] = status
                self.assertClean(self.problems())

    def test_a_done_item_slotted_to_nothing_is_dangling(self):
        self.backlog["items"][2].update(status="done", slot="nowhere")
        self.assertProblem(self.problems(), "BL-003", "slot nowhere", "no plan nowhere exists")

    def test_a_done_item_slotted_to_an_open_plan_must_be_listed_by_it(self):
        self.backlog["items"][2].update(status="done", slot="fix")
        self.assertProblem(self.problems(), "BL-003", "fix", "does not list")
        self.phase(2)["plans"][2]["items"] = ["BL-003"]
        self.assertClean(self.problems())

    def test_an_open_plan_listing_an_item_needs_that_slot_whatever_its_status(self):
        self.backlog["items"][2].update(status="done", slot="lamps-lit")
        self.phase(2)["plans"][2]["items"] = ["BL-003"]
        self.assertProblem(self.problems(), "plan fix", "BL-003", "lamps-lit")

    def test_flags_a_slotted_item_its_plan_does_not_list(self):
        self.backlog["items"][2]["slot"] = "fix"
        self.assertProblem(self.problems(), "BL-003", "fix", "does not list")

    def test_flags_a_listed_item_whose_slot_is_empty(self):
        self.phase(2)["plans"][2]["items"] = ["BL-003"]
        self.assertProblem(self.problems(), "plan fix", "BL-003", "null")

    def test_flags_a_listed_item_whose_slot_is_another_plan(self):
        self.phase(2)["plans"][2]["items"] = ["BL-002"]
        self.assertProblem(self.problems(), "plan fix", "BL-002", "dry-run")

    def test_an_open_item_has_no_slot(self):
        self.backlog["items"][1]["status"] = "open"
        self.assertProblem(self.problems(), "BL-002", "open", "slot", "dry-run")

    def test_a_slot_must_name_a_plan_of_a_budget(self):
        self.after_the_go()
        self.phase(3)["plans"][0]["items"] = ["BL-003"]
        self.backlog["items"][2].update(status="planned", slot="later")
        self.assertProblem(self.problems(), "BL-003", "later", "Phase 3", "no approved budget")

    def test_a_slot_into_a_plan_outside_its_phases_budget_is_flagged(self):
        self.phase(2)["budget"]["plans"].remove("fix")
        self.phase(2)["plans"][2]["items"] = ["BL-003"]
        self.backlog["items"][2].update(status="planned", slot="fix")
        problems = self.problems()
        self.assertProblem(problems, "BL-003", "fix", "not in the Phase 2 budget")

    # P1

    def test_flags_an_open_p1_of_the_current_phase_without_a_slot(self):
        self.backlog["items"].append(bl("BL-004", priority="P1"))
        self.assertProblem(self.problems(), "BL-004", "P1", "Phase 2", "lenses")

    def test_flags_an_open_p1_slotted_into_a_later_plan(self):
        self.backlog["items"][0]["slot"] = "dry-run"
        self.phase(2)["plans"][0]["items"] = []
        self.phase(2)["plans"][1]["items"] = ["BL-001", "BL-002"]
        self.assertProblem(self.problems(), "BL-001", "P1", "dry-run", "lenses")

    def test_the_p1_rule_still_fires_with_two_next_plans(self):
        self.phase(2)["plans"][1]["status"] = "next"
        self.backlog["items"].append(bl("BL-004", priority="P1"))
        problems = self.problems()
        self.assertProblem(problems, "exactly one", "next", "lenses", "dry-run")
        self.assertProblem(problems, "BL-004", "P1", "Phase 2", "lenses")

    def test_the_p1_rule_still_fires_with_no_next_plan(self):
        self.phase(2)["plans"][0]["status"] = "planned"
        self.backlog["items"].append(bl("BL-004", priority="P1"))
        problems = self.problems()
        self.assertProblem(problems, "exactly one", "next", "none")
        self.assertProblem(problems, "BL-004", "P1", "Phase 2", "lenses")

    def test_a_p1_in_the_first_budget_plan_passes_whichever_plans_are_next(self):
        self.phase(2)["plans"][1]["status"] = "next"
        problems = self.problems()
        self.assertProblem(problems, "exactly one", "next")
        self.assertFalse(any("P1" in p for p in problems), problems)

    def test_the_p1_rule_skips_a_budget_id_that_is_not_a_plan_of_the_phase(self):
        self.phase(2)["budget"]["plans"].insert(0, "ghost")
        problems = self.problems()
        self.assertProblem(problems, "plan ghost", "budget")
        self.assertFalse(any("P1" in p for p in problems), problems)

    def test_the_p1_rule_has_no_plan_to_compare_with_when_the_phase_has_no_budget(self):
        self.after_the_go()
        self.backlog["items"].append(bl("BL-004", priority="P1", phase=3))
        self.assertClean(self.problems())

    def test_p1_rule_ignores_other_phases_other_priorities_and_finished_items(self):
        self.backlog["items"] += [
            bl("BL-004", priority="P1", phase=3),
            bl("BL-005", priority="P2"),
            bl("BL-006", priority="P1", status="done"),
            bl("BL-007", priority="P1", status="dropped"),
        ]
        self.assertClean(self.problems())

    def test_malformed_data_is_reported_not_raised(self):
        self.phase(2)["budget"]["plans"] = [["lenses"], {"id": "fix"}, True]
        self.phase(2)["plans"][0]["items"] = [["BL-001"], 5]
        self.backlog["items"][0]["slot"] = ["lenses"]
        self.backlog["items"].append(None)
        self.assertProblem(self.problems(), "Phase 2", "budget", "list of plan ids")
        self.assertProblem(roadmap_problems({"version": 1}, True), "roadmap", "missing")
        self.assertEqual(["roadmap: must be an object"], roadmap_problems([], {}))
        self.assertEqual(["backlog: must be an object"], backlog_problems([]))

    def test_does_not_modify_its_arguments(self):
        before = copy.deepcopy((self.backlog, self.roadmap))
        self.problems()
        self.assertEqual(before, (self.backlog, self.roadmap))


# ----------------------------------------------------------------- main


class MainTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.backlog, self.roadmap = clean_pair()

    def write(self, name, html):
        path = self.dir / name
        path.write_text(html, encoding="utf-8")
        return str(path)

    def paths(self, backlog_script="", roadmap_script=""):
        return (self.write("backlog.html", page(self.backlog, backlog_script)),
                self.write("roadmap.html", page(self.roadmap, roadmap_script)))

    def run_main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = check_pages.main(list(argv))
        return code, out.getvalue()

    def test_a_clean_pair_prints_ok_and_returns_0(self):
        code, out = self.run_main(*self.paths())
        self.assertEqual((0, "pages: ok\n"), (code, out))

    def test_prints_each_problem_prefixed_by_the_page_name(self):
        self.backlog["items"][2]["slot"] = "nowhere"
        self.backlog["items"][1]["kind"] = "chore"
        code, out = self.run_main(*self.paths("el.innerHTML = 1;"))
        self.assertEqual(1, code)
        lines = out.splitlines()
        self.assertTrue(any(l.startswith("backlog.html: ") and "innerHTML" in l for l in lines), out)
        self.assertTrue(any(l.startswith("backlog.html: ") and "BL-002" in l and "kind" in l
                            for l in lines), out)
        self.assertTrue(any(l.startswith("roadmap.html: ") and "BL-003" in l and "nowhere" in l
                            for l in lines), out)
        self.assertNotIn("pages: ok", out)

    def test_reports_a_missing_file_and_still_checks_the_other(self):
        backlog = self.write("backlog.html", page(self.backlog))
        code, out = self.run_main(backlog, str(self.dir / "roadmap.html"))
        self.assertEqual(1, code)
        self.assertIn("roadmap.html: ", out)
        self.assertIn("not found", out)

    def test_reports_unreadable_data(self):
        backlog, roadmap = self.paths()
        Path(roadmap).write_text(raw_page('{"version": }'), encoding="utf-8")
        code, out = self.run_main(backlog, roadmap)
        self.assertEqual(1, code)
        self.assertIn("roadmap.html: invalid JSON", out)

    def test_wrong_number_of_paths_is_a_usage_error(self):
        code, out = self.run_main("only-one.html")
        self.assertEqual(2, code)
        self.assertIn("usage", out.lower())

    def test_with_no_paths_it_uses_the_two_pages_under_docs(self):
        root = Path(check_pages.__file__).resolve().parents[2]
        self.assertEqual([root / "docs" / "backlog.html", root / "docs" / "roadmap.html"],
                         check_pages._default_paths())

    def test_skips_the_script_check_with_a_note_when_node_is_missing(self):
        with mock.patch.object(check_pages, "_find_node", return_value=None):
            code, out = self.run_main(*self.paths("const = ;"))
        self.assertEqual(0, code)
        self.assertIn("node not found", out)
        self.assertTrue(out.endswith("pages: ok\n"), out)

    def test_does_not_look_for_node_when_there_is_no_script_to_check(self):
        with mock.patch.object(check_pages, "_find_node") as find:
            code, out = self.run_main(*self.paths())
        self.assertEqual(0, code)
        find.assert_not_called()

    @unittest.skipUnless(check_pages._find_node(), "node is not installed")
    def test_node_check_passes_a_valid_script(self):
        code, out = self.run_main(*self.paths("const x = 1;\nconsole.log(x);"))
        self.assertEqual((0, "pages: ok\n"), (code, out))

    @unittest.skipUnless(check_pages._find_node(), "node is not installed")
    def test_node_check_reports_a_syntax_error_at_the_page_line(self):
        code, out = self.run_main(*self.paths("const = ;"))
        self.assertEqual(1, code)
        self.assertIn("backlog.html: ", out)
        self.assertIn("SyntaxError", out)
        self.assertIn(".js:7", out)  # raw_page puts the script's first line on page line 7
        self.assertNotIn("Node.js v", out)  # node's stack trace is noise
        self.assertNotIn("pages: ok", out)

    @unittest.skipUnless(check_pages._find_node(), "node is not installed")
    def test_node_check_ignores_the_json_block(self):
        self.backlog["items"][0]["note"] = "const = ; is not JavaScript here"
        code, out = self.run_main(*self.paths("const x = 1;"))
        self.assertEqual((0, "pages: ok\n"), (code, out))


class FindNodeTests(unittest.TestCase):
    def test_falls_back_to_the_newest_nvm_node(self):
        with tempfile.TemporaryDirectory() as home:
            for version in ("v9.11.2", "v10.1.0", "v18.20.8"):
                node = Path(home, ".nvm", "versions", "node", version, "bin", "node")
                node.parent.mkdir(parents=True)
                node.write_text("#!/bin/sh\n")
            with mock.patch.dict(os.environ, {"HOME": home}), \
                    mock.patch.object(check_pages.shutil, "which", return_value=None):
                found = check_pages._find_node()
            self.assertEqual(str(Path(home, ".nvm", "versions", "node", "v18.20.8", "bin", "node")), found)

    def test_prefers_node_on_the_path(self):
        with mock.patch.object(check_pages.shutil, "which", return_value="/usr/bin/node"):
            self.assertEqual("/usr/bin/node", check_pages._find_node())

    def test_returns_none_when_there_is_no_node(self):
        with tempfile.TemporaryDirectory() as home:
            with mock.patch.dict(os.environ, {"HOME": home}), \
                    mock.patch.object(check_pages.shutil, "which", return_value=None):
                self.assertIsNone(check_pages._find_node())


if __name__ == "__main__":
    unittest.main()
