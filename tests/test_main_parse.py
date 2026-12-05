import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main


class RunParseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = os.path.join(self.tmp.name, "parsed.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_uses_cache_without_parsing_markdown(self):
        with open(self.cache, "w", encoding="utf-8") as f:
            json.dump([{"id": "A1"}], f)
        with mock.patch.object(main.config, "PARSED_ASSETS_FILE", self.cache), \
                mock.patch.object(main, "parse_md_file") as parse:
            assets = main.run_parse()
        self.assertEqual(assets, [{"id": "A1"}])
        parse.assert_not_called()

    def test_force_reparses_and_rewrites_cache(self):
        with open(self.cache, "w", encoding="utf-8") as f:
            json.dump([{"id": "OLD"}], f)
        with mock.patch.object(main.config, "PARSED_ASSETS_FILE", self.cache), \
                mock.patch.object(main, "parse_md_file", return_value=[{"id": "NEW"}]):
            assets = main.run_parse(force=True)
        self.assertEqual(assets, [{"id": "NEW"}])
        with open(self.cache, encoding="utf-8") as f:
            self.assertEqual(json.load(f), [{"id": "NEW"}])

    def test_missing_cache_triggers_parse(self):
        with mock.patch.object(main.config, "PARSED_ASSETS_FILE", self.cache), \
                mock.patch.object(main, "parse_md_file", return_value=[{"id": "B1"}]) as parse:
            assets = main.run_parse()
        self.assertEqual(assets, [{"id": "B1"}])
        parse.assert_called_once()
        self.assertTrue(os.path.exists(self.cache))


if __name__ == "__main__":
    unittest.main()
