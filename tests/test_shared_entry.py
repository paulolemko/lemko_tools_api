from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


def load_script(stem):
    name = stem.replace("-", "_") + "_for_link_tests"
    path = Path(__file__).resolve().parents[1] / "scripts" / (stem + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class SharedEntry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lem = load_script("lem-search")
        cls.reverse = load_script("pl-lem-search")

    def lookup(self, query):
        conn = MagicMock(initial_marker=None)
        cursor = conn.cursor.return_value.__enter__.return_value
        rows = [
            {"base_form": "слово І і ІІ", "id": 3},
            {"base_form": "слово ІІ", "id": 2},
            {"base_form": "слово інше", "id": 4},
            {"base_form": "слово І", "id": 1},
        ]
        cursor.fetchall.return_value = rows

        def convert(row):
            return SimpleNamespace(term_id=row["id"], base_form=row["base_form"], order_index=None)

        with patch.object(self.lem.TermRecord, "from_row", side_effect=convert):
            terms = self.lem.fetch_terms_by_base_form(conn, query)
        cursor.execute.assert_called_once()
        root, prefix = cursor.execute.call_args.args[1]
        self.assertEqual(root.lower(), "слово")
        self.assertEqual(prefix.lower(), "слово %")
        return [term.term_id for term in terms]

    def test_complete_label_is_one_marker(self):
        for marker in ("І і ІІ", "I і II", "і і іі", "І  і  ІI"):
            with self.subTest(marker=marker):
                self.assertEqual(self.lem.split_roman_suffix("слово " + marker), ("слово", marker))
                self.assertIsNone(self.lem._roman_to_int(marker))

    def test_ordinary_head_and_numbered_senses(self):
        for text, expected in [("слово", ("слово", None)), ("слово І", ("слово", "І")),
                               ("слово III", ("слово", "III")), ("", ("", None)),
                               ("слово і мова", ("слово і мова", None))]:
            self.assertEqual(self.lem.split_roman_suffix(text), expected)
        self.assertEqual(self.lem._roman_to_int("IV"), 4)
        self.assertEqual(self.lem._roman_to_int("ІІ"), 2)

    def test_full_label_opens_only_shared_entry(self):
        for marker in ("І і ІІ", "I і II", "і і іі"):
            self.assertEqual(self.lookup("слово " + marker), [3])

    def test_previous_links_are_resolvable(self):
        for marker in ("І і", "I і", "і і"):
            self.assertEqual(self.lookup("слово " + marker), [3])

    def test_general_search_keeps_order(self):
        for text in ("слово", "Слово", "слово І", "слово ІІ"):
            self.assertEqual(self.lookup(text), [1, 2, 3])

    def test_reverse_links_keep_the_whole_joint_label(self):
        for marker in ("І і ІІ", "I і II", "і і іі"):
            word = "слово " + marker
            self.assertEqual(self.reverse._strip_roman_suffix(" " + word + " "), word)
            self.assertEqual(self.lookup(self.reverse._strip_roman_suffix(word)), [3])

    def test_ordinary_reverse_links_still_use_the_root(self):
        for word in ("слово І", "слово ІІ", "слово II", "слово III", " слово "):
            self.assertEqual(self.reverse._strip_roman_suffix(word), "слово")

    def test_do_not_collapse_ordinary_compounds(self):
        for word in ("частина і слово", "слово і частина", "від I до II"):
            root = self.lem.split_roman_suffix(word)[0]
            self.assertNotEqual(root, word.split()[0])
            self.assertIsNone(self.lem.JOINED_MARK.search(word))


if __name__ == "__main__":
    unittest.main()
