"""Test Wiki editorial precedence, extraction and optional review."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PySide6.QtWidgets import QApplication, QPlainTextEdit

from app.models.guide_catalog import GuideCatalog
from tools.wiki_baseline import RenderedGallery, build, rendered_pages
from tools.wiki_editorial_review import WikiEditorialReview

FIRST, SECOND = "a" * 24, "b" * 24
PAGE = "https://escapefromtarkov.fandom.com/wiki/Example"


def reference(name):
    return {"url": f"https://static.wikia.nocookie.net/escapefromtarkov/images/a/ab/{name}.png",
            "source": f"https://escapefromtarkov.fandom.com/wiki/File:{name}.png",
            "description": "Reference image."}


class Offline:
    def load(self, url, callback):
        callback(None, None)


class WikiBaselineTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.guides = self.root / "original"
        self.guides.mkdir()
        self.images = [reference(name) for name in ("A", "Extra", "B")]
        for quest in (FIRST, SECOND):
            (self.guides / f"{quest}.json").write_text(json.dumps({
                "quest_id": quest, "name": quest, "images": self.images,
            }), encoding="utf8")
        rows = [{"file": name + ".png", "url": image["url"], "match": "Exact Match",
                 "quality": "no_caption", "source": PAGE}
                for name, image in zip(("A", "Extra", "B"), self.images)]
        self.audit = {"guides": {quest: {"rows": rows} for quest in (FIRST, SECOND)},
                      "rights": {"attribution": "Wiki contributors"}, "dump_sha256": "evidence"}
        self.rendered = {"example": (42, [("B.png", "Read this first", True), ("A.png", "Read this second", True)])}
        self.payload, self.report = build(self.guides, self.audit, self.rendered)
        self.catalog = GuideCatalog(self.root / "profile", external=self.guides)
        self.catalog.import_personal(GuideCatalog.scan(self.guides))
        self.catalog.external = None
        self.personal = (self.catalog.directory / "personal.json").read_bytes()

    def test_rendered_visible_caption_uses_file_anchor_and_document_order(self):
        html = """<ul><li class="gallerybox"><div class="thumb">
          <a href="/wiki/File:B.png"><img alt="Alt text"></a></div>
          <div class="gallerytext"><p>Read <b>first</b> <a href="/wiki/File:Other.png">here</a></p></div></li></ul>
          <figure><a href="./File:A.png"><img alt="Fallback text"></a><figcaption>Read second</figcaption></figure>
          <img alt="Standalone alt text">"""
        expected = [("B.png", "Read first here", True), ("A.png", "Read second", False)]
        self.assertEqual(RenderedGallery(html).rows, expected)
        (self.root / "page.json").write_text(json.dumps({"parse": {
            "title": "Example", "revid": 42, "text": {"*": html},
        }}), encoding="utf8")
        self.assertEqual(rendered_pages(self.root), {"example": (42, expected)})
        images = self.payload["guides"][FIRST]["images"]
        self.assertEqual([image["url"] for image in images], [self.images[i]["url"] for i in (2, 0, 1)])
        self.assertEqual(images[0]["wiki_baseline"]["revision"], "42")
        self.assertIn("Additional", images[-1]["wiki_baseline"]["issues"])
        self.assertEqual(images[-1]["description"], "")

    def test_active_profile_precedence_persistence_and_quest_rollback(self):
        version = self.catalog.wiki.activate(self.payload)
        self.assertEqual(self.catalog.source()[0], "Wiki Baseline")
        other = self.catalog.lookup({"id": SECOND}).images
        images = list(self.catalog.lookup({"id": FIRST}).images)
        images[0]["description"] = "Personal correction."
        images.reverse()
        self.catalog.wiki.apply(version, FIRST, images, {})
        restarted = GuideCatalog(self.catalog.directory)
        self.assertEqual(restarted.lookup({"id": FIRST}).images[-1]["description"], "Personal correction.")
        self.assertEqual(restarted.lookup({"id": SECOND}).images, other)
        self.assertEqual(GuideCatalog(self.root / "pve-profile").source()[0], "Checkout guides")
        self.assertEqual((self.catalog.directory / "personal.json").read_bytes(), self.personal)
        restarted.wiki.rollback(version, FIRST, restarted.wiki.correction(version, FIRST))
        self.assertEqual(restarted.lookup({"id": FIRST}).images[0]["description"], "Read this first")
        restarted.wiki.deactivate()
        self.assertEqual(restarted.source()[0], "Imported catalog")
        self.assertEqual(restarted.lookup({"id": FIRST}).images[0]["description"], "Reference image.")

    def test_vertical_navigation_is_read_only_until_apply(self):
        app = QApplication.instance() or QApplication([])
        self.catalog.wiki.activate(self.payload)
        window = WikiEditorialReview(self.catalog, Offline())
        self.addCleanup(window.close)
        self.assertEqual(len(window.findChildren(QPlainTextEdit)), 3)
        self.assertFalse(window.apply_button.isEnabled())
        window.next_quest()
        self.assertEqual(window.quest, SECOND)
        self.assertFalse((self.catalog.wiki.root / "corrections").exists())
        window.findChildren(QPlainTextEdit)[0].setPlainText("Corrected caption")
        self.assertTrue(window.apply_button.isEnabled())
        window.move(0, 2)
        window.apply()
        self.assertEqual(self.catalog.lookup({"id": SECOND}).images[-1]["description"], "Corrected caption")
        self.assertEqual(window.status.text(), "Customized")
        app.processEvents()
