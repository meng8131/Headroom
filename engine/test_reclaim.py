"""Run with python3 -B -m unittest discover -s engine. No live processes."""
import contextlib
import io
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

import inspect_memory as engine


class ReclaimTests(unittest.TestCase):
    def setUp(self):
        config = json.loads(pathlib.Path(engine.__file__).with_name("signatures.json").read_text())
        self.findings = [dict(signature_id=s["id"], pids=[1, 987654], confidence="HIGH",
                              requires_user_confirmation=s["requires_user_confirmation"])
                         for s in config["signatures"]]
        self.assertEqual(len(self.findings), 10)
        self.assertTrue(all(f["requires_user_confirmation"] for f in self.findings))
        proc = dict(ppid=1, args="node vite", comm="node", footprint_mb=42, rss_mb=66, listen_ports=[8088])
        for name, result in dict(get_system_memory={}, load_registered_launch_agents=[],
                                 collect_processes=({987654: proc}, {}, 0), enrich_lsof_context=None,
                                 evaluate_signatures=(self.findings, []), load_history_summary={},
                                 inspect_fseventsd=None, summarize_top_trees=[], detect_cli_agent_sessions=[],
                                 audit_ecosystem_mcp_configs={}, build_ai_ecosystem_telemetry={}).items():
            self.enterContext(patch.object(engine, name, return_value=result))
        for obj, name in [(engine.os, "kill"), (engine, "mutate_ecosystem_mcp_config"),
                          (engine.subprocess, "check_output"), (pathlib.Path, "write_text")]:
            self.enterContext(patch.object(obj, name, side_effect=AssertionError(name)))

    def invoke(self, *args):
        with patch.object(sys, "argv", ["inspect", "--json", *args]), contextlib.redirect_stdout(io.StringIO()) as out:
            engine.main()
            return json.loads(out.getvalue())["reclaim_result"]

    def test_signatures_do_not_authorize(self):
        self.findings.append(dict(signature_id="UNKNOWN", pids=[987654]))
        for sig in ["ALL", "sig-001,SIG-002"] + [f["signature_id"] for f in self.findings]:
            with self.subTest(sig=sig):
                r = self.invoke("--reclaim-sigs", sig)
                self.assertEqual(r["status"], "confirmation_required")
                self.assertEqual(r["approved_pids"], [])
                self.assertNotIn("ledger_event", r)
        self.assertEqual(self.invoke("--reclaim-sigs", "missing")["status"], "noop")

    def test_dry_run_deduplicates_and_protects(self):
        for args in [("--reclaim-sigs", "ALL"), ("--reclaim-pids", "1,987654")]:
            r = self.invoke(*args, "--dry-run")
            self.assertEqual(r["approved_pids"], [987654])
            self.assertEqual(r["estimated_footprint_mb"], 42)
            self.assertEqual(r["refused"][0]["pid"], 1)

    def test_mixed_actions_stop_before_mutation(self):
        for args in [("--reclaim-sigs", "ALL", "--reclaim-pids", "987654"),
                     ("--dry-run", "--disable-mcp", "all:test"), ("--dry-run", "--enable-mcp", "all:test")]:
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                self.invoke(*args)
            self.assertEqual(error.exception.code, 2)
