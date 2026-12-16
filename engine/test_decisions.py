"""Synthetic samples only. No process signals, live configuration or user ledger."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import inspect_memory as engine


def proc(parent, mb, args="node"):
    return dict(ppid=parent, args=args, comm=args, footprint_mb=mb, rss_mb=mb, listen_ports=[])


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "events.json"
        self.before = {1: proc(0, 0), 10001: proc(1, 1000), 10002: proc(10001, 1000),
                       10003: proc(1, 800), 10004: proc(10003, 20)}
        self.after = {1: proc(0, 0), 10001: proc(1, 1800), 10003: proc(1, 0), 10004: proc(10003, 20)}
        self.enterContext(patch.object(os, "getpid", return_value=10003))
        self.enterContext(patch.object(engine.time, "sleep"))
        self.kill = self.enterContext(patch.object(os, "kill"))
        self.ps = self.enterContext(patch.object(engine.subprocess, "check_output", return_value="node"))

    def run_case(self, ids=(10002,)):
        with patch.object(engine, "collect_processes", return_value=(self.after, {10003:[10004]}, 3)):
            return engine.execute_programmatic_reclaim(ids, [], self.before, {10001:[10002],10003:[10004]}, [], self.path)

    def test_ghost_batch_scope_and_missing(self):
        config = {"env_ghost_markers": [{"agent":"A","markers":["TEST_AGENT="]}]}
        self.ps.side_effect = ["  1 cmd TEST_AGENT=yes\n2 cmd\n99 TEST_AGENT=no", OSError()]
        self.assertEqual(engine.ghost_origins(list(range(1,66)),config), {1:"A"})
        self.assertEqual(self.ps.call_count,2)

    def test_host_change_not_original_or_skipped(self):
        self.ps.side_effect = ["different", "node"]
        r = self.run_case([10002,10004])
        self.assertEqual(r["status"], "partial")
        self.assertEqual(r["host_delta_mb"], 200)
        self.assertEqual(r["terminated_original_mb"], 1000)
        self.assertEqual(r["skipped_pids"], [10004])
        self.kill.assert_called_once()

    def test_increase_and_history(self):
        self.path.write_text('{"events":[{"reclaimed_footprint_mb":500}]}')
        self.after[10001]["footprint_mb"] = 2100
        self.assertEqual(self.run_case()["host_delta_mb"], -100)
        stats = engine.load_history_summary(self.path, 10)
        self.assertEqual((stats["legacy_events"], stats["lifetime_footprint_mb"]), (1,0))
        self.assertEqual(stats["recent_events"][0]["host_delta_mb"], -100)

    def test_missing_root_or_incomplete_snapshot(self):
        del self.after[10001]
        self.assertIsNone(self.run_case()["host_delta_mb"])
        self.assertEqual(engine.load_history_summary(self.path,10)["unknown_events"], 1)
        self.after.clear()
        self.assertEqual(self.run_case()["status"], "verification_unknown")
        self.assertEqual(len(json.loads(self.path.read_text())["events"]),1)

    def test_surviving_and_migrated_children(self):
        self.after[10002] = proc(1,1000)
        self.assertEqual(self.run_case()["status"],"not_terminated")
        self.assertFalse(self.path.exists())
        self.assertIsNone(self.run_case([10001])["host_delta_mb"])

    def test_invalid_history_preserved(self):
        self.path.write_text("{")
        self.assertEqual(self.run_case()["ledger_status"], "write_failed")
        self.assertEqual(self.path.read_text(), "{")
        self.assertTrue(engine.load_history_summary(self.path,10)["history_unavailable"])

    def test_unknown_and_zero(self):
        self.assertEqual(engine.compute_adaptive_strategy({})["mode"], "UNKNOWN")
        self.assertNotEqual(engine.compute_adaptive_strategy({"free_percentage":0})["mode"], "UNKNOWN")
        self.before[10002]["footprint_known"] = False
        findings = [{"pids":[10002,10002]}]
        engine.enrich_findings(findings,self.before)
        ctx = findings[0]["instance_context"]
        self.assertEqual(len(ctx),1)
        self.assertIsNone(ctx[0]["directory"])
        self.assertIsNone(ctx[0]["footprint_mb"])

    def test_rank_before_truncation(self):
        processes = {i:proc(1,i,f"/Applications/App{i}.app/Contents/MacOS/App") for i in range(2,15)}
        processes[20] = proc(1,20,processes[14]["args"])
        processes[21] = proc(20,4)
        sig = {"host_bundle_aliases":{"/Applications/App2.app":{"role":"ai_ide"}}}
        with patch.object(engine,"read_bundle_info",return_value={}):
            result = engine.application_usage(processes,{1:list(processes)[:-1],20:[21]},sig)
        self.assertEqual(len(result["top"]),10)
        self.assertEqual(result["top"][0]["footprint_mb"],38)
        self.assertEqual(result["ai"][0]["footprint_mb"],2)

    def test_ports_still_listening_are_not_counted(self):
        self.before[10002]["listen_ports"] = ["*:8088", "*:8089"]
        self.ps.side_effect = ["node", "p57\nn127.0.0.1:8088\n"]
        self.assertEqual(self.run_case()["ports_freed"], ["*:8089"])

    def test_reviewed_service_is_indivisible(self):
        for pid, p in self.before.items():
            p.update(birth=pid, footprint_known=True, etime="01:30")
        children = {10001:[10002], 10003:[10004]}
        f = dict(signature_id="SIG-001", requires_user_confirmation=True,
                 pids=[10001,10002,10004], instances=[
                     dict(unit_root_pid=10001,subtree_pids=[10001,10002]),
                     dict(unit_root_pid=10004,subtree_pids=[10004])])
        engine.attach_decisions([f], self.before, children, [])
        token = f["decision"]
        self.assertTrue(token)
        self.assertEqual(engine.resolve_decision([f],token+":10001"),[10001,10002])
        for csv in ["10002", "10001,10001", "10001,10003", "", "10001,"]:
            self.assertEqual(engine.resolve_decision([f],token+":"+csv),[])
        self.before[10002]["birth"] += 1
        engine.attach_decisions([f],self.before,children,[])
        self.assertEqual(engine.resolve_decision([f],token+":10001"),[])
        self.before[10002]["managed"] = True
        engine.attach_decisions([f],self.before,children,[])
        self.assertTrue(f["units"][0]["blocked"])
        children[10001].append(10004)
        engine.attach_decisions([f],self.before,children,[])
        self.assertFalse(f["decision"])

    def test_reviewed_batch_refuses_reused_pid(self):
        for pid,p in self.before.items():
            p["birth"]=pid
        with patch.object(engine,"process_sample",return_value=(1,10001)):
            result=engine.execute_programmatic_reclaim([10001,10002],[],self.before,{},[],self.path,reviewed=True)
        self.assertEqual(result["status"],"identity_changed")
        self.kill.assert_not_called()

    def test_batched_context_keeps_partial_rows_in_scope(self):
        import subprocess
        processes = {i: proc(1,10) for i in range(100,350)}
        def query(cmd, **kwargs):
            if "cwd" in cmd:
                raise subprocess.CalledProcessError(1, cmd, output="p100\nn/tmp/test\np999\nn/tmp/other")
            return "p349\nn*:8080\nn*:8080\np999\nn*:42"
        self.ps.side_effect = query
        engine.enrich_lsof_context(processes)
        self.assertEqual(self.ps.call_count,2)
        self.assertEqual(processes[100]["cwd"],"/tmp/test")
        self.assertEqual(processes[349]["listen_ports"],["*:8080"])
        self.assertNotIn(999, processes)

    def test_memory_categories_preserve_zero_and_unknown(self):
        vm = ("page size of 16384 bytes\nPages wired down: 65536.\n"
              "Pages occupied by compressor: 0.\nAnonymous pages: 196608.\n"
              "Pages purgeable: 65536.\nFile-backed pages: 0.")
        for sample, expected in [
            (vm, {"wired_compressed_gb":1, "cache_gb":1, "used_gb":3}),
            (vm.replace("Anonymous pages","Unknown"), {"wired_compressed_gb":1,"cache_gb":1}),
            ("", {}),
        ]:
            self.ps.side_effect = ["1","68719476736",sample,""]
            self.assertEqual(engine.get_system_memory()["breakdown"], expected)
