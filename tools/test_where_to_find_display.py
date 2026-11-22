"""No-Qt HTML smoke tests for Where to Find. Run: python -m tools.test_where_to_find_display

Extracts only the three presentation methods from ItemsPage, so it can test
filtering and HTML escaping on machines without PySide6. It is not a Qt GUI test.
"""
from __future__ import annotations

import ast
import html
import unittest
from pathlib import Path
from urllib.parse import urlparse

from app.services.item_loot_guides import get_container_guide

PAGE = Path(__file__).resolve().parents[1] / "app" / "ui" / "items_page.py"


def display_class():
    tree = ast.parse(PAGE.read_text(encoding="utf-8"))
    page = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "ItemsPage")
    names = {"_where_to_find_html", "_container_sources_html", "_loose_loot_html"}
    functions = [node for node in page.body if isinstance(node, ast.FunctionDef) and node.name in names]
    if len(functions) != 3:
        raise AssertionError("Missing Where to Find methods")
    cls = ast.ClassDef(name="DisplayOnly", bases=[], keywords=[], body=functions, decorator_list=[])
    module = ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[]))
    ns = {
        "esc": lambda value: html.escape(str(value), quote=True),
        "get_container_guide": get_container_guide,
        "urlparse": urlparse,
    }
    exec(compile(module, str(PAGE), "exec"), ns)
    return ns["DisplayOnly"]


class FakeSource:
    state = "idle"
    checked_maps = 0
    maps = []
    errors = {}
    warning = ""
    index = {}
    indexed_coverage = (0, 0, 0)

    def for_item(self, item_id):
        return []


class HtmlTests(unittest.TestCase):
    def setUp(self):
        self.page = display_class()()
        self.page.spawn_locations = FakeSource()
        self.page._where_requested = False
        self.page._where_show_more = False
        self.item = {"id": "590a3efd86f77437d351a25b", "name": "Gas analyzer"}

    def test_all_sources_shows_containers_and_loose(self):
        self.page._where_view = "all"
        markup = "".join(self.page._where_to_find_html(self.item))
        self.assertIn("Drawer", markup)
        self.assertIn("Toolbox", markup)
        self.assertIn("Look up recorded map spawns", markup)
        self.assertIn("where://view-containers", markup)

    def test_containers_only_hides_loose_positions(self):
        self.page._where_view = "containers"
        self.page._where_requested = True
        markup = "".join(self.page._where_to_find_html(self.item))
        self.assertIn("Sport bag", markup)
        self.assertNotIn("recorded loose loot", markup.lower())
        self.assertNotIn("Source coverage:", markup)
        self.assertNotIn("Refresh map markers", markup)

    def test_loose_only_hides_container_sources(self):
        self.page._where_view = "loose"
        markup = "".join(self.page._where_to_find_html(self.item))
        self.assertIn("Look up recorded map spawns", markup)
        self.assertNotIn("Sport bag", markup)
        self.assertNotIn("Container types (reviewed guides)", markup)

    def test_unknown_item_has_cautious_fallback(self):
        self.page._where_view = "containers"
        item = {"id": "a" * 24, "name": "Unknown", "wikiLink": "https://escapefromtarkov.fandom.com/wiki/Unknown"}
        markup = "".join(self.page._where_to_find_html(item))
        self.assertIn("have not yet been reviewed", markup)
        self.assertIn("Check item locations on the wiki", markup)
        self.assertNotIn("listed container type(s)", markup)

    def test_url_and_html_is_sanitized(self):
        self.page._where_view = "containers"
        item = {"id": "a" * 24, "name": "Unknown", "wikiLink": 'https://escapefromtarkov.fandom.com/wiki/Item?x=\"<bad>'}
        markup = "".join(self.page._where_to_find_html(item))
        self.assertNotIn('<bad>', markup)
        self.assertIn('&quot;&lt;bad&gt;', markup)


if __name__ == "__main__":
    unittest.main(verbosity=2)
