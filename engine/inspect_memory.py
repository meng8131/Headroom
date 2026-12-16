#!/usr/bin/env python3
"""
Mac Memory Guardian v1.1 — Context-Aware Process & Ecosystem Memory Governance
Supports:
- Machine profiling & 3-tier adaptive strategy (RELAXED_PRECISION / BALANCED_GOVERNANCE / AGGRESSIVE_RESCUE)
- GUI & CLI Agent host compatibility (ChatGPT/Codex, Claude Code CLI, Claude Desktop, Cursor, VS Code, Windsurf, OpenCode, Zed, BrowserOS, OrbStack)
- Cross-tool MCP configuration audit (stdio vs remote HTTP across Codex, Claude Code, Cursor, Claude Desktop, Windsurf)
- Confidence grading (HIGH vs UNCERTAIN_CONTEXT) with explicit user confirmation prompts
"""

from __future__ import annotations
import argparse
import collections
from concurrent.futures import ThreadPoolExecutor
import ctypes
import datetime
import glob
import hashlib
import json
import os
import pathlib
import plistlib
import re
import signal
import subprocess
import time
import tempfile
import fcntl
import tomllib
from typing import Any, Dict, List, Optional, Set, Tuple


class _RusageInfoV4(ctypes.Structure):
    _fields_ = [
        ("ri_uuid", ctypes.c_uint8 * 16),
        ("ri_user_time", ctypes.c_uint64),
        ("ri_system_time", ctypes.c_uint64),
        ("ri_pkg_idle_wkups", ctypes.c_uint64),
        ("ri_interrupt_wkups", ctypes.c_uint64),
        ("ri_pageins", ctypes.c_uint64),
        ("ri_wired_size", ctypes.c_uint64),
        ("ri_resident_size", ctypes.c_uint64),
        ("ri_phys_footprint", ctypes.c_uint64),
        ("ri_proc_start_abstime", ctypes.c_uint64),
        ("pad", ctypes.c_uint64 * 35),
    ]


_LIBPROC = None
try:
    _LIBPROC = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
except Exception:
    _LIBPROC = None


def process_sample(pid):
    """Use a single kernel snapshot for process birth and physical footprint."""
    info = _RusageInfoV4()
    if _LIBPROC is not None and _LIBPROC.proc_pid_rusage(pid, 4, ctypes.byref(info)) == 0:
        return round(info.ri_phys_footprint / (1024.0 * 1024.0), 1), info.ri_proc_start_abstime
    return None, None


def parse_etime_seconds(etime: str) -> int:
    etime = etime.strip()
    days = 0
    if "-" in etime:
        d_part, etime = etime.split("-", 1)
        try:
            days = int(d_part)
        except ValueError:
            days = 0
    parts = [int(p) for p in etime.split(":") if p.isdigit()]
    if len(parts) == 3:
        h, m, s = parts
    elif len(parts) == 2:
        h, m, s = 0, parts[0], parts[1]
    elif len(parts) == 1:
        h, m, s = 0, 0, parts[0]
    else:
        h, m, s = 0, 0, 0
    return days * 86400 + h * 3600 + m * 60 + s


def parse_top_mem_mb(mem_str: str) -> float:
    s = mem_str.strip().rstrip("+-")
    if not s:
        return 0.0
    unit = s[-1].upper()
    try:
        if unit == "G":
            return float(s[:-1]) * 1024.0
        if unit == "M":
            return float(s[:-1])
        if unit == "K":
            return float(s[:-1]) / 1024.0
        if unit == "B":
            return float(s[:-1]) / (1024.0 * 1024.0)
        return float(s) / (1024.0 * 1024.0)
    except ValueError:
        return 0.0


def get_system_memory() -> Dict[str, Any]:
    try:
        pressure = subprocess.check_output(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
                                           text=True, stderr=subprocess.DEVNULL, timeout=1).strip()
    except (OSError, subprocess.SubprocessError):
        pressure = None
    total_gb = 0.0
    free_pct: Optional[int] = None
    compressed_mb = 0.0
    app_mem_gb = 0.0
    wired_gb = 0.0
    cached_gb = 0.0
    reported_used_gb = 0.0
    breakdown = {}
    try:
        raw = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip()
        total_gb = round(int(raw) / (1024 ** 3), 1)
    except Exception:
        pass
    try:
        vm = subprocess.check_output(["vm_stat"], text=True, stderr=subprocess.DEVNULL)
        vals: Dict[str, int] = {}
        for line in vm.splitlines():
            m = re.match(r"^(.+?):\s+(\d+)\.", line)
            if m:
                vals[m.group(1).strip()] = int(m.group(2))
        page_size = re.search(r"page size of (\d+) bytes", vm)
        ps = int(page_size.group(1)) if page_size else os.sysconf("SC_PAGE_SIZE")
        # Preserve incomplete samples separately from legacy CLI numeric defaults.
        if ps > 0:
            if {"Pages wired down", "Pages occupied by compressor"} <= vals.keys():
                breakdown["wired_compressed_gb"] = (vals["Pages wired down"] + vals["Pages occupied by compressor"]) * ps / 2**30
            if {"File-backed pages", "Pages purgeable"} <= vals.keys():
                breakdown["cache_gb"] = (vals["File-backed pages"] + vals["Pages purgeable"]) * ps / 2**30
            if ("wired_compressed_gb" in breakdown and {"Anonymous pages", "Pages purgeable"} <= vals.keys()
                    and vals["Anonymous pages"] >= vals["Pages purgeable"]):
                breakdown["used_gb"] = (vals["Anonymous pages"] - vals["Pages purgeable"]) * ps / 2**30 + breakdown["wired_compressed_gb"]
        anon = vals.get("Anonymous pages", 0) * ps / (1024 ** 3)
        purge = vals.get("Pages purgeable", 0) * ps / (1024 ** 3)
        wired = vals.get("Pages wired down", 0) * ps / (1024 ** 3)
        comp = vals.get("Pages occupied by compressor", 0) * ps / (1024 ** 3)
        file_backed = vals.get("File-backed pages", 0) * ps / (1024 ** 3)
        app_mem_gb = round(max(0.0, anon - purge), 2)
        wired_gb = round(wired, 2)
        cached_gb = round(file_backed + purge, 2)
        compressed_mb = round(comp * 1024.0, 1)
        reported_used_gb = round(app_mem_gb + wired + comp, 2)
    except Exception:
        pass
    try:
        mp = subprocess.check_output(["memory_pressure"], timeout=4, text=True, stderr=subprocess.DEVNULL)
        m_free = re.search(r"System-wide memory free percentage:\s*(\d+)%", mp)
        if m_free:
            free_pct = int(m_free.group(1))
    except Exception:
        pass
    return {
        "total_ram_gb": total_gb,
        "breakdown": breakdown,
        "reported_used_gb": reported_used_gb,
        "app_memory_gb": app_mem_gb,
        "wired_gb": wired_gb,
        "cached_files_gb": cached_gb,
        "free_percentage": free_pct,
        "pressure": {"1": "normal", "2": "warning", "4": "critical"}.get(pressure, "unknown"),
        "compressed_mb": compressed_mb,
    }


def compute_adaptive_strategy(sys_mem: Dict[str, Any]) -> Dict[str, Any]:
    """Determine inspection & optimization strategy based on actual machine RAM and live pressure."""
    ram_gb = sys_mem.get("total_ram_gb") or 16.0
    free_pct = sys_mem.get("free_percentage")
    if free_pct is None:
        return {"mode": "UNKNOWN", "label": "压力数据不可用",
                "reason": "无法取得系统空闲比例。", "policy": "仅作保守检查，不推断系统健康。",
                "idle_multiplier": 1.0, "gpu_creep_threshold_mb": 1000.0}

    if free_pct >= 75 and ram_gb >= 64:
        return {
            "mode": "RELAXED_PRECISION",
            "label": "充裕精准模式 (Zero-Disruption Precision Mode)",
            "reason": f"本机配备 {ram_gb} GB 大内存且当前系统空闲率高达 {free_pct}%，无内存交换压力。",
            "policy": "优先保障开发连续性，仅清理高置信度冗余（同目录双端口冲突、已结束的自动化测试残留、重复派生的 MCP 及多日累积的异常 GPU 纹理缓存），不主动关停单实例开发栈或正常浏览器标签。",
            "idle_multiplier": 1.0,
            "gpu_creep_threshold_mb": 1000.0,
        }
    elif free_pct >= 40:
        return {
            "mode": "BALANCED_GOVERNANCE",
            "label": "均衡治理模式 (Balanced Governance Mode)",
            "reason": f"本机内存 {ram_gb} GB，当前系统空闲率 {free_pct}%，处于日常工作负载水位。",
            "policy": "清理所有重复开发服务、测试残留与冗余 MCP，并对静默超过 45 分钟的单实例后台服务、超过 800 MB 的长周期 GPU 缓存膨胀提出确认建议。",
            "idle_multiplier": 0.75,
            "gpu_creep_threshold_mb": 800.0,
        }
    else:
        return {
            "mode": "AGGRESSIVE_RESCUE",
            "label": "高压施救模式 (Aggressive Rescue Mode)",
            "reason": f"当前系统空闲率仅 {free_pct}%（压缩内存 {sys_mem.get('compressed_mb')} MB），面临明显内存交换与卡顿风险。",
            "policy": "收紧闲置阈值至 20 分钟，全面排查后台开发服务、孤儿工具链、长周期 GPU 进程及高占用 IDE/浏览器扩展进程，优先释放大块物理内存。",
            "idle_multiplier": 0.35,
            "gpu_creep_threshold_mb": 500.0,
        }


def audit_ecosystem_mcp_configs(sig_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Inspect mainstream AI tools' MCP configs to distinguish local stdio spawns vs remote URL MCPs."""
    results: List[Dict[str, Any]] = []
    registry = sig_data.get("mcp_config_registry", [])
    for item in registry:
        tool = item["tool"]
        raw_path = item["path"]
        fmt = item["format"]
        p = pathlib.Path(os.path.expanduser(raw_path))
        if not p.exists():
            continue
        enabled_stdio: List[str] = []
        disabled_stdio: List[str] = []
        remote_http: List[str] = []
        try:
            if fmt == "toml_codex":
                data = tomllib.loads(p.read_text(encoding="utf-8"))
                for k, v in data.get("mcp_servers", {}).items():
                    if not isinstance(v, dict):
                        continue
                    en = v.get("enabled", True)
                    if v.get("url"):
                        if en:
                            remote_http.append(k)
                    elif v.get("command"):
                        if en:
                            enabled_stdio.append(k)
                        else:
                            disabled_stdio.append(k)
            elif fmt == "json_mcp_servers":
                data = json.loads(p.read_text(encoding="utf-8"))
                servers = data.get("mcpServers", {})
                if isinstance(servers, dict):
                    for k, v in servers.items():
                        if not isinstance(v, dict):
                            continue
                        en = not v.get("disabled", False) and v.get("enabled", True)
                        if v.get("url") or v.get("type") in ("sse", "http", "streamable-http"):
                            if en:
                                remote_http.append(k)
                        elif v.get("command"):
                            if en:
                                enabled_stdio.append(k)
                            else:
                                disabled_stdio.append(k)
                dis_servers = data.get("_disabled_mcpServers", {})
                if isinstance(dis_servers, dict):
                    for k in dis_servers.keys():
                        if k not in disabled_stdio and k not in enabled_stdio:
                            disabled_stdio.append(k)
            results.append(
                {
                    "tool": tool,
                    "config_path": raw_path,
                    "enabled_stdio_mcps": enabled_stdio,
                    "disabled_stdio_mcps": disabled_stdio,
                    "remote_url_mcps": remote_http,
                    "bloat_risk": "HIGH" if len(enabled_stdio) >= 3 else ("MEDIUM" if len(enabled_stdio) >= 1 else "LOW"),
                }
            )
        except Exception:
            continue
    return results


def load_registered_launch_agents() -> List[Dict[str, Any]]:
    agents: List[Dict[str, Any]] = []
    search_dirs = [
        os.path.expanduser("~/Library/LaunchAgents"),
        "/Library/LaunchAgents",
    ]
    for d in search_dirs:
        if not os.path.isdir(d):
            continue
        for path in sorted(glob.glob(os.path.join(d, "*.plist"))):
            try:
                with open(path, "rb") as f:
                    pl = plistlib.load(f)
                label = str(pl.get("Label") or os.path.basename(path))
                prog = pl.get("Program")
                prog_args = pl.get("ProgramArguments") or ([] if not prog else [prog])
                tokens = [str(x) for x in prog_args if str(x).strip()]
                wd = pl.get("WorkingDirectory")
                agents.append(
                    {
                        "label": label,
                        "plist_path": path,
                        "tokens": tokens,
                        "working_directory": wd,
                    }
                )
            except Exception:
                continue
    return agents


def match_launch_agent(args: str, cwd: Optional[str], launch_agents: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    for ag in launch_agents:
        tokens = ag["tokens"]
        if not tokens:
            continue
        significant = [
            t for t in tokens
            if len(t) > 4 and not t.endswith(("/node", "/python", "/python3", "/bash", "/sh", "/zsh"))
        ]
        if significant and all(s in args for s in significant[:2]):
            return ag
        if ag["working_directory"] and cwd and os.path.normpath(ag["working_directory"]) == os.path.normpath(cwd):
            return ag
    return None


def extract_app_bundle(args: str) -> Optional[str]:
    m = re.search(r"(/Applications/[^/]+\.app|/System/Applications/[^/]+\.app)", args)
    return m.group(1) if m else None


def read_bundle_info(app_path: str) -> Dict[str, str]:
    plist_path = os.path.join(app_path, "Contents", "Info.plist")
    if not os.path.exists(plist_path):
        return {}
    try:
        with open(plist_path, "rb") as f:
            pl = plistlib.load(f)
        return {
            "bundle_name": str(pl.get("CFBundleName") or pl.get("CFBundleDisplayName") or ""),
            "bundle_id": str(pl.get("CFBundleIdentifier") or ""),
            "version": str(pl.get("CFBundleShortVersionString") or ""),
            "build": str(pl.get("CFBundleVersion") or ""),
        }
    except Exception:
        return {}


def collect_processes(fast_only: bool = False) -> Tuple[Dict[int, Dict[str, Any]], Dict[int, List[int]], int]:
    ps_out = subprocess.check_output(
        ["ps", "-axo", "pid,ppid,rss,%cpu,etime,args"], text=True
    ).splitlines()[1:]
    procs: Dict[int, Dict[str, Any]] = {}
    children: Dict[int, List[int]] = collections.defaultdict(list)
    libproc_hits = 0
    missing_fp_pids: Set[int] = set()

    for line in ps_out:
        parts = line.strip().split(None, 5)
        if len(parts) < 6:
            continue
        try:
            pid = int(parts[0])
            ppid = int(parts[1])
            rss_kb = int(parts[2])
            cpu = float(parts[3])
        except ValueError:
            continue
        etime, args = parts[4], parts[5]
        comm = args.split(" --")[0].split()[0] if args else ""
        fp_mb, birth = process_sample(pid)
        footprint_known = fp_mb is not None
        if footprint_known:
            libproc_hits += 1
        else:
            fp_mb = 0.0
            if rss_kb >= 10240 or "fseventsd" in args or "WindowServer" in args:
                missing_fp_pids.add(pid)

        procs[pid] = {
            "pid": pid,
            "ppid": ppid,
            "rss_mb": round(rss_kb / 1024.0, 1),
            "footprint_mb": fp_mb,
            "footprint_known": footprint_known,
            "birth": birth,
            "cpu": cpu,
            "etime": etime,
            "elapsed_sec": parse_etime_seconds(etime),
            "comm": comm,
            "args": args,
            "cwd": None,
            "listen_ports": [],
        }
        children[ppid].append(pid)

    if not fast_only and missing_fp_pids:
        try:
            top_out = subprocess.check_output(
                ["top", "-l", "1", "-stats", "pid,mem"], text=True, stderr=subprocess.DEVNULL
            ).splitlines()
            for line in top_out:
                parts = line.strip().split()
                if len(parts) == 2 and parts[0].isdigit():
                    pid = int(parts[0])
                    if pid in missing_fp_pids and pid in procs:
                        procs[pid]["footprint_mb"] = round(parse_top_mem_mb(parts[1]), 1)
        except Exception:
            pass

    return procs, children, libproc_hits


def ghost_origins(pids, sig_data):
    """Read a bounded batch at a time. Retain only the first matching label per PID."""
    markers = sig_data.get("env_ghost_markers", [])
    origins = {}
    if not markers:
        return origins
    for start in range(0, len(pids), 64):
        batch = pids[start:start + 64]
        try:
            rows = subprocess.check_output(
                ["ps", "eww", "-p", ",".join(map(str, batch)), "-o", "pid=,command="],
                text=True, errors="replace", stderr=subprocess.DEVNULL, timeout=2,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        for row in rows.split("\n"):
            fields = row.split(None, 1)
            if len(fields) != 2 or not fields[0].isascii() or not fields[0].isdigit() or len(fields[0]) > 10:
                continue
            pid = int(fields[0])
            if pid not in batch:
                continue
            for item in markers:
                if any(m in fields[1] for m in item.get("markers", [])):
                    origins[pid] = str(item["agent"])
                    break
    return origins


def detect_ghost_agent_from_env(pid: int, sig_data: Dict[str, Any]) -> Optional[str]:
    return ghost_origins([pid], sig_data).get(pid)


def inspect_fseventsd(procs: Dict[int, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Leftovers technique: monitor macOS fseventsd file-event daemon for multi-GB leaks."""
    for pid, p in procs.items():
        if p["comm"].endswith("fseventsd") or "/fseventsd" in p["args"]:
            fp = p["footprint_mb"] or p["rss_mb"]
            status = "HEALTHY" if (fp < 200.0 and p["cpu"] < 20.0) else "BLOATED"
            return {
                "pid": pid,
                "footprint_mb": fp,
                "rss_mb": p["rss_mb"],
                "cpu": p["cpu"],
                "etime": p["etime"],
                "status": status,
            }
    return None


def get_subtree_pids(root_pid: int, children: Dict[int, List[int]], procs: Dict[int, Dict[str, Any]]) -> List[int]:
    res = []
    stack = [root_pid]
    visited = set()
    while stack:
        cur = stack.pop()
        if cur in visited or cur not in procs:
            continue
        visited.add(cur)
        res.append(cur)
        for c in children.get(cur, []):
            stack.append(c)
    return res


def find_root_ancestor(pid: int, procs: Dict[int, Dict[str, Any]]) -> int:
    cur = pid
    visited = set()
    while cur in procs and cur not in visited:
        visited.add(cur)
        ppid = procs[cur]["ppid"]
        if ppid <= 1 or ppid not in procs:
            return cur
        cur = ppid
    return pid


def detect_cli_agent_sessions(
    procs: Dict[int, Dict[str, Any]],
    children: Dict[int, List[int]],
    sig_data: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Detect CLI Agent sessions (Claude Code CLI, Codex CLI, OpenCode CLI) inside terminals or IDEs."""
    patterns = sig_data.get("cli_agent_patterns", [])
    sessions: List[Dict[str, Any]] = []
    for pid, p in procs.items():
        args = p["args"]
        for pat in patterns:
            if re.search(pat["match_regex"], args):
                if pat.get("exclude_regex") and re.search(pat["exclude_regex"], args):
                    continue
                sub_pids = get_subtree_pids(pid, children, procs)
                root_anc = find_root_ancestor(pid, procs)
                sessions.append(
                    {
                        "agent_type": pat["name"],
                        "session_pid": pid,
                        "parent_pid": p["ppid"],
                        "root_host": procs[root_anc]["args"][:90] if root_anc in procs else "launchd",
                        "cwd": p["cwd"] or "unknown",
                        "etime": p["etime"],
                        "subtree_procs": len(sub_pids),
                        "footprint_mb": round(sum(procs[x]["footprint_mb"] for x in sub_pids), 1),
                        "rss_mb": round(sum(procs[x]["rss_mb"] for x in sub_pids), 1),
                        "args": args[:110],
                    }
                )
    return sessions


def enrich_lsof_context(procs: Dict[int, Dict[str, Any]]) -> None:
    candidate_pids: List[int] = []
    interest_re = re.compile(
        r"(node|python|vite|next|pnpm|npm|yarn|uvx|uv |playwright|mcp|esbuild|uvicorn|flask|gunicorn|java|go |ruby|cargo|claude|codex|opencode)",
        re.IGNORECASE,
    )
    for pid, p in procs.items():
        if interest_re.search(p["args"]) or (p["ppid"] == 1 and p["footprint_mb"] >= 20):
            candidate_pids.append(pid)

    if not candidate_pids:
        return

    def query(options):
        try:
            return subprocess.check_output(
                ["lsof", "-Pan", "-p", chunk, "-a", *options, "-Fn"],
                timeout=3, text=True, errors="replace", stderr=subprocess.DEVNULL,
            ).splitlines()
        except subprocess.CalledProcessError as error:
            # A disappearing process can produce exit 1 with valid rows for other PIDs.
            return (error.stdout or "").splitlines() if error.returncode == 1 else []
        except (OSError, subprocess.TimeoutExpired):
            return []

    # Both commands read the same PID set. Apply their results serially so no
    # worker mutates process state, and never reuse a previous snapshot.
    with ThreadPoolExecutor(max_workers=2) as pool:
        for start in range(0, len(candidate_pids), 1024):
            batch = set(candidate_pids[start:start + 1024])
            chunk = ",".join(map(str, sorted(batch)))
            options = (["-d", "cwd"], ["-iTCP", "-sTCP:LISTEN"])
            for is_port, lines in enumerate(pool.map(query, options)):
                pid = None
                for line in lines:
                    if line.startswith("p"):
                        pid = int(line[1:]) if line[1:].isdigit() else None
                    elif line.startswith("n") and pid in batch:
                        if not is_port:
                            procs[pid]["cwd"] = line[1:]
                        elif line[1:] not in procs[pid]["listen_ports"]:
                            procs[pid]["listen_ports"].append(line[1:])


def evaluate_signatures(
    procs: Dict[int, Dict[str, Any]],
    children: Dict[int, List[int]],
    sig_data: Dict[str, Any],
    launch_agents: List[Dict[str, Any]],
    strategy: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    findings: List[Dict[str, Any]] = []
    managed_daemons: List[Dict[str, Any]] = []
    claimed_pids: Set[int] = set()
    sigs = {s["id"]: s for s in sig_data.get("signatures", [])}
    idle_mult = float(strategy.get("idle_multiplier", 1.0))

    # Identify registered LaunchAgents running under PPID == 1
    for pid in children.get(1, []):
        if pid not in procs or extract_app_bundle(procs[pid]["args"]):
            continue
        sub_pids = get_subtree_pids(pid, children, procs)
        la = match_launch_agent(procs[pid]["args"], procs[pid]["cwd"], launch_agents)
        if la:
            fp_sum = round(sum(procs[x]["footprint_mb"] for x in sub_pids), 1)
            rss_sum = round(sum(procs[x]["rss_mb"] for x in sub_pids), 1)
            for member in sub_pids:
                procs[member]["managed"] = True
            if fp_sum >= 10 or rss_sum >= 20:
                ports = sorted({pt for x in sub_pids for pt in procs[x]["listen_ports"]})
                managed_daemons.append(
                    {
                        "label": la["label"],
                        "plist_path": la["plist_path"],
                        "root_pid": pid,
                        "pids": sub_pids,
                        "footprint_mb": fp_sum,
                        "rss_mb": rss_sum,
                        "etime": procs[pid]["etime"],
                        "ports": ports,
                        "args": procs[pid]["args"][:120],
                    }
                )
            claimed_pids.update(sub_pids)

    # 1. SIG-004: Orphan automation test runners
    if "SIG-004" in sigs:
        sig = sigs["SIG-004"]
        kws = [k.lower() for k in sig["detector"].get("cmd_keywords", [])]
        min_el = int(sig["detector"].get("min_elapsed_seconds", 1800) * idle_mult)
        max_cpu = sig["detector"].get("max_cpu_percent", 1.0)
        for pid, p in procs.items():
            if pid in claimed_pids:
                continue
            low = p["args"].lower()
            if any(k in low for k in kws):
                sub_pids = get_subtree_pids(pid, children, procs)
                el = p["elapsed_sec"]
                cpu_sum = round(sum(procs[x]["cpu"] for x in sub_pids), 1)
                if el >= min_el and cpu_sum <= max_cpu:
                    claimed_pids.update(sub_pids)
                    root_anc = find_root_ancestor(pid, procs)
                    ports = sorted({pt for x in sub_pids for pt in procs[x]["listen_ports"]})
                    findings.append(
                        {
                            "signature_id": "SIG-004",
                            "title": sig["title"],
                            "severity": sig["severity"],
                            "confidence": sig.get("confidence", "HIGH"),
                            "requires_user_confirmation": sig.get("requires_user_confirmation", True),
                            "question_for_user": sig.get("question_template", ""),
                            "category": sig["category"],
                            "default_action": sig["default_action"],
                            "cwd": p["cwd"] or "unknown",
                            "ports": ports,
                            "etime": p["etime"],
                            "root_host": procs[root_anc]["args"][:100] if root_anc in procs else "launchd",
                            "footprint_mb": round(sum(procs[x]["footprint_mb"] for x in sub_pids), 1),
                            "rss_mb": round(sum(procs[x]["rss_mb"] for x in sub_pids), 1),
                            "pids": sub_pids,
                            "args": p["args"],
                            "advice": sig["remediation"]["advice"],
                        }
                    )

    # 2. SIG-001 & SIG-002: Dev servers with listening ports
    def get_service_unit_root(pid: int) -> int:
        cur = pid
        while cur in procs:
            ppid = procs[cur]["ppid"]
            if ppid in procs and any(
                k in procs[ppid]["args"].lower() for k in ["pnpm ", "npm ", "yarn ", "npx "]
            ):
                cur = ppid
            else:
                break
        return cur

    dev_keywords = sigs.get("SIG-001", {}).get("detector", {}).get("cmd_keywords", [])
    listening_units: Dict[int, Dict[str, Any]] = {}
    for pid, p in procs.items():
        if pid in claimed_pids or not p["listen_ports"]:
            continue
        low_args = p["args"].lower()
        if any(k.lower() in low_args for k in dev_keywords) or (
            p["cwd"] and p["cwd"].startswith("/Users/") and ("node" in low_args or "python" in low_args)
        ):
            if any(
                ex in low_args
                for ex in ["browseros", "sketch", "clash", "raycast", "cursor helper"]
            ):
                continue
            unit_root = get_service_unit_root(pid)
            if unit_root in claimed_pids:
                continue
            sub_pids = get_subtree_pids(unit_root, children, procs)
            fp_sum = round(sum(procs[x]["footprint_mb"] for x in sub_pids), 1)
            rss_sum = round(sum(procs[x]["rss_mb"] for x in sub_pids), 1)
            ports = sorted({pt for x in sub_pids for pt in procs[x]["listen_ports"]})
            cwd = p["cwd"] or procs[unit_root]["cwd"] or "unknown"
            root_anc = find_root_ancestor(unit_root, procs)
            is_orphan = procs[unit_root]["ppid"] == 1
            ghost_tag = detect_ghost_agent_from_env(unit_root, sig_data) if is_orphan else None
            host_label = (
                f"launchd (PPID=1 孤儿进程 · 血缘: {ghost_tag})"
                if (is_orphan and ghost_tag)
                else ("launchd (PPID=1 孤儿进程)" if is_orphan else (procs[root_anc]["args"][:100] if root_anc in procs else "launchd"))
            )
            listening_units[unit_root] = {
                "unit_root_pid": unit_root,
                "subtree_pids": sub_pids,
                "footprint_mb": fp_sum,
                "rss_mb": rss_sum,
                "ports": ports,
                "cwd": cwd,
                "elapsed_sec": procs[unit_root]["elapsed_sec"],
                "etime": procs[unit_root]["etime"],
                "cpu": round(sum(procs[x]["cpu"] for x in sub_pids), 1),
                "args": procs[unit_root]["args"],
                "is_orphan": is_orphan,
                "root_host_pid": root_anc,
                "root_host_args": host_label,
            }

    by_cwd: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for unit in listening_units.values():
        if unit["cwd"] != "unknown":
            by_cwd[unit["cwd"]].append(unit)

    if "SIG-001" in sigs:
        sig = sigs["SIG-001"]
        for cwd, units in by_cwd.items():
            if len(units) >= 2:
                all_pids = [p for u in units for p in u["subtree_pids"]]
                claimed_pids.update(all_pids)
                findings.append(
                    {
                        "signature_id": "SIG-001",
                        "title": sig["title"],
                        "severity": sig["severity"],
                        "confidence": sig.get("confidence", "HIGH"),
                        "requires_user_confirmation": sig.get("requires_user_confirmation", True),
                        "question_for_user": sig.get("question_template", ""),
                        "category": sig["category"],
                        "default_action": sig["default_action"],
                        "cwd": cwd,
                        "ports": [pt for u in units for pt in u["ports"]],
                        "footprint_mb": round(sum(u["footprint_mb"] for u in units), 1),
                        "rss_mb": round(sum(u["rss_mb"] for u in units), 1),
                        "instances": units,
                        "pids": all_pids,
                        "subtree_summary": [
                            f"PID {u['unit_root_pid']} | Footprint {u['footprint_mb']} MB / RSS {u['rss_mb']} MB | 端口 {','.join(u['ports'])} | 运行 {u['etime']} | 宿主: {u['root_host_args']} | {u['args'][:80]}"
                            for u in units
                        ],
                        "advice": sig["remediation"]["advice"],
                    }
                )

    if "SIG-002" in sigs:
        sig = sigs["SIG-002"]
        min_el = int(sig["detector"].get("min_elapsed_seconds", 3600) * idle_mult)
        max_cpu = sig["detector"].get("max_cpu_percent", 2.0)
        for u_pid, u in listening_units.items():
            if u_pid in claimed_pids:
                continue
            if u["elapsed_sec"] >= min_el and u["cpu"] <= max_cpu:
                claimed_pids.update(u["subtree_pids"])
                findings.append(
                    {
                        "signature_id": "SIG-002",
                        "title": sig["title"],
                        "severity": sig["severity"],
                        "confidence": sig.get("confidence", "UNCERTAIN_CONTEXT"),
                        "requires_user_confirmation": True,
                        "question_for_user": sig.get("question_template", ""),
                        "category": sig["category"],
                        "default_action": sig["default_action"],
                        "cwd": u["cwd"],
                        "ports": u["ports"],
                        "etime": u["etime"],
                        "root_host": u["root_host_args"],
                        "footprint_mb": u["footprint_mb"],
                        "rss_mb": u["rss_mb"],
                        "pids": u["subtree_pids"],
                        "args": u["args"],
                        "advice": sig["remediation"]["advice"],
                    }
                )

    # 3. SIG-003: Multi-session stdio MCP bloat
    if "SIG-003" in sigs:
        sig = sigs["SIG-003"]
        kws = [k.lower() for k in sig["detector"].get("cmd_keywords", [])]
        ex_kws = [k.lower() for k in sig["detector"].get("exclude_keywords", [])]
        min_cnt = sig["detector"].get("min_duplicate_count", 2)

        mcp_groups: Dict[Tuple[int, str], List[int]] = collections.defaultdict(list)
        for pid, p in procs.items():
            if pid in claimed_pids:
                continue
            low = p["args"].lower()
            if any(k in low for k in kws) and not any(ek in low for ek in ex_kws):
                mcp_groups[(p["ppid"], p["args"])].append(pid)

        for (ppid, cmd), pids in mcp_groups.items():
            if len(pids) >= min_cnt:
                claimed_pids.update(pids)
                fp_sum = round(sum(procs[x]["footprint_mb"] for x in pids), 1)
                rss_sum = round(sum(procs[x]["rss_mb"] for x in pids), 1)
                findings.append(
                    {
                        "signature_id": "SIG-003",
                        "title": sig["title"],
                        "severity": sig["severity"],
                        "confidence": sig.get("confidence", "HIGH"),
                        "requires_user_confirmation": sig.get("requires_user_confirmation", True),
                        "question_for_user": sig.get("question_template", ""),
                        "category": sig["category"],
                        "default_action": sig["default_action"],
                        "parent_pid": ppid,
                        "root_host": procs[ppid]["args"][:100] if ppid in procs else "unknown",
                        "duplicate_count": len(pids),
                        "args": f"{len(pids)}x {cmd}",
                        "footprint_mb": fp_sum,
                        "rss_mb": rss_sum,
                        "pids": pids,
                        "config_files": sig["remediation"].get("config_files", []),
                        "advice": sig["remediation"]["advice"],
                    }
                )

    # 4. SIG-005: Unregistered launchd-adopted orphan dev tools (PPID == 1)
    if "SIG-005" in sigs:
        sig = sigs["SIG-005"]
        kws = [k.lower() for k in sig["detector"].get("cmd_keywords", [])]
        ex_kws = [k.lower() for k in sig["detector"].get("exclude_keywords", [])]
        min_el = int(sig["detector"].get("min_elapsed_seconds", 3600) * idle_mult)
        max_cpu = sig["detector"].get("max_cpu_percent", 1.0)

        for pid in children.get(1, []):
            if pid not in procs or pid in claimed_pids:
                continue
            sub_pids = get_subtree_pids(pid, children, procs)
            combined_args = " | ".join(procs[x]["args"] for x in sub_pids).lower()
            if extract_app_bundle(procs[pid]["args"]):
                continue
            if any(k in combined_args for k in kws) and not any(ek in combined_args for ek in ex_kws):
                el = procs[pid]["elapsed_sec"]
                cpu_sum = round(sum(procs[x]["cpu"] for x in sub_pids), 1)
                if el >= min_el and cpu_sum <= max_cpu:
                    claimed_pids.update(sub_pids)
                    ghost_tag = detect_ghost_agent_from_env(pid, sig_data)
                    findings.append(
                        {
                            "signature_id": "SIG-005",
                            "title": sig["title"],
                            "severity": sig["severity"],
                            "confidence": sig.get("confidence", "UNCERTAIN_CONTEXT"),
                            "requires_user_confirmation": True,
                            "question_for_user": sig.get("question_template", ""),
                            "category": sig["category"],
                            "default_action": sig["default_action"],
                            "cwd": procs[pid]["cwd"] or "unknown",
                            "etime": procs[pid]["etime"],
                            "root_host": f"launchd (PPID=1 · 血缘: {ghost_tag})" if ghost_tag else "launchd (PPID=1)",
                            "footprint_mb": round(sum(procs[x]["footprint_mb"] for x in sub_pids), 1),
                            "rss_mb": round(sum(procs[x]["rss_mb"] for x in sub_pids), 1),
                            "pids": sub_pids,
                            "args": procs[pid]["args"],
                            "subtree_summary": [
                                f"PID {x} ({procs[x]['rss_mb']} MB RSS): {procs[x]['args'][:90]}"
                                for x in sub_pids
                            ],
                            "advice": sig["remediation"]["advice"],
                        }
                    )

    # 4b. SIG-009: Deleted working directory (Leftovers Folder-Deleted zero-false-positive rule)
    if "SIG-009" in sigs:
        sig = sigs["SIG-009"]
        for pid, p in procs.items():
            if pid in claimed_pids:
                continue
            cwd = p.get("cwd")
            if cwd and cwd.startswith(("/Users/", "/Volumes/", "/tmp/", "/private/var/folders/")):
                if not os.path.exists(cwd):
                    sub_pids = get_subtree_pids(pid, children, procs)
                    claimed_pids.update(sub_pids)
                    ghost_tag = detect_ghost_agent_from_env(pid, sig_data)
                    root_anc = find_root_ancestor(pid, procs)
                    findings.append(
                        {
                            "signature_id": "SIG-009",
                            "title": sig["title"],
                            "severity": sig["severity"],
                            "confidence": "HIGH",
                            "requires_user_confirmation": True,
                            "question_for_user": sig.get("question_template", ""),
                            "category": sig["category"],
                            "default_action": sig["default_action"],
                            "cwd": f"{cwd} [目录已从磁盘删除!]",
                            "etime": p["etime"],
                            "root_host": ghost_tag or (procs[root_anc]["args"][:100] if root_anc in procs else "launchd"),
                            "footprint_mb": round(sum(procs[x]["footprint_mb"] for x in sub_pids), 1),
                            "rss_mb": round(sum(procs[x]["rss_mb"] for x in sub_pids), 1),
                            "pids": sub_pids,
                            "args": p["args"],
                            "advice": sig["remediation"]["advice"],
                        }
                    )

    # 4c. SIG-010: macOS fseventsd memory leak watchdog
    if "SIG-010" in sigs:
        sig = sigs["SIG-010"]
        max_fp = sig["detector"].get("max_footprint_mb", 200.0)
        max_cpu = sig["detector"].get("max_cpu_percent", 20.0)
        fs_info = inspect_fseventsd(procs)
        if fs_info and (fs_info["footprint_mb"] >= max_fp or fs_info["cpu"] >= max_cpu):
            findings.append(
                {
                    "signature_id": "SIG-010",
                    "title": sig["title"],
                    "severity": sig["severity"],
                    "confidence": "HIGH",
                    "requires_user_confirmation": True,
                    "question_for_user": sig.get("question_template", ""),
                    "category": sig["category"],
                    "default_action": sig["default_action"],
                    "etime": fs_info["etime"],
                    "footprint_mb": fs_info["footprint_mb"],
                    "rss_mb": fs_info["rss_mb"],
                    "pids": [fs_info["pid"]],
                    "args": "fseventsd (macOS System File Event Daemon)",
                    "advice": sig["remediation"]["advice"],
                }
            )

    # 5. SIG-006: Electron/Chromium GPU process unified-memory footprint creep
    if "SIG-006" in sigs:
        sig = sigs["SIG-006"]
        min_fp = float(strategy.get("gpu_creep_threshold_mb", sig["detector"].get("min_footprint_mb", 1000.0)))
        min_ratio = sig["detector"].get("min_footprint_to_rss_ratio", 3.0)
        min_el = int(sig["detector"].get("min_elapsed_seconds", 43200) * idle_mult)
        for pid, p in procs.items():
            if pid in claimed_pids:
                continue
            if "--type=gpu-process" in p["args"].lower():
                fp = p["footprint_mb"]
                rss = max(p["rss_mb"], 1.0)
                if fp >= min_fp and (fp / rss) >= min_ratio and p["elapsed_sec"] >= min_el:
                    claimed_pids.add(pid)
                    root_anc = find_root_ancestor(pid, procs)
                    findings.append(
                        {
                            "signature_id": "SIG-006",
                            "title": sig["title"],
                            "severity": sig["severity"],
                            "confidence": sig.get("confidence", "HIGH"),
                            "requires_user_confirmation": sig.get("requires_user_confirmation", True),
                            "question_for_user": sig.get("question_template", ""),
                            "category": sig["category"],
                            "default_action": sig["default_action"],
                            "etime": p["etime"],
                            "root_host": procs[root_anc]["args"][:100] if root_anc in procs else "unknown",
                            "footprint_mb": fp,
                            "rss_mb": p["rss_mb"],
                            "pids": [pid],
                            "args": p["args"],
                            "advice": sig["remediation"]["advice"],
                        }
                    )

    # 6. SIG-007: VS Code / Cursor Webview Renderer accumulation (renderers without --vscode-window-config)
    if "SIG-007" in sigs:
        sig = sigs["SIG-007"]
        min_cnt = sig["detector"].get("min_webview_count", 4)
        min_el = int(sig["detector"].get("min_elapsed_seconds", 3600) * idle_mult)
        webviews_by_root: Dict[int, List[int]] = collections.defaultdict(list)
        for pid, p in procs.items():
            if pid in claimed_pids:
                continue
            a = p["args"]
            if "Code Helper (Renderer)" in a or "Cursor Helper (Renderer)" in a:
                if "--vscode-window-config=" not in a and p["elapsed_sec"] >= min_el and p["cpu"] <= 1.0:
                    root_anc = find_root_ancestor(pid, procs)
                    webviews_by_root[root_anc].append(pid)

        for root_anc, w_pids in webviews_by_root.items():
            if len(w_pids) >= min_cnt:
                claimed_pids.update(w_pids)
                fp_sum = round(sum(procs[x]["footprint_mb"] for x in w_pids), 1)
                rss_sum = round(sum(procs[x]["rss_mb"] for x in w_pids), 1)
                findings.append(
                    {
                        "signature_id": "SIG-007",
                        "title": sig["title"],
                        "severity": sig["severity"],
                        "confidence": sig.get("confidence", "HIGH"),
                        "requires_user_confirmation": True,
                        "question_for_user": sig.get("question_template", ""),
                        "category": sig["category"],
                        "default_action": sig["default_action"],
                        "root_host": procs[root_anc]["args"][:100] if root_anc in procs else "unknown",
                        "footprint_mb": fp_sum,
                        "rss_mb": rss_sum,
                        "pids": w_pids,
                        "args": f"{len(w_pids)} 个独立 Webview Renderer 子进程 (不含主窗口 Renderer)",
                        "advice": sig["remediation"]["advice"],
                    }
                )

    # 7. SIG-008: Idle heavy LSP servers (tsserver / Volar / htmlServerMain)
    if "SIG-008" in sigs:
        sig = sigs["SIG-008"]
        kws = [k.lower() for k in sig["detector"].get("cmd_keywords", [])]
        min_el = int(sig["detector"].get("min_elapsed_seconds", 3600) * idle_mult)
        max_cpu = sig["detector"].get("max_cpu_percent", 1.0)
        lsp_pids: List[int] = []
        for pid, p in procs.items():
            if pid in claimed_pids:
                continue
            low = p["args"].lower()
            if any(k in low for k in kws):
                sub_pids = get_subtree_pids(pid, children, procs)
                cpu_sum = round(sum(procs[x]["cpu"] for x in sub_pids), 1)
                if p["elapsed_sec"] >= min_el and cpu_sum <= max_cpu:
                    for sp in sub_pids:
                        if sp not in claimed_pids:
                            claimed_pids.add(sp)
                            lsp_pids.append(sp)

        if lsp_pids:
            root_anc = find_root_ancestor(lsp_pids[0], procs)
            fp_sum = round(sum(procs[x]["footprint_mb"] for x in lsp_pids), 1)
            rss_sum = round(sum(procs[x]["rss_mb"] for x in lsp_pids), 1)
            findings.append(
                {
                    "signature_id": "SIG-008",
                    "title": sig["title"],
                    "severity": sig["severity"],
                    "confidence": sig.get("confidence", "UNCERTAIN_CONTEXT"),
                    "requires_user_confirmation": True,
                    "question_for_user": sig.get("question_template", ""),
                    "category": sig["category"],
                    "default_action": sig["default_action"],
                    "root_host": procs[root_anc]["args"][:100] if root_anc in procs else "unknown",
                    "footprint_mb": fp_sum,
                    "rss_mb": rss_sum,
                    "pids": lsp_pids,
                    "subtree_summary": [
                        f"PID {x} | Footprint {procs[x]['footprint_mb']} MB / RSS {procs[x]['rss_mb']} MB | 运行 {procs[x]['etime']} | {procs[x]['args'][:95]}"
                        for x in lsp_pids
                    ],
                    "advice": sig["remediation"]["advice"],
                }
            )

    return findings, managed_daemons


def classify_child_role(pid: int, root_pid: int, args: str, comm: str) -> Tuple[str, bool]:
    """Return a concise human-readable role label and whether this child is individually reclaimable."""
    if pid == root_pid:
        return "App 主进程 (核心窗口)", False
    low = args.lower()
    if "--type=gpu-process" in low:
        return "GPU 渲染进程", True
    if ("code helper (renderer)" in low or "cursor helper (renderer)" in low) and "--vscode-window-config=" not in args:
        return "独立 Webview / Markdown 预览沙箱", True
    if "--type=renderer" in low:
        return "窗口 / 标签页视图渲染器 (Renderer)", False
    if any(k in low for k in ["tsserver", "typingsinstaller", "volar", "htmlservermain", "jsonservermain", "pyright", "eslint"]):
        return "LSP 语言分析服务", True
    if "code helper (plugin)" in low or "--extensionhost" in low or "extension-host" in low:
        return "IDE 插件扩展宿主 (Extension Host)", False
    if "codex app-server" in low:
        return "Codex 核心守护服务 (app-server)", False
    if "node_repl" in low or "cua_node" in low:
        return "CUA / Node REPL 沙盒", True
    if "playwright" in low:
        return "Playwright 自动化测试服务", True
    if "vite" in low or "pnpm" in low or "next" in low:
        return "派生的本地前端开发服务", True
    if "--type=utility" in low:
        if "network.mojom" in low:
            return "网络通信服务 (Network Service)", False
        if "storage.mojom" in low:
            return "本地存储服务 (Storage Service)", False
        if "audio.mojom" in low:
            return "音频服务 (Audio Service)", False
        return "基础辅助服务 (Utility Service)", False
    base = os.path.basename(comm) if comm else "子进程"
    return base[:32], False


def application_usage(procs, children, sig_data):
    """Rank recognized app bundles before truncating. AI is an overlapping subset."""
    aliases = sig_data.get("host_bundle_aliases", {})
    groups = {}
    seen = set()
    for root in children.get(1, []):
        if root not in procs:
            continue
        match = re.match(r"^((?:/System)?/Applications/[^/]+\.app)/Contents/", procs[root]["args"])
        if not match:
            continue
        bundle = match.group(1)
        alias = aliases.get(bundle, {})
        key = read_bundle_info(bundle).get("bundle_id") or bundle
        row = groups.setdefault(key, {"name": alias.get("actual_engine") or os.path.basename(bundle),
                                      "footprint_mb": 0.0, "root_pids": [], "ai": False, "processes": []})
        row["ai"] |= alias.get("role") in {"agent_host", "ai_ide", "agent_browser"}
        row["root_pids"].append(root)
        for pid in get_subtree_pids(root, children, procs):
            if pid not in seen:
                proc = procs[pid]
                row["footprint_mb"] += proc["footprint_mb"]
                role, _ = classify_child_role(pid, root, proc["args"], proc["comm"])
                row["processes"].append({"pid": pid, "name": role,
                                         "footprint_mb": proc["footprint_mb"] if proc.get("footprint_known", True) else None})
                seen.add(pid)
    for row in groups.values():
        row["processes"] = sorted(row["processes"], key=lambda p: -(p["footprint_mb"] or 0))[:5]
    rows = sorted(groups.values(), key=lambda r: (-r["footprint_mb"], r["name"]))
    return {"top": rows[:10], "ai": [r for r in rows if r["ai"]],
            "measured_total_mb": round(sum(p["footprint_mb"] for p in procs.values()), 1),
            "missing_count": sum(not p.get("footprint_known", True) for p in procs.values())}


def enrich_findings(findings, procs):
    """Expose observed process context only. A working directory is not a session."""
    for finding in findings:
        contexts = []
        for pid in dict.fromkeys(finding.get("pids", [])):
            proc = procs.get(pid)
            if not proc:
                continue
            cwd = proc.get("cwd")
            contexts.append({"pid": pid, "parent_pid": proc["ppid"],
                             "directory": os.path.basename(cwd) if cwd else None,
                             "ports": proc.get("listen_ports", []), "elapsed": proc.get("etime"),
                             "footprint_mb": proc["footprint_mb"] if proc.get("footprint_known", True) else None})
        finding["instance_context"] = contexts


def attach_decisions(findings, procs, children, managed):
    """Bind a choice to a whole service or a specific matched process, never a row index alone."""
    protected = {p for d in managed for p in d["pids"]}
    chain = get_self_ancestor_chain(procs)
    for f in findings:
        sig = f["signature_id"]
        pids = f["pids"]
        if sig == "SIG-001":
            groups = [(u["unit_root_pid"], u["subtree_pids"]) for u in f.get("instances", [])]
        elif sig in {"SIG-002", "SIG-004", "SIG-005", "SIG-009"}:
            members = set(pids)
            groups = [(p, pids) for p in members if p in procs and procs[p]["ppid"] not in members]
        else:
            groups = [(p, [p]) for p in pids]
        groups.sort(key=lambda item: item[0])
        f["units"] = []
        complete = (sig in {f"SIG-{i:03d}" for i in range(1, 11)}
                    and f.get("requires_user_confirmation") is True
                    and sorted(p for _, ids in groups for p in ids) == sorted(set(pids)))
        identity = [sig]
        for root, ids in groups:
            if root not in ids or not all(p in procs for p in ids):
                complete = False
                continue
            proc = procs[root]
            host = find_root_ancestor(root, procs)
            tree = set(get_subtree_pids(root, children, procs))
            if not set(ids) <= tree or (sig in {"SIG-001","SIG-002","SIG-004","SIG-005","SIG-009"} and tree != set(ids)):
                complete = False
            observed = sorted(tree | {host})
            blocked = any(is_pid_protected(p, procs, protected, chain) for p in tree)
            blocked |= any(not procs[p].get("birth") for p in observed)
            ports = sorted({pt for p in ids for pt in procs[p]["listen_ports"]})
            cwd = proc.get("cwd") or f.get("cwd")
            bundle = extract_app_bundle(procs[host]["args"])
            name = os.path.basename(bundle or procs[host]["comm"]).removesuffix(".app")
            identity.append([root, sorted(ids), cwd, ports, blocked,
                             [(p, procs[p]["ppid"], procs[p].get("birth"), procs[p]["args"]) for p in observed]])
            f["units"].append({"pid": root, "members": sorted(ids), "host_pid": host, "host": name,
                               "directory": os.path.basename(cwd) if cwd and cwd != "unknown" else None,
                               "ports": ports, "elapsed": proc.get("etime", ""), "blocked": blocked,
                               "footprint_mb": round(sum(procs[p]["footprint_mb"] for p in ids), 1)
                               if all(procs[p].get("footprint_known") for p in ids) else None})
        f["decision"] = hashlib.sha256(json.dumps(identity).encode()).hexdigest() if complete and groups else ""


def resolve_decision(findings, request):
    token, _, selection = request.partition(":")
    matches = [f for f in findings if token and f.get("decision") == token]
    if len(matches) != 1 or not re.fullmatch(r"[0-9]{1,10}(,[0-9]{1,10})*", selection):
        return []
    ids = [int(i) for i in selection.split(",")]
    units = [u for u in matches[0]["units"] if not u["blocked"] and u["pid"] in ids]
    if sorted(u["pid"] for u in units) != sorted(ids):
        return []
    return [p for u in units for p in u["members"]]


def summarize_top_trees(
    procs: Dict[int, Dict[str, Any]],
    children: Dict[int, List[int]],
    sig_data: Dict[str, Any],
    limit: int = 12,
) -> List[Dict[str, Any]]:
    aliases = sig_data.get("host_bundle_aliases", {})
    trees = []
    for root_pid in children.get(1, []):
        if root_pid not in procs:
            continue
        sub_pids = get_subtree_pids(root_pid, children, procs)
        fp_sum = round(sum(procs[x]["footprint_mb"] for x in sub_pids), 1)
        rss_sum = round(sum(procs[x]["rss_mb"] for x in sub_pids), 1)
        if fp_sum < 100 and rss_sum < 200:
            continue
        root_args = procs[root_pid]["args"]
        bundle = extract_app_bundle(root_args)
        bundle_info = read_bundle_info(bundle) if bundle else {}
        alias_info = aliases.get(bundle, {}) if bundle else {}

        sorted_sub = sorted(sub_pids, key=lambda x: (procs[x]["footprint_mb"], procs[x]["rss_mb"]), reverse=True)[:5]
        top_children = []
        for sp in sorted_sub:
            role_label, can_reclaim = classify_child_role(sp, root_pid, procs[sp]["args"], procs[sp]["comm"])
            top_children.append(
                {
                    "pid": sp,
                    "role": role_label,
                    "footprint_mb": procs[sp]["footprint_mb"],
                    "rss_mb": procs[sp]["rss_mb"],
                    "etime": procs[sp]["etime"],
                    "reclaimable": can_reclaim,
                }
            )

        trees.append(
            {
                "root_pid": root_pid,
                "bundle_path": bundle,
                "bundle_id": bundle_info.get("bundle_id") or alias_info.get("expected_bundle_id") or "",
                "actual_engine": alias_info.get("actual_engine") or bundle_info.get("bundle_name") or procs[root_pid]["comm"],
                "footprint_mb": fp_sum,
                "rss_mb": rss_sum,
                "proc_count": len(sub_pids),
                "etime": procs[root_pid]["etime"],
                "root_args": root_args[:110],
                "top_children": top_children,
            }
        )
    trees.sort(key=lambda x: (x["footprint_mb"], x["rss_mb"]), reverse=True)
    return trees[:limit]


def build_ai_ecosystem_telemetry(
    procs: Dict[int, Dict[str, Any]],
    children: Dict[int, List[int]],
    sig_data: Dict[str, Any],
    launch_agents: List[Dict[str, Any]],
    cli_sessions: List[Dict[str, Any]],
    mcp_audit: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Build the 5-dimension 'AI Agent Footprint & Leftovers' telemetry for the AI Tab:
    1. spawned_dev_services: All local dev servers (Vite/Node/Python/Go/etc.) with CWD, ports, host lineage, port-drift status
    2. test_and_sandbox_runners: Playwright test-servers, headless browsers, cua_node / node_repl / artifact daemons
    3. orphan_ghost_processes: Unregistered PPID=1 dev/agent processes with environment-marker Ghost attribution & deleted-CWD flag
    4. active_ai_hosts: Active AI Host Apps & CLI sessions separating 'Host Core UI' vs 'Spawned Workload' memory
    5. mcp_config_audit: Cross-tool stdio vs remote MCP status
    """
    aliases = sig_data.get("host_bundle_aliases", {})
    managed_pids: Set[int] = set()
    for pid in children.get(1, []):
        if pid not in procs or extract_app_bundle(procs[pid]["args"]):
            continue
        if match_launch_agent(procs[pid]["args"], procs[pid]["cwd"], launch_agents):
            managed_pids.update(get_subtree_pids(pid, children, procs))

    def get_unit_root(pid: int) -> int:
        cur = pid
        while cur in procs:
            ppid = procs[cur]["ppid"]
            if ppid in procs and any(
                k in procs[ppid]["args"].lower() for k in ["pnpm ", "npm ", "yarn ", "npx "]
            ):
                cur = ppid
            else:
                break
        return cur

    # Dimension 1: Spawned Local Dev Services
    dev_kws = [
        "vite", "next-server", "next dev", "webpack", "pnpm dev", "pnpm run dev",
        "npm run dev", "yarn dev", "uvicorn", "flask", "gunicorn", "manage.py runserver",
        "from app import server", "server.run", "scripts/local/start.mjs",
    ]
    dev_units: Dict[int, Dict[str, Any]] = {}
    for pid, p in procs.items():
        if pid in managed_pids or not p["listen_ports"]:
            continue
        low = p["args"].lower()
        if any(
            ex in low
            for ex in [
                "browseros", "sketch", "clash", "raycast",
                "cursor helper", "code helper", "playwright", "memoryguardian", "headroom",
            ]
        ):
            continue
        if any(k in low for k in dev_kws) or (
            p["cwd"] and p["cwd"].startswith("/Users/") and ("node" in low or "python" in low)
        ):
            u_root = get_unit_root(pid)
            if u_root in managed_pids:
                continue
            sub = get_subtree_pids(u_root, children, procs)
            ports = sorted({pt for x in sub for pt in procs[x]["listen_ports"]})
            cwd = p["cwd"] or procs[u_root]["cwd"] or "unknown"
            root_anc = find_root_ancestor(u_root, procs)
            is_orphan = procs[u_root]["ppid"] == 1
            ghost = detect_ghost_agent_from_env(u_root, sig_data) if is_orphan else None
            bundle = extract_app_bundle(procs[root_anc]["args"]) if root_anc in procs else None
            host_name = (
                ghost
                if ghost
                else (
                    aliases.get(bundle, {}).get("actual_engine")
                    or (os.path.basename(bundle) if bundle else "launchd (孤儿)")
                )
            )
            project_name = os.path.basename(cwd) if cwd and cwd != "unknown" else procs[u_root]["comm"]
            dev_units[u_root] = {
                "unit_pid": u_root,
                "pids": sub,
                "project": project_name,
                "cwd": cwd,
                "ports": ports,
                "spawned_by": host_name,
                "is_orphan": is_orphan,
                "footprint_mb": round(sum(procs[x]["footprint_mb"] for x in sub), 1),
                "rss_mb": round(sum(procs[x]["rss_mb"] for x in sub), 1),
                "cpu": round(sum(procs[x]["cpu"] for x in sub), 1),
                "etime": procs[u_root]["etime"],
                "elapsed_sec": procs[u_root]["elapsed_sec"],
                "port_drift": False,
                "status": "ACTIVE" if procs[u_root]["elapsed_sec"] < 1800 else "IDLE",
                "command": procs[u_root]["args"][:100],
            }

    by_cwd: Dict[str, List[int]] = collections.defaultdict(list)
    for u_pid, item in dev_units.items():
        if item["cwd"] != "unknown":
            by_cwd[item["cwd"]].append(u_pid)
    for cwd, u_pids in by_cwd.items():
        if len(u_pids) >= 2:
            for u_pid in u_pids:
                dev_units[u_pid]["port_drift"] = True
                dev_units[u_pid]["status"] = "PORT_DRIFT"

    spawned_dev_services = sorted(dev_units.values(), key=lambda x: x["footprint_mb"], reverse=True)

    # Dimension 2: Automation Test & Sandbox Runners (Playwright, Headless, CUA, node_repl, artifact-tool)
    test_kws = [
        "@playwright/test", "playwright", "headless_shell", "chromedp", "cypress",
        "vitest", "cua_node", "node_repl", "artifact-tool", "skycomputeruseservice",
        "codex-code-mode-host",
    ]
    test_items: List[Dict[str, Any]] = []
    seen_test: Set[int] = set()
    for pid, p in procs.items():
        if pid in seen_test or pid in managed_pids:
            continue
        low = p["args"].lower()
        if any(k in low for k in test_kws):
            sub = get_subtree_pids(pid, children, procs)
            seen_test.update(sub)
            root_anc = find_root_ancestor(pid, procs)
            bundle = extract_app_bundle(procs[root_anc]["args"]) if root_anc in procs else None
            host_name = (
                aliases.get(bundle, {}).get("actual_engine")
                or (os.path.basename(bundle) if bundle else procs.get(root_anc, {}).get("comm", "launchd"))
            )
            kind_label = "沙盒 / 工具守护"
            if "playwright" in low:
                kind_label = "Playwright 自动化测试"
            elif "node_repl" in low or "cua_node" in low:
                kind_label = "CUA / Node REPL 沙盒"
            elif "skycomputeruse" in low:
                kind_label = "Computer Use 桌面控制"
            elif "artifact-tool" in low:
                kind_label = "Artifact 预览运行时"
            elif "code-mode-host" in low:
                kind_label = "Codex Code Mode 宿主"

            test_items.append(
                {
                    "pid": pid,
                    "pids": sub,
                    "kind": kind_label,
                    "host": host_name,
                    "cwd": p["cwd"] or "",
                    "footprint_mb": round(sum(procs[x]["footprint_mb"] for x in sub), 1),
                    "rss_mb": round(sum(procs[x]["rss_mb"] for x in sub), 1),
                    "cpu": round(sum(procs[x]["cpu"] for x in sub), 1),
                    "etime": p["etime"],
                    "is_stale": ("playwright" in low and p["elapsed_sec"] >= 1800),
                    "command": p["args"][:95],
                }
            )
    test_items.sort(key=lambda x: x["footprint_mb"], reverse=True)

    # Dimension 3: Orphan Ghost Processes (PPID=1 not in LaunchAgents, or Deleted CWD)
    ghost_items: List[Dict[str, Any]] = []
    dev_claimed = {x for u in dev_units.values() for x in u["pids"]}
    candidates = {}
    for pid in children.get(1, []):
        if pid not in procs or pid in managed_pids or pid in dev_claimed:
            continue
        if extract_app_bundle(procs[pid]["args"]):
            continue
        sub = get_subtree_pids(pid, children, procs)
        comb = " | ".join(procs[x]["args"] for x in sub).lower()
        if any(ex in comb for ex in ["/system/", "/library/apple/", "crashpad", "memoryguardian", "headroom"]):
            continue
        candidates[pid] = (sub, any(k in comb for k in ["node ", "python", "uvx", "npx ", "esbuild", "vite"]))
    origins = ghost_origins(list(candidates), sig_data)
    for pid, (sub, is_dev) in candidates.items():
        cwd = procs[pid]["cwd"]
        cwd_deleted = bool(cwd and cwd.startswith(("/Users/", "/Volumes/", "/tmp/")) and not os.path.exists(cwd))
        ghost_agent = origins.get(pid)
        if cwd_deleted or ghost_agent or is_dev:
            ghost_items.append(
                {
                    "pid": pid,
                    "pids": sub,
                    "ghost_origin": ghost_agent or "未知已退出终端 (PPID=1)",
                    "cwd": cwd or "unknown",
                    "cwd_deleted": cwd_deleted,
                    "footprint_mb": round(sum(procs[x]["footprint_mb"] for x in sub), 1),
                    "rss_mb": round(sum(procs[x]["rss_mb"] for x in sub), 1),
                    "etime": procs[pid]["etime"],
                    "command": procs[pid]["args"][:95],
                }
            )

    # Dimension 4: Active AI Hosts & CLI Agents (Core UI vs Spawned Workload Breakdown)
    ai_roles = {"agent_host", "ai_ide", "agent_browser"}
    ai_hosts: List[Dict[str, Any]] = []
    for root_pid in children.get(1, []):
        if root_pid not in procs:
            continue
        bundle = extract_app_bundle(procs[root_pid]["args"])
        if not bundle:
            continue
        alias_cfg = aliases.get(bundle, {})
        if alias_cfg.get("role") not in ai_roles:
            continue
        sub = get_subtree_pids(root_pid, children, procs)
        total_fp = round(sum(procs[x]["footprint_mb"] for x in sub), 1)
        total_rss = round(sum(procs[x]["rss_mb"] for x in sub), 1)
        if total_fp < 30.0:
            continue

        # Separate core UI/Renderer/GPU from spawned dev/test/MCP/LSP/agent-daemon children
        # And collect actionable reclaimable sub-items per host!
        workload_fp = 0.0
        workload_cnt = 0
        gpu_pids: List[int] = []
        gpu_fp = 0.0
        webview_pids: List[int] = []
        webview_fp = 0.0
        lsp_pids: List[int] = []
        lsp_fp = 0.0
        sandbox_pids: List[int] = []
        sandbox_fp = 0.0

        for sp in sub:
            if sp == root_pid:
                continue
            la = procs[sp]["args"].lower()
            raw_a = procs[sp]["args"]
            fp_val = procs[sp]["footprint_mb"]

            if "--type=gpu-process" in la:
                gpu_pids.append(sp)
                gpu_fp += fp_val
                continue
            if ("code helper (renderer)" in la or "cursor helper (renderer)" in la) and "--vscode-window-config=" not in raw_a:
                webview_pids.append(sp)
                webview_fp += fp_val
                workload_fp += fp_val
                workload_cnt += 1
                continue
            if any(k in la for k in ["tsserver", "typingsinstaller", "volar", "htmlservermain", "jsonservermain", "pyright", "eslint"]):
                lsp_pids.append(sp)
                lsp_fp += fp_val
                workload_fp += fp_val
                workload_cnt += 1
                continue
            if "--type=renderer" in la or "--type=utility" in la or "crashpad" in la:
                continue
            if any(
                k in la
                for k in [
                    "node_repl", "cua_node", "mcp", "vite", "pnpm", "python",
                    "playwright", "artifact-tool", "skycomputeruse", "code-mode-host",
                ]
            ):
                sandbox_pids.append(sp)
                sandbox_fp += fp_val
                workload_fp += fp_val
                workload_cnt += 1
            elif any(k in la for k in ["codex-cli", "codex app-server", "codex exec-server"]):
                workload_fp += fp_val
                workload_cnt += 1

        reclaimable_items: List[Dict[str, Any]] = []
        if gpu_pids and gpu_fp >= 250.0:
            reclaimable_items.append(
                {
                    "id": "gpu",
                    "label": "GPU 渲染进程（停止可能中断渲染）",
                    "action_label": f"重置 GPU ({gpu_fp:.0f}M)",
                    "footprint_mb": round(gpu_fp, 1),
                    "pids": gpu_pids,
                }
            )
        if webview_pids:
            reclaimable_items.append(
                {
                    "id": "webview",
                    "label": f"独立 Webview / Markdown 预览沙箱 ({len(webview_pids)} 个)",
                    "action_label": f"回收预览 ({webview_fp:.0f}M)",
                    "footprint_mb": round(webview_fp, 1),
                    "pids": webview_pids,
                }
            )
        if lsp_pids:
            reclaimable_items.append(
                {
                    "id": "lsp",
                    "label": f"后台语言分析服务 TS/HTML/JSON ({len(lsp_pids)} 个)",
                    "action_label": f"回收语言服务 ({lsp_fp:.0f}M)",
                    "footprint_mb": round(lsp_fp, 1),
                    "pids": lsp_pids,
                }
            )
        if sandbox_pids:
            reclaimable_items.append(
                {
                    "id": "sandbox",
                    "label": f"派生沙盒 / 自动化测试 / CUA 子进程 ({len(sandbox_pids)} 个)",
                    "action_label": f"回收派生 ({sandbox_fp:.0f}M)",
                    "footprint_mb": round(sandbox_fp, 1),
                    "pids": sandbox_pids,
                }
            )

        all_reclaimable_pids = [p for item in reclaimable_items for p in item["pids"]]
        all_reclaimable_mb = round(sum(item["footprint_mb"] for item in reclaimable_items), 1)
        workload_fp = round(workload_fp, 1)
        core_fp = round(max(0.0, total_fp - workload_fp), 1)

        ai_hosts.append(
            {
                "root_pid": root_pid,
                "bundle_path": bundle,
                "name": alias_cfg.get("actual_engine") or os.path.basename(bundle),
                "role": alias_cfg.get("role", "agent_host"),
                "total_footprint_mb": total_fp,
                "core_ui_footprint_mb": core_fp,
                "workload_footprint_mb": workload_fp,
                "total_rss_mb": total_rss,
                "proc_count": len(sub),
                "workload_proc_count": workload_cnt,
                "etime": procs[root_pid]["etime"],
                "reclaimable_mb": all_reclaimable_mb,
                "reclaimable_pids": all_reclaimable_pids,
                "reclaimable_items": reclaimable_items,
            }
        )
    ai_hosts.sort(key=lambda x: x["total_footprint_mb"], reverse=True)

    # Enrich MCP audit with live running MCP process PIDs & Footprint MB
    for m in mcp_audit:
        live_pids: List[int] = []
        live_fp = 0.0
        for en_name in m.get("enabled_stdio_mcps", []):
            kw = en_name.lower().replace("-artifacts", "")
            for pid, p in procs.items():
                low_a = p["args"].lower()
                if kw in low_a and ("mcp" in low_a or "node_repl" in low_a) and "--type=" not in low_a:
                    live_pids.append(pid)
                    live_fp += p["footprint_mb"]
        m["live_pids"] = sorted(set(live_pids))
        m["live_footprint_mb"] = round(live_fp, 1)

    return {
        "spawned_dev_services": spawned_dev_services,
        "test_and_sandbox_runners": test_items,
        "orphan_ghost_processes": ghost_items,
        "active_ai_hosts": ai_hosts,
        "cli_agent_sessions": cli_sessions,
        "mcp_config_audit": mcp_audit,
    }


def inspect_root_tree(
    root_pid: int,
    procs: Dict[int, Dict[str, Any]],
    children: Dict[int, List[int]],
) -> Optional[Dict[str, Any]]:
    if root_pid not in procs:
        return None
    sub_pids = get_subtree_pids(root_pid, children, procs)
    buckets: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for pid in sub_pids:
        p = procs[pid]
        a = p["args"]
        low = a.lower()
        if "code helper (plugin)" in low or "--extensionhost" in low or "extension-host" in low:
            cat = "3. 插件宿主与扩展进程 (Extension Host)"
        elif pid == root_pid or "--type=gpu-process" in low or "--type=utility" in low:
            cat = "1. 宿主核心与 GPU/Network 基础进程"
        elif "--type=renderer" in low:
            cat = "2. 窗口与视图渲染器 (Renderer)"
        elif any(k in low for k in ["tsserver", "pyright", "eslint", "tailwind", "volar", "vue-language-server", "rust-analyzer", "gopls"]):
            cat = "4. 语言服务与静态分析 (LSP / Analyzers)"
        elif any(k in low for k in ["mcp", "paper", "pencil", "magpie"]):
            cat = "5. 挂载的 MCP 服务进程"
        else:
            cat = "6. 派生的终端 / 开发 / 测试子进程"
        buckets[cat].append(p)

    summary_buckets = []
    for cat in sorted(buckets.keys()):
        items = sorted(buckets[cat], key=lambda x: (x["footprint_mb"], x["rss_mb"]), reverse=True)
        summary_buckets.append(
            {
                "category": cat,
                "count": len(items),
                "footprint_mb": round(sum(x["footprint_mb"] for x in items), 1),
                "rss_mb": round(sum(x["rss_mb"] for x in items), 1),
                "top_processes": [
                    {
                        "pid": x["pid"],
                        "ppid": x["ppid"],
                        "footprint_mb": x["footprint_mb"],
                        "rss_mb": x["rss_mb"],
                        "etime": x["etime"],
                        "cwd": x["cwd"],
                        "ports": x["listen_ports"],
                        "args": x["args"][:120],
                    }
                    for x in items[:6]
                ],
            }
        )
    return {
        "root_pid": root_pid,
        "root_args": procs[root_pid]["args"][:120],
        "total_procs": len(sub_pids),
        "total_footprint_mb": round(sum(procs[x]["footprint_mb"] for x in sub_pids), 1),
        "total_rss_mb": round(sum(procs[x]["rss_mb"] for x in sub_pids), 1),
        "buckets": summary_buckets,
    }


def get_self_ancestor_chain(procs: Dict[int, Dict[str, Any]]) -> Set[int]:
    """Return the PID chain from current process up to PID 1 so we never kill our own execution harness."""
    chain: Set[int] = set()
    cur = os.getpid()
    while cur > 1 and cur not in chain:
        chain.add(cur)
        if cur in procs:
            cur = procs[cur]["ppid"]
        else:
            break
    return chain


def is_pid_protected(
    pid: int,
    procs: Dict[int, Dict[str, Any]],
    managed_daemon_pids: Set[int],
    self_chain: Set[int],
) -> Optional[str]:
    """
    Programmatic 5-layer safety guardrail.
    Returns None if safe to send SIGTERM, or a human-readable refusal reason if protected.
    """
    if pid <= 1:
        return "系统根进程 (PID <= 1)"
    if pid in self_chain:
        return "当前正在执行任务的 Agent 自身进程链"
    if pid not in procs:
        return "进程已不存在"
    p = procs[pid]
    args = p["args"]
    comm = p["comm"]
    if pid in managed_daemon_pids or p.get("managed"):
        return "已在 LaunchAgents 中注册的常驻后台服务"
    # Never kill a root .app main process (e.g. /Applications/Visual Studio Code.app/Contents/MacOS/Code)
    if p["ppid"] == 1 and re.search(r"/Applications/[^/]+\.app/Contents/", args):
        return "桌面宿主应用主进程 (禁止直接关闭用户整个应用窗口)"
    if args.startswith(("/System/", "/usr/sbin/", "/sbin/", "/usr/libexec/", "/Library/Apple/")):
        return "macOS 系统核心守护进程"
    if any(k in comm for k in ("WindowServer", "Finder", "Dock", "loginwindow", "launchd", "kernel_task")):
        return "macOS 关键图形/会话核心服务"
    return None


def append_history_event(path, event):
    """Serialize writers and replace only a valid ledger. Preserve damaged input."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_name(path.name + ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = json.loads(path.read_text()) if path.exists() else {"schema_version": "1.0.0", "events": []}
        if not isinstance(data, dict) or not isinstance(data.get("events"), list):
            raise ValueError("invalid history")
        events = data["events"]
        if not all(isinstance(e, dict) for e in events):
            raise ValueError("invalid event")
        event["id"] = f"EVT-{event['timestamp'][:10].replace('-', '')}-{len(events)+1:03d}"
        events.append(event)
        tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
        try:
            with tmp:
                json.dump(data, tmp, indent=2, ensure_ascii=False)
                tmp.write("\n")
            os.replace(tmp.name, path)
        finally:
            pathlib.Path(tmp.name).unlink(missing_ok=True)


def execute_programmatic_reclaim(
    target_pids: List[int],
    triggered_sigs: List[str],
    procs: Dict[int, Dict[str, Any]],
    children: Dict[int, List[int]],
    managed_daemons: List[Dict[str, Any]],
    history_path: pathlib.Path,
    dry_run: bool = False,
    record_ledger: bool = True,
    reviewed: bool = False,
) -> Dict[str, Any]:
    """
    Deterministic, guardrail-enforced process reclamation:
    1. Filter targets through 5-layer protection guardrails
    2. Snapshot before-memory of affected root hosts and direct target processes
    3. Send SIGTERM after verifying PID command identity
    4. Wait 2.0s, re-sample process table & host memory
    5. Compute net reclaimed Footprint/RSS and atomically append to history.json
    """
    managed_pids = {p for d in managed_daemons for p in d.get("pids", [])}
    self_chain = get_self_ancestor_chain(procs)

    approved_pids: List[int] = []
    refused: List[Dict[str, Any]] = []
    seen: Set[int] = set()
    for pid in target_pids:
        if pid in seen:
            continue
        seen.add(pid)
        reason = is_pid_protected(pid, procs, managed_pids, self_chain)
        if reason is not None:
            refused.append({"pid": pid, "reason": reason, "args": procs.get(pid, {}).get("args", "")[:80]})
        else:
            approved_pids.append(pid)

    if reviewed and (refused or not approved_pids or any(
            not procs[p].get("birth") or process_sample(p)[1] != procs[p]["birth"] for p in approved_pids)):
        return {"status": "identity_changed", "refused": refused}
    if not approved_pids:
        return {
            "status": "noop",
            "approved_pids": [],
            "refused": refused,
            "reclaimed_footprint_mb": 0.0,
            "reclaimed_rss_mb": 0.0,
        }

    direct_fp = round(sum(procs[x]["footprint_mb"] for x in approved_pids if x in procs), 1)
    direct_rss = round(sum(procs[x]["rss_mb"] for x in approved_pids if x in procs), 1)
    freed_ports = sorted({pt for x in approved_pids if x in procs for pt in procs[x]["listen_ports"]})
    expected_args_prefix = {pid: procs[pid]["args"][:40] for pid in approved_pids if pid in procs}

    if dry_run:
        return {
            "status": "dry_run",
            "approved_pids": approved_pids,
            "refused": refused,
            "estimated_footprint_mb": direct_fp,
            "estimated_rss_mb": direct_rss,
            "ports_to_free": freed_ports,
        }

    signaled_pids: List[int] = []
    for pid in reversed(approved_pids):
        try:
            # Verify PID still runs the same command prefix before sending SIGTERM (PID-reuse guard)
            live_args = subprocess.check_output(
                ["ps", "-p", str(pid), "-o", "args="], text=True, stderr=subprocess.DEVNULL
            ).strip()
            exp_pref = expected_args_prefix.get(pid, "")
            if (live_args and exp_pref and live_args.startswith(exp_pref)
                    and (not procs[pid].get("birth") or process_sample(pid)[1] == procs[pid]["birth"])):
                os.kill(pid, signal.SIGTERM)
                signaled_pids.append(pid)
        except Exception:
            continue

    time.sleep(2.0)

    # Re-sample after 2.0s
    try:
        procs_after, children_after, _ = collect_processes(fast_only=True)
        if 1 not in procs_after or os.getpid() not in procs_after:
            raise ValueError("incomplete process snapshot")
    except (OSError, ValueError, subprocess.SubprocessError):
        ledger_status = "not_recorded"
        if record_ledger and reviewed and signaled_pids:
            try:
                append_history_event(history_path, {
                    "measurement": "host_delta_v2", "status": "verification_unknown",
                    "timestamp": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                    "target_host": "复测失败", "processes_cleaned": None, "host_delta_mb": None,
                })
                ledger_status = "recorded"
            except (OSError, ValueError):
                ledger_status = "write_failed"
        return {"status": "verification_unknown", "ledger_status": ledger_status, "signaled_pids": signaled_pids,
                "refused": refused, "reclaimed_footprint_mb": None, "reclaimed_rss_mb": None}
    terminated_pids = [p for p in signaled_pids if p not in procs_after]
    survived_pids = [p for p in signaled_pids if p in procs_after]

    candidates = {pt for pid in terminated_pids for pt in procs[pid]["listen_ports"]}
    freed_ports = []
    if candidates:
        try:
            listeners = subprocess.check_output(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-Fn"],
                                                timeout=3, text=True, stderr=subprocess.DEVNULL)
            busy = {line.rsplit(":", 1)[-1] for line in listeners.splitlines() if line.startswith("n")}
            if busy:
                freed_ports = sorted(pt for pt in candidates if pt.rsplit(":", 1)[-1] not in busy)
        except (OSError, subprocess.SubprocessError):
            pass

    # Compare only hosts with confirmed exits, using the original immutable snapshot.
    roots = sorted({find_root_ancestor(pid, procs) for pid in terminated_pids})
    before_ids, after_ids = set(), set()
    comparable = bool(roots)
    host_names = []
    for root in roots:
        host = procs[root]
        bundle = extract_app_bundle(host["args"])
        host_names.append(os.path.basename(bundle) if bundle else host["comm"])
        before = set(get_subtree_pids(root, children, procs))
        after = set(get_subtree_pids(root, children_after, procs_after))
        if (root not in procs_after or host.get("birth") != procs_after[root].get("birth") or host["args"] != procs_after[root]["args"]
                or (before - after).intersection(procs_after)):
            comparable = False
        before_ids.update(before)
        after_ids.update(after)

    def measured(snapshot, ids, key):
        if key == "footprint_mb" and any(not snapshot[i].get("footprint_known", True) for i in ids):
            return None
        return round(sum(snapshot[i][key] for i in ids), 1)

    terminated_direct_fp = measured(procs, terminated_pids, "footprint_mb")
    before_host_fp = measured(procs, before_ids, "footprint_mb") if comparable else None
    after_host_fp = measured(procs_after, after_ids, "footprint_mb") if comparable else None
    delta = None if None in (before_host_fp, after_host_fp) else round(before_host_fp - after_host_fp, 1)
    reclaimed_fp = max(0.0, delta) if delta is not None else None
    reclaimed_rss = max(0.0, round(measured(procs, before_ids, "rss_mb") -
                                   measured(procs_after, after_ids, "rss_mb"), 1)) if comparable else None
    skipped = sorted(set(approved_pids) - set(signaled_pids))
    status = "completed" if terminated_pids and not (skipped or refused or survived_pids) else (
        "partial" if terminated_pids else "not_terminated")
    ledger_event = None
    ledger_status = "not_recorded"
    if record_ledger and terminated_pids:
        now_dt = datetime.datetime.now().astimezone()
        ledger_event = {
            "measurement": "host_delta_v2",
            "status": status,
            "host_delta_mb": delta,
            "terminated_original_mb": terminated_direct_fp,
            "timestamp": now_dt.isoformat(timespec="seconds"),
            "target_host": ", ".join(host_names) or "Background Processes",
            "signatures_triggered": triggered_sigs or ["MANUAL_PID_RECLAIM"],
            "before_footprint_mb": before_host_fp,
            "after_footprint_mb": after_host_fp,
            "reclaimed_footprint_mb": reclaimed_fp,
            "reclaimed_rss_mb": reclaimed_rss,
            "processes_cleaned": len(terminated_pids),
            "ports_freed": freed_ports,
            "summary": f"程序化回收 {len(terminated_pids)} 个进程 (命中签名: {','.join(triggered_sigs) or '指定PID'})",
        }
        try:
            append_history_event(history_path, ledger_event)
            ledger_status = "recorded"
        except (OSError, ValueError):
            ledger_event = None
            ledger_status = "write_failed"

    return {
        "status": status,
        "skipped_pids": skipped,
        "host_delta_mb": delta,
        "ledger_status": ledger_status,
        "terminated_original_mb": terminated_direct_fp,
        "signaled_pids": signaled_pids,
        "terminated_pids": terminated_pids,
        "survived_pids": survived_pids,
        "refused": refused,
        "ports_freed": freed_ports,
        "before_host_footprint_mb": before_host_fp,
        "after_host_footprint_mb": after_host_fp,
        "reclaimed_footprint_mb": reclaimed_fp,
        "reclaimed_rss_mb": reclaimed_rss,
        "ledger_event": ledger_event,
    }


def mutate_ecosystem_mcp_config(
    spec: str,
    enable: bool,
    sig_data: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Programmatically enable or disable stdio MCP servers across mainstream AI tools.
    spec format: "<tool_or_all>:<mcp1,mcp2>" e.g. "all:pencil,magpie-artifacts" or "cursor:pencil"
    """
    if ":" not in spec:
        raise ValueError("参数格式应为 <tool_or_all>:<mcp1,mcp2>，例如 all:pencil,magpie-artifacts")
    tool_filter, mcp_str = spec.split(":", 1)
    tool_filter = tool_filter.strip().lower()
    target_mcps = [x.strip() for x in mcp_str.split(",") if x.strip()]
    results: List[Dict[str, Any]] = []

    for item in sig_data.get("mcp_config_registry", []):
        tool_name = item["tool"]
        if tool_filter != "all" and tool_filter not in tool_name.lower():
            continue
        p = pathlib.Path(os.path.expanduser(item["path"]))
        if not p.exists():
            continue
        fmt = item["format"]
        changed: List[str] = []
        if fmt == "json_mcp_servers":
            raw = p.read_text(encoding="utf-8")
            data = json.loads(raw)
            active = data.setdefault("mcpServers", {})
            disabled = data.setdefault("_disabled_mcpServers", {})
            for m in target_mcps:
                if not enable and m in active:
                    disabled[m] = active.pop(m)
                    changed.append(m)
                elif enable and m in disabled:
                    active[m] = disabled.pop(m)
                    changed.append(m)
            if changed:
                out_str = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
                json.loads(out_str)
                p.write_text(out_str, encoding="utf-8")
        elif fmt == "toml_codex":
            raw = p.read_text(encoding="utf-8")
            lines = raw.splitlines()
            cur_sec = None
            new_lines = []
            handled_in_sec: Set[str] = set()
            for idx, line in enumerate(lines):
                m_sec = re.match(r"^\[mcp_servers\.([^\.\]]+)\]\s*$", line.strip())
                if m_sec:
                    cur_sec = m_sec.group(1).strip('"')
                    new_lines.append(line)
                    continue
                elif line.strip().startswith("["):
                    if cur_sec in target_mcps and cur_sec not in handled_in_sec:
                        new_lines.append(f"enabled = {'true' if enable else 'false'}")
                        handled_in_sec.add(cur_sec)
                        changed.append(cur_sec)
                    cur_sec = None
                if cur_sec in target_mcps and re.match(r"^enabled\s*=", line.strip()):
                    new_lines.append(f"enabled = {'true' if enable else 'false'}")
                    handled_in_sec.add(cur_sec)
                    if cur_sec not in changed:
                        changed.append(cur_sec)
                else:
                    new_lines.append(line)
            if cur_sec in target_mcps and cur_sec not in handled_in_sec:
                new_lines.append(f"enabled = {'true' if enable else 'false'}")
                changed.append(cur_sec)
            if changed:
                out_str = "\n".join(new_lines) + "\n"
                tomllib.loads(out_str)
                p.write_text(out_str, encoding="utf-8")
        results.append(
            {
                "tool": tool_name,
                "config_path": item["path"],
                "action": "enabled" if enable else "disabled",
                "changed_mcps": changed,
            }
        )
    return results


def load_history_summary(history_path: pathlib.Path, sig_count: int) -> Dict[str, Any]:
    if not history_path.exists():
        return {
            "total_events": 0,
            "lifetime_footprint_mb": 0.0,
            "lifetime_footprint_gb": 0.0,
            "lifetime_rss_mb": 0.0,
            "lifetime_processes_cleaned": 0,
            "lifetime_ports_freed": 0,
            "signature_count": sig_count,
            "recent_events": [],
        }
    try:
        data = json.loads(history_path.read_text(encoding="utf-8"))
        events = data["events"]
        if not isinstance(events, list):
            raise ValueError("invalid events")
        measured = [e for e in events if e.get("measurement") == "host_delta_v2"]
        fp_mb = round(sum(float(e.get("reclaimed_footprint_mb") or 0) for e in measured), 1)
        rss_mb = round(sum(float(e.get("reclaimed_rss_mb") or 0) for e in measured), 1)
        procs = sum(int(e.get("processes_cleaned") or 0) for e in events)
        ports = sum(len(e.get("ports_freed", [])) for e in events)
        return {
            "total_events": len(events),
            "lifetime_footprint_mb": fp_mb,
            "lifetime_footprint_gb": round(fp_mb / 1024.0, 2),
            "lifetime_rss_mb": rss_mb,
            "lifetime_processes_cleaned": procs,
            "lifetime_ports_freed": ports,
            "signature_count": sig_count,
            "unknown_events": sum(e.get("host_delta_mb") is None for e in measured),
            "legacy_events": len(events) - len(measured),
            "recent_events": events[-50:][::-1],
        }
    except Exception:
        return {
            "history_unavailable": True,
            "total_events": 0,
            "lifetime_footprint_mb": 0.0,
            "lifetime_footprint_gb": 0.0,
            "lifetime_rss_mb": 0.0,
            "lifetime_processes_cleaned": 0,
            "lifetime_ports_freed": 0,
            "signature_count": sig_count,
            "recent_events": [],
        }


def print_markdown_report(report: Dict[str, Any]) -> None:
    hist = report.get("lifetime_stats", {})
    if hist.get("history_unavailable"):
        print("历史记录不可用，未按空账本处理。")
    if hist and hist.get("total_events", 0) > 0:
        print("## 0. 守护者累计战果 (Lifetime Guardian Stats)")
        print(
            f"- **累计宿主下降量 (仅新口径)**: **{hist['lifetime_footprint_gb']} GB** ({hist['lifetime_footprint_mb']} MB) | "
            f"**累计释放 RSS**: **{round(hist['lifetime_rss_mb']/1024.0, 2)} GB** ({hist['lifetime_rss_mb']} MB)"
        )
        print(
            f"- **累计清理僵尸/冗余进程**: **{hist['lifetime_processes_cleaned']} 个** | "
            f"**累计释放被占端口**: **{hist['lifetime_ports_freed']} 个** | "
            f"**累计执行优化**: **{hist['total_events']} 次** | "
            f"**已进化签名规则**: **{hist['signature_count']} 条**\n"
        )

    sys_mem = report["system_memory"]
    strat = report["adaptive_strategy"]
    fs_info = report.get("fseventsd_watchdog")
    fs_str = (
        f" | **fseventsd 看门狗**: `{fs_info['status']}` ({fs_info['footprint_mb']} MB, CPU {fs_info['cpu']}%)"
        if fs_info
        else ""
    )
    print("## 1. 本机画像与动态策略 (Machine Profile & Adaptive Strategy)")
    actual_fp_gb = report.get("total_process_footprint_gb", 0.0)
    wired_comp_gb = round(sys_mem.get("wired_gb", 0.0) + sys_mem.get("compressed_mb", 0.0) / 1024.0, 2)
    rep_used_gb = sys_mem.get("reported_used_gb", 0.0)
    free = sys_mem.get("free_percentage")
    free_text = f"{free}%" if free is not None else "未知"
    print(f"- **已采样进程实占**: {actual_fp_gb} GB")
    if rep_used_gb:
        print(f"- **系统估算已用**: {rep_used_gb} GB | 锁定与压缩 {wired_comp_gb} GB（统计范围可能交叉）")
    print(f"- **系统空闲比例 (memory_pressure)**: {free_text}{fs_str}")
    print(
        f"- **内核采样引擎**: `libproc (proc_pid_rusage)` 直读 **{report.get('libproc_sampled_count', 0)}** 个进程 | "
        f"全机扫描耗时 **{report.get('scan_duration_ms', 0)} ms**"
    )
    print(f"- **启用策略档位**: `{strat['mode']}` — **{strat['label']}**")
    print(f"- **判定依据**: {strat['reason']}")
    print(f"- **执行尺度**: {strat['policy']}\n")

    print("## 2. Top 进程树排行（按活动监视器 Footprint 聚合）")
    print("| 根 PID | 应用 / 真实引擎身份 | Footprint (活动监视器) | RSS | 子进程数 | 运行时长 |")
    print("| --- | --- | --- | --- | --- | --- |")
    for t in report["top_trees"]:
        ident = t["actual_engine"]
        if t["bundle_id"]:
            ident += f" (`{t['bundle_id']}`)"
        print(
            f"| `{t['root_pid']}` | {ident} | **{t['footprint_mb']:.1f} MB** | {t['rss_mb']:.1f} MB | {t['proc_count']} | `{t['etime']}` |"
        )
    print()

    cli_sessions = report.get("cli_agent_sessions", [])
    if cli_sessions:
        print(f"## 3. 活跃 CLI Agent 会话穿透识别（共 {len(cli_sessions)} 个）")
        print("| CLI Agent 类型 | 会话 PID | 所属宿主/终端 | Footprint (含子树) | RSS (含子树) | 子进程数 | 运行时长 |")
        print("| --- | --- | --- | --- | --- | --- | --- |")
        for s in cli_sessions:
            print(
                f"| **{s['agent_type']}** | `{s['session_pid']}` | `{s['root_host'][:45]}` | **{s['footprint_mb']} MB** | {s['rss_mb']} MB | {s['subtree_procs']} | `{s['etime']}` |"
            )
        print()

    mcp_audit = report.get("ecosystem_mcp_audit", [])
    if mcp_audit:
        print("## 4. 全生态 AI 工具 MCP 配置全景审计（防多会话 N×M 膨胀）")
        print("| 工具名称 | 配置文件 | 已启用本地 stdio MCP（每会话派生进程） | 已禁用 stdio MCP | 远程 HTTP/SSE MCP（零本地进程） | 膨胀风险 |")
        print("| --- | --- | --- | --- | --- | --- |")
        for m in mcp_audit:
            en_s = ", ".join(f"`{x}`" for x in m["enabled_stdio_mcps"]) or "-"
            dis_s = ", ".join(f"`{x}`" for x in m["disabled_stdio_mcps"]) or "-"
            rem_s = ", ".join(f"`{x}`" for x in m["remote_url_mcps"]) or "-"
            print(
                f"| **{m['tool']}** | `{m['config_path']}` | {en_s} | {dis_s} | {rem_s} | `{m['bloat_risk']}` |"
            )
        print()

    findings = report["findings"]
    print(f"## 5. 命中签名规则的可优化项（共 {len(findings)} 项，已按 PID 去重）")
    if not findings:
        print("- 当前未发现命中已知滥用签名的冗余开发服务、测试残留或重复 MCP 进程。\n")
    else:
        total_reclaim_fp = sum(f["footprint_mb"] for f in findings)
        total_reclaim_rss = sum(f["rss_mb"] for f in findings)
        print(
            f"> **预计可安全释放合计**: Footprint **{total_reclaim_fp:.1f} MB** / RSS **{total_reclaim_rss:.1f} MB**\n"
        )
        for idx, f in enumerate(findings, 1):
            print(
                f"### [{idx}] `{f['signature_id']}` {f['title']} (Confidence: `{f.get('confidence', 'HIGH')}`)"
            )
            print(
                f"- **占用内存**: Footprint **{f['footprint_mb']} MB** | RSS **{f['rss_mb']} MB**"
            )
            print(f"- **涉及 PID**: `{f['pids']}`")
            if "cwd" in f and f["cwd"] != "unknown":
                print(f"- **工作目录 (CWD)**: `{f['cwd']}`")
            if "ports" in f and f["ports"]:
                print(f"- **监听端口**: `{', '.join(f['ports'])}`")
            if "etime" in f:
                print(f"- **运行时长**: `{f['etime']}`")
            if "root_host" in f:
                print(f"- **所属宿主**: `{f['root_host']}`")
            if "args" in f:
                print(f"- **启动命令**: `{f['args'][:140]}`")
            if "subtree_summary" in f:
                for line in f["subtree_summary"]:
                    print(f"  - `{line}`")
            print(f"- **处置建议**: {f['advice']}")
            if f.get("question_for_user"):
                print(f"- **待向用户确认**: **{f['question_for_user']}**\n")

    daemons = report.get("managed_launch_agents", [])
    if daemons:
        print(f"## 6. 已识别的用户级 LaunchAgents 常驻后台服务（共 {len(daemons)} 项，自动白名单保护）")
        print("| LaunchAgent Label | 涉及 PID | Footprint | RSS | 监听端口 | 运行时长 |")
        print("| --- | --- | --- | --- | --- | --- |")
        for d in daemons:
            ports_str = ", ".join(d["ports"]) if d["ports"] else "-"
            print(
                f"| `{d['label']}` | `{d['pids']}` | {d['footprint_mb']:.1f} MB | {d['rss_mb']:.1f} MB | `{ports_str}` | `{d['etime']}` |"
            )
        print()


def main() -> None:
    t_start = time.time()
    parser = argparse.ArgumentParser(description="Mac Memory Guardian Inspector & Programmatic Reclaimer")
    parser.add_argument("--panel", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--reviewed", help=argparse.SUPPRESS)
    parser.add_argument("--json", action="store_true", help="Output structured JSON report")
    parser.add_argument("--fast", action="store_true", help="Pure libproc kernel sampling (~80ms, skip top fallback for root processes)")
    parser.add_argument("--inspect-root", type=int, default=None, help="Deeply inspect a specific root PID subtree")
    parser.add_argument(
        "--reclaim-sigs",
        default=None,
        help="Preview signature IDs or ALL with --dry-run. Signatures alone never authorize termination.",
    )
    parser.add_argument(
        "--reclaim-pids",
        default=None,
        help="Comma-separated specific PIDs to programmatically reclaim after user confirmation",
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview programmatic reclaim targets and guardrails without sending SIGTERM")
    parser.add_argument("--no-ledger", action="store_true", help="Skip appending to history.json (useful for synthetic tests)")
    parser.add_argument(
        "--disable-mcp",
        default=None,
        help="Programmatically disable stdio MCPs: <tool_or_all>:<mcp1,mcp2> (e.g. all:pencil,magpie-artifacts)",
    )
    parser.add_argument(
        "--enable-mcp",
        default=None,
        help="Programmatically re-enable stdio MCPs: <tool_or_all>:<mcp1,mcp2>",
    )
    default_sig = pathlib.Path(__file__).resolve().parent / "signatures.json"
    if not default_sig.exists():
        default_sig = pathlib.Path(__file__).resolve().parent.parent / "references" / "signatures.json"
    parser.add_argument(
        "--signatures",
        default=str(default_sig),
        help="Path to signatures.json",
    )
    parser.add_argument(
        "--history",
        default=str(pathlib.Path.home() / ".mac-memory-guardian" / "history.json"),
        help="Path to persistent savings ledger history.json",
    )
    args = parser.parse_args()

    if args.panel and not args.json:
        parser.error("--panel requires --json")
    if args.reviewed is not None and (not args.reviewed or args.reclaim_sigs or args.reclaim_pids
                                      or args.enable_mcp or args.disable_mcp):
        parser.error("Reviewed actions cannot be mixed with other selectors or configuration changes")
    if args.reclaim_sigs and args.reclaim_pids:
        parser.error("Select signature preview or explicitly confirmed PIDs separately")
    if args.dry_run and (args.enable_mcp or args.disable_mcp):
        parser.error("MCP configuration changes cannot be combined with --dry-run")

    sig_path = pathlib.Path(args.signatures)
    sig_data = json.loads(sig_path.read_text(encoding="utf-8")) if sig_path.exists() else {}
    sig_count = len(sig_data.get("signatures", []))
    history_path = pathlib.Path(args.history)

    mcp_mutations: List[Dict[str, Any]] = []
    if args.disable_mcp:
        mcp_mutations.extend(mutate_ecosystem_mcp_config(args.disable_mcp, enable=False, sig_data=sig_data))
    if args.enable_mcp:
        mcp_mutations.extend(mutate_ecosystem_mcp_config(args.enable_mcp, enable=True, sig_data=sig_data))

    sys_mem = get_system_memory()
    strategy = compute_adaptive_strategy(sys_mem)
    launch_agents = load_registered_launch_agents()
    procs, children, libproc_hits = collect_processes(fast_only=args.fast)
    enrich_lsof_context(procs)
    findings, managed_daemons = evaluate_signatures(procs, children, sig_data, launch_agents, strategy)

    reclaim_result: Optional[Dict[str, Any]] = None
    if args.reviewed or args.reclaim_sigs or args.reclaim_pids:
        target_pids: List[int] = []
        triggered_sigs: List[str] = []
        if args.reclaim_sigs:
            req_sigs = {s.strip().upper() for s in args.reclaim_sigs.split(",") if s.strip()}
            for f in findings:
                if "ALL" in req_sigs or f["signature_id"] in req_sigs:
                    # A finding describes a group, not the user's choice of instances.
                    # No current signature is authorized for unattended termination.
                    if args.dry_run:
                        target_pids.extend(f.get("pids", []))
                    if f["signature_id"] not in triggered_sigs:
                        triggered_sigs.append(f["signature_id"])
        if args.reclaim_pids:
            for p_str in args.reclaim_pids.split(","):
                if p_str.strip().isdigit():
                    target_pids.append(int(p_str.strip()))

        if args.reviewed:
            attach_decisions(findings, procs, children, managed_daemons)
            target_pids = resolve_decision(findings, args.reviewed)
        reclaim_result = execute_programmatic_reclaim(
            reviewed=bool(args.reviewed),
            target_pids=target_pids,
            triggered_sigs=triggered_sigs,
            procs=procs,
            children=children,
            managed_daemons=managed_daemons,
            history_path=history_path,
            dry_run=args.dry_run,
            record_ledger=not args.no_ledger,
        )
        if args.reclaim_sigs and triggered_sigs and not args.dry_run:
            reclaim_result["status"] = "confirmation_required"
            reclaim_result["pending_signatures"] = triggered_sigs
        # Refresh snapshot after actual reclaim
        if not args.dry_run and reclaim_result.get("signaled_pids") and reclaim_result["status"] != "verification_unknown":
            sys_mem = get_system_memory()
            strategy = compute_adaptive_strategy(sys_mem)
            procs, children, libproc_hits = collect_processes(fast_only=args.fast)
            enrich_lsof_context(procs)
            findings, managed_daemons = evaluate_signatures(procs, children, sig_data, launch_agents, strategy)

    enrich_findings(findings, procs)
    attach_decisions(findings, procs, children, managed_daemons)
    lifetime_stats = load_history_summary(history_path, sig_count)
    total_proc_fp_gb = round(sum(p["footprint_mb"] for p in procs.values()) / 1024.0, 2)
    if args.panel:
        # The menu panel consumes decision units, not raw commands, configuration
        # paths, CLI session data or the legacy process-tree report.
        fields = ("signature_id", "requires_user_confirmation", "title", "question_for_user",
                  "advice", "decision", "units")
        findings = [{k: f[k] for k in fields if k in f} for f in findings]
        top_trees, cli_sessions, mcp_audit, managed_daemons = [], [], [], []
        ai_telemetry = root_inspection = fseventsd_info = None
    else:
        fseventsd_info = inspect_fseventsd(procs)
        top_trees = summarize_top_trees(procs, children, sig_data)
        cli_sessions = detect_cli_agent_sessions(procs, children, sig_data)
        mcp_audit = audit_ecosystem_mcp_configs(sig_data)
        root_inspection = inspect_root_tree(args.inspect_root, procs, children) if args.inspect_root else None
        ai_telemetry = build_ai_ecosystem_telemetry(
            procs=procs,
            children=children,
            sig_data=sig_data,
            launch_agents=launch_agents,
            cli_sessions=cli_sessions,
            mcp_audit=mcp_audit,
        )

    usage = application_usage(procs, children, sig_data)
    scan_ms = int((time.time() - t_start) * 1000)
    report = {
        "lifetime_stats": lifetime_stats,
        "system_memory": sys_mem,
        "total_process_footprint_gb": total_proc_fp_gb,
        "adaptive_strategy": strategy,
        "fseventsd_watchdog": fseventsd_info,
        "libproc_sampled_count": libproc_hits,
        "scan_duration_ms": scan_ms,
        "signature_version": sig_data.get("schema_version", "unknown"),
        "signature_count": sig_count,
        "mcp_mutations": mcp_mutations,
        "reclaim_result": reclaim_result,
        "top_trees": top_trees,
        "application_usage": usage,
        "cli_agent_sessions": cli_sessions,
        "ecosystem_mcp_audit": mcp_audit,
        "ai_ecosystem_telemetry": ai_telemetry,
        "findings": findings,
        "managed_launch_agents": managed_daemons,
        "root_inspection": root_inspection,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if mcp_mutations:
            print("## [程序化配置更新结果]")
            for m in mcp_mutations:
                print(f"- **{m['tool']}** (`{m['config_path']}`): `{m['action']}` -> `{m['changed_mcps']}`")
            print()
        if reclaim_result:
            print("## [程序化内存回收执行回执]")
            print(
                f"- **执行状态**: `{reclaim_result['status']}` | "
                f"**成功终止 PID**: `{reclaim_result.get('terminated_pids', [])}` | "
                f"**未退出 PID**: `{reclaim_result.get('survived_pids', [])}`"
            )
            if reclaim_result.get("pending_signatures"):
                print("- 以下规则需要逐项确认，未停止任何进程：" + ", ".join(reclaim_result["pending_signatures"]))
            if reclaim_result.get("refused"):
                print(f"- **安全护栏拦截 (拒绝触碰)**: `{reclaim_result['refused']}`")
            print(
                f"- **宿主下降量**: Footprint **{reclaim_result.get('reclaimed_footprint_mb', 0.0)} MB** / "
                f"RSS **{reclaim_result.get('reclaimed_rss_mb', 0.0)} MB** | "
                f"**已核验释放端口**: `{reclaim_result.get('ports_freed', [])}`"
            )
            if reclaim_result.get("ledger_status") == "write_failed":
                print("- 账本写入失败，原文件未覆盖。")
            if reclaim_result.get("ledger_event"):
                print(f"- **已自动记入历史账本**: `{reclaim_result['ledger_event']['id']}`\n")
        print_markdown_report(report)


if __name__ == "__main__":
    main()
