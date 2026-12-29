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
        self.assertTrue(all(item["category"] == "Kitchen" and item["score"] == 1 for item in result["items"]))
