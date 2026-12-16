import contextlib
import io
import json
import secrets
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "files"))
import agent


class AgentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.settings = {"url": "https://example.invalid/report", "token": secrets.token_hex(32),
                         "host": "test", "revision": "a" * 64, "plan": {"input": "local"}}
        (root / "settings.json").write_text(json.dumps(self.settings))
        (root / "probe.py").write_text("def probe(plan): return {'ok': plan['input'] == 'local'}")
        for target, attr, value in [(agent, "ROOT", root), (sys, "argv", ["agent"])]:
            p = patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)

    @patch.object(agent, "HTTPSConnection")
    def test_only_results_sent_and_redirect_not_followed(self, connection):
        conn = connection.return_value
        conn.getresponse.return_value.status = 307
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit):
            agent.main()
        conn.request.assert_called_once()
        method, path, body, headers = conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/report"))
        self.assertEqual(headers["Authorization"], "Bearer " + self.settings["token"])
        self.assertEqual(json.loads(body)["facts"], {"ok": True})
        self.assertNotIn("plan", json.loads(body))
        self.assertNotIn(self.settings["token"], body.decode() + stderr.getvalue())
        conn.close.assert_called_once()
        self.assertIsNone(connection.call_args.kwargs.get("source_address"))

    @patch.object(agent, "HTTPSConnection")
    def test_bind_failure_never_retries_via_default_route(self, connection):
        connection.return_value.request.side_effect = OSError("bind failed")
        with self.assertRaises(OSError):
            agent.send({**self.settings, "source_ip": "127.0.0.1"}, b"{}")
        connection.assert_called_once_with("example.invalid", None, timeout=15,
                                           source_address=("127.0.0.1", 0))
        connection.return_value.close.assert_called_once()

    @patch.object(agent, "HTTPSConnection")
    def test_dry_run_never_executes_probe_or_connects(self, connection):
        sys.argv.append("--dry-run")
        with patch.object(agent.runpy, "run_path") as probe, contextlib.redirect_stdout(io.StringIO()):
            agent.main()
        probe.assert_not_called()
        connection.assert_not_called()

    @patch.object(agent, "HTTPSConnection")
    def test_invalid_transport_and_size(self, connection):
        with self.assertRaises(ValueError):
            agent.send({**self.settings, "url": "http://example.invalid/"}, b"{}")
        with self.assertRaises(ValueError):
            agent.send(self.settings, b"x" * 65537)
        connection.assert_not_called()
