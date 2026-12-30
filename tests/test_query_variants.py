"""Regression tests for the order of dictionary query variants."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


def load_search():
    path = Path(__file__).resolve().parents[1] / "scripts" / "pl-lem-search.py"
    spec = importlib.util.spec_from_file_location("pl_lem_search_for_tests", path)
    search = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = search
    spec.loader.exec_module(search)
    return search


class QueryOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.search = load_search()

    def test_exact_input_then_regular_plural_stem(self):
        for text, stem in [
            (" BODIES ", "bod"), ("companies", "compan"),
            ("Wild berries", "wild berr"), ("stories", "stor")
        ]:
            with self.subTest(text=text):
                self.assertEqual(self.search._generate_query_variants(text, "en"),
                                 [text.strip(), stem+"y", stem+"i", stem+"ie"])

    def test_both_iteration_orders_keep_the_same_fallback(self):
        for values in [
            ["cities", "citie", "citi", "city"],
            ["city", "citi", "citie", "cities"],
        ]:
            with patch.object(self.search, "_normalize_word", return_value=values):
                self.assertEqual(self.search._generate_query_variants("cities", "en"),
                                 ["cities", "city", "citi", "citie"])

    def test_ordinary_forms(self):
        for word, expected in [
            ("", []), (" house ", ["house"]), ("glass", ["glass"]),
            ("dogs", ["dogs", "dog"]), ("buses", ["buses", "buse", "bus"]),
            ("Paul's", ["Paul's", "paul", "paul'"])
        ]:
            with self.subTest(word=word):
                self.assertEqual(self.search._generate_query_variants(word, "en"), expected)

    def test_es_fallback_keeps_the_existing_order(self):
        for phrase, target in [
            ("houses", ["houses", "house", "hous"]),
            ("GLASSES", ["GLASSES", "glasse", "glass"]),
            (" evening classes ", ["evening classes", "evening classe", "evening class"]),
            ("ses", ["ses", "se"]),
            ("12ses", ["12ses", "12se"]),
        ]:
            with self.subTest(phrase=phrase):
                self.assertEqual(self.search._generate_query_variants(phrase, "en"), target)

    def test_preserves_polish_order_and_deduplication(self):
        for word in ("dom", "DOMU", "słownikami", "długie wyrażenie", "ludzi"):
            variants = self.search._generate_query_variants(word, "pl")
            self.assertEqual(variants[0], word)
            self.assertEqual({x.lower() for x in variants}, self.search._normalize_word(word, "pl"))
            self.assertEqual(len(variants), len({x.lower() for x in variants}))
            self.assertEqual(variants[1:], sorted(variants[1:], key=len))


if __name__ == "__main__":
    unittest.main()
