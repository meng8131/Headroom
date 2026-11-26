# Headroom

**Reclaim the memory your AI coding agents, IDEs, and background dev servers left running on macOS.**

Headroom is a native, lightweight macOS MenuBar application and deterministic CLI engine designed for the AI-native development era.

## Key Capabilities

1. **100% Reconciled macOS Memory Accounting (`libproc` + `vm_stat`)**:
   - Reads kernel `ri_phys_footprint` across 800+ processes in `<450ms` via `libSystem.B.dylib` (`proc_pid_rusage`);
   - Reconciles the gap between Activity Monitor's reported `App Memory` and actual process footprints by exposing the **`MADV_FREE` Zero-Latency Reusable Pool**.
2. **AI-Era Process & Ecosystem Governance (`AI 专项`)**:
   - **AI Host Breakdown**: Separates Core UI memory from spawned tool/sandbox workloads across OpenAI Codex (`ChatGPT.app`), Claude Code CLI, Claude Desktop, Cursor, VS Code, Windsurf, Zed, and BrowserOS;
   - **Spawned Dev Servers & Test Runners**: Detects duplicate multi-port dev servers (`Port-Drift`), idle Playwright test-servers, and CUA/REPL sandboxes;
   - **Orphan Ghost Attribution (`👻`)**: Traces `PPID=1` orphaned processes back to the exited AI session via environment markers (`CLAUDECODE`, `CODEX_HOME`, `CURSOR_TRACE_ID`, `VSCODE_PID`) and flags deleted working directories (`Deleted CWD`);
   - **Cross-Tool MCP Switchboard**: Audits and toggles local `stdio` MCP servers vs. zero-overhead remote `HTTP/SSE` MCPs across Codex, Claude Code, Cursor, Claude Desktop, and Windsurf.
3. **5-Layer Programmatic Safety Guardrails & Lifetime Savings Ledger**:
   - Protects macOS system daemons, registered `LaunchAgents`, root `.app` windows, and active agent chains;
   - Verifies process identity before sending `SIGTERM` and records net reclaimed memory into `~/.mac-memory-guardian/history.json`.

## Build & Run

```bash
# Run CLI inspector directly
python3 engine/inspect_memory.py --fast

# Build macOS MenuBar app (.app and .dmg)
cd apps/mygo-guardian
go run github.com/egoist/mygo/cmd/mygo@latest build -skip-build-command .
```

## Documentation

- [Product Requirements (PRD.md)](PRD.md)
- [Design Specification (DESIGN.md)](DESIGN.md)
- [Technical Architecture (TECH.md)](TECH.md)
- [Case Ledger & Signature Evolution (engine/case-ledger.md)](engine/case-ledger.md)
