import asyncio
import os
import sqlite3
import unittest
from unittest.mock import patch
import investigate as app
import signals_server as server


class Tests(unittest.TestCase):
    @patch.dict(os.environ, {"SIGNALS": "demo", "OLLAMA_URL": ""})
    def test_graph_with_real_mcp_subprocess(self):
        result = asyncio.run(app.workflow().ainvoke({"incident": "abc"}))
        self.assertEqual(result["runbook"]["id"], "RB-01")
        self.assertEqual(result["status"], "pending")
        self.assertEqual(result["metrics"]["ratio"], 0.18)

    def test_signal_combinations(self):
        for rate, deploys, expected in [(0.04, 1, "RB-03"), (0.05, 0, "RB-02")]:
            state = {"metrics": {"ratio": rate}, "events": {"deploys": deploys}}
            self.assertEqual(app.retrieve(state)["runbook"]["id"], expected)

    def test_single_review(self):
        with sqlite3.connect(":memory:") as db:
            app.store(db, {"incident": "abc"})
            self.assertEqual(app.read(db, "abc", "approved")["status"], "approved")
            with self.assertRaises(ValueError):
                app.read(db, "abc", "rejected")

    @patch.dict(os.environ, {"SIGNALS": "live", "PROMETHEUS_URL": "http://fixture"})
    @patch("signals_server.httpx.get")
    def test_bad_data_is_not_healthy(self, fetch):
        for rows in ([], [{"value": [1, "NaN"]}]):
            fetch.return_value.json.return_value = {"data": {"result": rows}}
            with self.assertRaises(ValueError):
                server.error_rate()

    @patch.dict(os.environ, {"OLLAMA_URL": "http://fixture"})
    @patch("investigate.httpx.post")
    def test_model_path(self, post):
        post.return_value.json.return_value = {"response": "Check rollout"}
        result = app.analyze({"metrics": {}, "events": {}, "runbook": {"id": "RB-01"}})
        self.assertEqual(result["hypothesis"], "Check rollout")
