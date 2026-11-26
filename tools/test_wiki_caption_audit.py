"""Verify that the offline audit never assigns captions by position."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from xml.sax.saxutils import escape

from tools.wiki_caption_audit import WIKI, audit, gallery_entries, inline_entries


def image(name, source=None, **fields):
    return {
        "url": f"https://static.wikia.nocookie.net/escapefromtarkov_gamepedia/images/a/ab/{name}.png/revision/latest",
        "source": f"{WIKI}File:{source or name}.png",
        **fields,
    }


class WikiCaptionAuditTests(TestCase):
    def test_inline_caption_ignores_image_options_and_preserves_link_text(self):
        entries = inline_entries(
            "[[File:A.png|thumb|120px|alt=Alternative|Next to [[Gate|the gate]]]]\n"
            "[[File:B.png|frameless|64px|link=Quest item]]\n"
            "<gallery>\n[[File:C.png|thumb|Inside the gallery]]\n</gallery>"
        )
        self.assertEqual(entries["A.png"], [(None, "Next to [[Gate|the gate]]", "Next to the gate")])
        self.assertEqual(entries["B.png"], [(None, "", "")])
        self.assertNotIn("C.png", entries)

    def test_clean_gallery_keeps_ambiguity_and_skips_unsupported_markup(self):
        text = """<!-- <gallery>File:Wrong.png|Hidden</gallery> -->
<gallery>
File:A.png|alt=alternative|Open [[Blue door|the blue door]] by the stairs
File:A.png|An alternate location
File:B.png|{{Context}}
</gallery>"""
        entries = gallery_entries(text)
        self.assertEqual(entries["A.png"][0], (1, "Open [[Blue door|the blue door]] by the stairs",
                                                "Open the blue door by the stairs"))
        self.assertEqual(len(entries["A.png"]), 2)
        self.assertIsNone(entries["B.png"][0][2])
        self.assertNotIn("Wrong.png", entries)

    def test_audit_protects_text_and_keeps_order_and_identity_separate(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            dump = root / "wiki.xml"
            dump.write_text(
                '<mediawiki xmlns="urn:fixture"><page><title>Quest</title><ns>0</ns>'
                '<revision><id>7</id><text>' + escape("""<gallery>
File:B.png|Open the door next to the fence
File:A.png|Walk past the first guard house
File:C.png|Map
File:D.png|Another original caption
</gallery>""") + '</text></revision></page></mediawiki>', encoding="utf-8",
            )
            path = root / "quest.json"
            raw = json.dumps({"quest_id": "quest", "name": "Quest", "images": [
                image("A", order=10, description="An approved description.", visual_review="verified"),
                image("B", order=20), image("C", order=30), image("D", "Other", order=40),
                image("Missing", order=50),
            ]})
            path.write_text(raw, encoding="utf-8")
            data = audit(dump, root)
            self.assertEqual(path.read_text(encoding="utf-8"), raw)
            report = data["guides"]["quest"]
            a, b, c, d, missing = report["rows"]
            self.assertEqual(report["order_inversions"], 1)
            self.assertIsNone(a["suggested_description"])
            self.assertEqual(b["suggested_description"], "Open the door next to the fence")
            self.assertEqual(b["revision_url"], f"{WIKI}Special:PermanentLink/7")
            self.assertEqual(c["quality"], "generic")
            self.assertEqual(d["match"], "Ambiguous Match")
            self.assertIsNone(d["suggested_description"])
            self.assertEqual(missing["match"], "No Match")
