import json
import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException

from . import preview_links as links


class LinkTests(unittest.TestCase):
    def setUp(self):
        links._cache.clear()
        links._resume = 0
        self.addCleanup(links._cache.clear)
        self.addCleanup(setattr, links, "_resume", 0)

    @patch.object(links.requests, "get")
    def test_only_matching_source_rows_cached(self, get):
        response = Mock(status_code=200)
        response.json.return_value = {
            "rows": [
                {"row_idx": i, "row": {"file_name": name, "image": {"src": src}}}
                for i, name, src in [
                    (
                        0,
                        links.names()[0],
                        "https://datasets-server.huggingface.co/example",
                    ),
                    (1, "wrong", "https://datasets-server.huggingface.co/example"),
                    (2, links.names()[2], "https://example.org/other"),
                ]
            ]
        }
        get.return_value = response
        for _ in range(2):
            self.assertEqual(list(json.loads(links.resolve(0).body)), ["0"])
        get.assert_called_once()

    @patch.object(links.requests, "get")
    def test_backoff_across_pages(self, get):
        get.return_value = Mock(status_code=429, headers={"Retry-After": "30"})
        for block in [0, 1]:
            with self.assertRaises(HTTPException) as error:
                links.resolve(block)
            self.assertEqual(error.exception.status_code, 503)
        get.assert_called_once()
