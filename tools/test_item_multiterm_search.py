"""Offline regression tests for the lightweight Items search.

Run from the TarkovWikiLite project root:
    python -m tools.test_item_multiterm_search
"""

from unittest import TestCase

from app.services.item_search_index import (
    normalize_search,
    search_index,
    _search_words,
)


ITEMS = [
    {"id": "1", "name": "Health Resort west wing room 218 key", "shortName": "W218"},
    {"id": "2", "name": "Health Resort west wing room 219 key", "shortName": "W219"},
    {"id": "3", "name": "Health Resort east wing room 218 key", "shortName": "E218"},
    {"id": "4", "name": "Dorm room 218 key", "shortName": "Dorm 218"},
    {"id": "5", "name": "Room 1218 key", "shortName": "Room 1218"},
    {"id": "6", "name": "Gas analyzer", "shortName": "GasAn"},
    {"id": "7", "name": "RB-ST key", "shortName": "RB-ST"},
    {"id": "8", "name": "An unrelated item", "shortName": "Another"},
    {"id": "9", "name": "Health Resort west wing room 218 key", "shortName": "Duplicate",},
]


def ids(query: str) -> list[str]:
    return [item["id"] for item in search_index(ITEMS, query)]


class SearchRelevanceTests(TestCase):
    def test_word_boundaries_rank_before_substrings(self):
        rows = [
            {"id": "1", "name": "Medical light", "shortName": "LED"},
            {"id": "2", "name": "LEDX Skin Transilluminator", "shortName": "LEDX"},
            {"id": "3", "name": "Medical LEDX kit", "shortName": ""},
            {"id": "4", "name": "Medical LED kit", "shortName": ""},
            {"id": "5", "name": "Aluminum railed mount", "shortName": ""},
            {"id": "6", "name": "Power supply unit", "shortName": "PSU"},
            {"id": "7", "name": "Portable powerbank", "shortName": ""},
            {"id": "8", "name": "Tetriz portable game", "shortName": "Tetriz"},
            {"id": "9", "name": "Prototype Tetris screen", "shortName": ""},
        ]
        for query, expected in (
            ("led", ["1", "2", "3", "4", "5"]), ("ailed", ["5"]),
            ("power", ["6", "7"]), ("tet", ["8", "9"]),
            ("power supply unit", ["6"]), ("psu", ["6"]), ("railed mount", ["5"]),
        ):
            with self.subTest(query=query):
                self.assertEqual([row["id"] for row in search_index(rows, query)], expected)


def main() -> None:
    assert ids("west wing 218") == ["1", "9"]
    assert ids("west wing room 218") == ["1", "9"]
    assert ids("wing 218") == ["3", "1", "9"] or set(ids("wing 218")) == {"1", "3", "9"}
    assert set(ids("resort 218")) == {"1", "3", "9"}
    assert set(ids("wing west 218")) == {"1", "9"}
    assert set(ids("218")) == {"1", "3", "4", "9"}
    assert "5" not in ids("218")
    assert ids("west 999") == []
    print("PASS: multi-term searches in any order, numeric token precision")

    assert ids("Gas analyzer") == ["6"]
    assert ids("GasAn") == ["6"]
    assert ids("gas an") == ["6"]
    assert ids("gasan") == ["6"]
    assert ids("rb st") == ["7"]
    assert ids("RB-ST") == ["7"]
    print("PASS: original full-name, shortName and partial matching preserved")

    full = ids("Health Resort west wing room 218 key")
    assert full[:2] == ["1", "9"]
    assert ids("something imaginary") == []
    assert normalize_search("Wést  Wíng") == "westwing"
    assert _search_words("W218") == ("w", "218")
    print("PASS: stable ranking, case/punctuation/accents and alphanumeric aliases")

    print("All multi-term item search tests passed!")


if __name__ == "__main__":
    main()
