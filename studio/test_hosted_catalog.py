"""Regression checks for the public research-only index."""

import unittest

from .hosted_catalog import search, summary


class HostedCatalogueTests(unittest.TestCase):
    def test_all_records_are_reachable_once(self):
        info = summary()
        self.assertEqual(info["count"], 15482)
        self.assertEqual(sum(group["n"] for group in info["groups"]), info["count"])
        ids = []
        for page in range((info["count"] + 17) // 18):
            items = search("", "", page, "", "rank", False)
            ids.extend(i["id"] for i in items)
        self.assertEqual(len(ids), info["count"])
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(all(uid.startswith("photo-") for uid in ids))

    def test_category_and_keyword(self):
        result = search("chair", "Kitchen", 0, "", "name", True)
        self.assertGreater(result["total"], 0)
        self.assertTrue(
            all(
                item["category"] == "Kitchen" and item["score"] == 1
                for item in result["items"]
            )
        )

    def test_nonempty_input_never_falls_back_to_browse(self):
        for term in ("house", "किचन", "??", "不匹配", "the"):
            with self.subTest(term=term):
                result = search(term, "", 0, "", "rank", True)
                self.assertLess(result["total"], summary()["count"])
        self.assertGreater(search("house", "", 0, "", "rank", True)["total"], 0)

    def test_synonyms_and_category_priority(self):
        for word, alias in (
            ("sofa", "couch"),
            ("kitchen", "किचन"),
            ("living room", "drawing room"),
            ("chair", "chairs"),
        ):
            self.assertEqual(
                search(word, "", 0, "", "rank", True),
                search(alias, "", 0, "", "rank", True),
            )
        self.assertEqual(
            search("living room", "", 0, "", "rank", False)[0]["category"], "Livingroom"
        )

    def test_filenames_and_partial_matches(self):
        item = search("", "", 0, "", "rank", False)[0]
        found = search(item["name"], "", 0, "", "rank", True)
        self.assertTrue(
            all(r["name"].casefold() == item["name"].casefold() for r in found["items"])
        )
        self.assertTrue(found["items"])
        self.assertTrue(
            search("kitchen nonexistentxyz", "", 0, "", "rank", True)["partial"]
        )
        self.assertFalse(search("kitchen", "", 0, "", "rank", True)["partial"])
