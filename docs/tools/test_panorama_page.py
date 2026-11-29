"""Tests for docs/tools/panorama.html, the offline 360-degree viewer for a saved panorama (standard library only).

Run from the repo root:
    python3 -m unittest discover -s docs/tools -p 'test_panorama*.py' -v

The page is one file that opens from a file:// path with no network (spec 6.3, AC-16-2): its script is inline,
it loads nothing, and it reads the chosen file itself, tags included.
"""

import re
import unittest
from pathlib import Path

import check_pages

PAGE = Path(__file__).resolve().parent / "panorama.html"

# An address that leaves the machine: http:, https:, or protocol-relative (from a file:// page `//host` is a
# Windows network path).
_EXTERNAL = re.compile(r"^\s*(?:https?:|//)", re.I)
_SRC_OR_HREF = re.compile(r"""\b(?:src|href)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.I)


def page_text():
    return PAGE.read_text(encoding="utf-8")


class PanoramaPageTest(unittest.TestCase):
    def test_AC_16_2_the_viewer_page_is_offline(self):
        html = page_text()
        for found in _SRC_OR_HREF.finditer(html):
            value = next(group for group in found.groups() if group is not None)
            self.assertIsNone(_EXTERNAL.match(value), f"an outside address in {found.group(0)!r}")
        self.assertIsNone(re.search(r"<script\b[^>]*\bsrc\s*=", html, re.I), "an external script")
        self.assertIsNone(re.search(r"<link\b", html, re.I), "a <link>: no external style, font or icon")
        self.assertIsNone(
            re.search(r"""\burl\(\s*["']?\s*(?:https?:|//)""", html, re.I), "a CSS url( to an outside address"
        )
        for construct in (
            r"\bfetch\s*\(", r"XMLHttpRequest", r"\bimport\b", r"@import", r"WebSocket", r"<iframe\b",
        ):
            self.assertIsNone(re.search(construct, html, re.I), f"{construct} is not allowed: the page loads nothing")

    def test_AC_16_2_the_viewer_opens_a_local_file_and_reads_its_gpano_tags(self):
        html = page_text()
        self.assertIn('<input type="file"', html)
        self.assertIn("GPano:ProjectionType", html)

    def test_AC_16_2_the_viewer_script_parses(self):
        node = check_pages._find_node()
        if node is None:
            self.skipTest("node is not installed")
        html = page_text()
        self.assertTrue(check_pages._inline_scripts(html).strip(), "the page has an inline script")
        self.assertEqual([], check_pages._node_problems("panorama", html, node))


if __name__ == "__main__":
    unittest.main()
