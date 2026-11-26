// MemoryGuardian MyGo v4.0 — Native WKWebView + VibrancyGlass + Real AppKit Icons
package main

import (
	"bytes"
	"embed"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"image"
	"image/color"
	"image/draw"
	"image/png"
	"io/fs"
	"log"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"

	"github.com/egoist/mygo"
)

//go:embed web
var embeddedWeb embed.FS

func resolveEngineScript() string {
	if exe, err := os.Executable(); err == nil {
		exeDir := filepath.Dir(exe)
		candidates := []string{
			filepath.Join(exeDir, "..", "Resources", "engine", "inspect_memory.py"),
			filepath.Join(exeDir, "..", "Resources", "inspect_memory.py"),
			filepath.Join(exeDir, "..", "..", "engine", "inspect_memory.py"),
		}
		for _, c := range candidates {
			if _, err := os.Stat(c); err == nil {
				return c
			}
		}
	}
	if wd, err := os.Getwd(); err == nil {
		for _, c := range []string{
			filepath.Join(wd, "engine", "inspect_memory.py"),
			filepath.Join(wd, "..", "..", "engine", "inspect_memory.py"),
		} {
			if _, err := os.Stat(c); err == nil {
				return c
			}
		}
	}
	return "engine/inspect_memory.py"
}

type lifetimeStats struct {
	TotalEvents              int     `json:"total_events"`
	LifetimeFootprintGB      float64 `json:"lifetime_footprint_gb"`
	LifetimeFootprintMB      float64 `json:"lifetime_footprint_mb"`
	LifetimeRssMB            float64 `json:"lifetime_rss_mb"`
	LifetimeProcessesCleaned int     `json:"lifetime_processes_cleaned"`
	LifetimePortsFreed       int     `json:"lifetime_ports_freed"`
	SignatureCount           int     `json:"signature_count"`
}

type systemMemory struct {
	TotalRamGB     float64 `json:"total_ram_gb"`
	ReportedUsedGB float64 `json:"reported_used_gb"`
	AppMemoryGB    float64 `json:"app_memory_gb"`
	WiredGB        float64 `json:"wired_gb"`
	CachedFilesGB  float64 `json:"cached_files_gb"`
	FreePercentage int     `json:"free_percentage"`
	CompressedMB   float64 `json:"compressed_mb"`
}

type adaptiveStrategy struct {
	Mode   string `json:"mode"`
	Label  string `json:"label"`
	Reason string `json:"reason"`
}

type fseventsdWatchdog struct {
	FootprintMB float64 `json:"footprint_mb"`
	CPU         float64 `json:"cpu"`
	Status      string  `json:"status"`
}

type topTree struct {
	RootPID      int     `json:"root_pid"`
	BundlePath   string  `json:"bundle_path"`
	ActualEngine string  `json:"actual_engine"`
	BundleID     string  `json:"bundle_id"`
	FootprintMB  float64 `json:"footprint_mb"`
	RssMB        float64 `json:"rss_mb"`
	ProcCount    int     `json:"proc_count"`
	Etime        string  `json:"etime"`
	IconDataURL  string  `json:"icon_data_url,omitempty"`
}

type finding struct {
	SignatureID string   `json:"signature_id"`
	Title       string   `json:"title"`
	Severity    string   `json:"severity"`
	Confidence  string   `json:"confidence"`
	FootprintMB float64  `json:"footprint_mb"`
	RssMB       float64  `json:"rss_mb"`
	PIDs        []int    `json:"pids"`
	CWD         string   `json:"cwd"`
	Ports       []string `json:"ports"`
	Etime       string   `json:"etime"`
	Advice      string   `json:"advice"`
}

type mcpAudit struct {
	Tool              string   `json:"tool"`
	ConfigPath        string   `json:"config_path"`
	EnabledStdioMCPs  []string `json:"enabled_stdio_mcps"`
	DisabledStdioMCPs []string `json:"disabled_stdio_mcps"`
	RemoteURLMCPs     []string `json:"remote_url_mcps"`
	BloatRisk         string   `json:"bloat_risk"`
	LivePIDs          []int    `json:"live_pids"`
	LiveFootprintMB   float64  `json:"live_footprint_mb"`
}

type hostReclaimItem struct {
	ID          string  `json:"id"`
	Label       string  `json:"label"`
	ActionLabel string  `json:"action_label"`
	FootprintMB float64 `json:"footprint_mb"`
	PIDs        []int   `json:"pids"`
}

type reclaimResult struct {
	ReclaimedFootprintMB float64 `json:"reclaimed_footprint_mb"`
	TerminatedPIDs       []int   `json:"terminated_pids"`
}

type aiDevService struct {
	UnitPID     int      `json:"unit_pid"`
	PIDs        []int    `json:"pids"`
	Project     string   `json:"project"`
	CWD         string   `json:"cwd"`
	Ports       []string `json:"ports"`
	SpawnedBy   string   `json:"spawned_by"`
	IsOrphan    bool     `json:"is_orphan"`
	FootprintMB float64  `json:"footprint_mb"`
	RssMB       float64  `json:"rss_mb"`
	CPU         float64  `json:"cpu"`
	Etime       string   `json:"etime"`
	PortDrift   bool     `json:"port_drift"`
	Status      string   `json:"status"`
	Command     string   `json:"command"`
}

type aiTestRunner struct {
	PID         int     `json:"pid"`
	PIDs        []int   `json:"pids"`
	Kind        string  `json:"kind"`
	Host        string  `json:"host"`
	CWD         string  `json:"cwd"`
	FootprintMB float64 `json:"footprint_mb"`
	RssMB       float64 `json:"rss_mb"`
	CPU         float64 `json:"cpu"`
	Etime       string  `json:"etime"`
	IsStale     bool    `json:"is_stale"`
	Command     string  `json:"command"`
}

type aiGhostProcess struct {
	PID         int     `json:"pid"`
	PIDs        []int   `json:"pids"`
	GhostOrigin string  `json:"ghost_origin"`
	CWD         string  `json:"cwd"`
	CWDDeleted  bool    `json:"cwd_deleted"`
	FootprintMB float64 `json:"footprint_mb"`
	RssMB       float64 `json:"rss_mb"`
	Etime       string  `json:"etime"`
	Command     string  `json:"command"`
}

type aiActiveHost struct {
	RootPID             int               `json:"root_pid"`
	BundlePath          string            `json:"bundle_path"`
	Name                string            `json:"name"`
	Role                string            `json:"role"`
	TotalFootprintMB    float64           `json:"total_footprint_mb"`
	CoreUIFootprintMB   float64           `json:"core_ui_footprint_mb"`
	WorkloadFootprintMB float64           `json:"workload_footprint_mb"`
	TotalRssMB          float64           `json:"total_rss_mb"`
	ProcCount           int               `json:"proc_count"`
	WorkloadProcCount   int               `json:"workload_proc_count"`
	Etime               string            `json:"etime"`
	ReclaimableMB       float64           `json:"reclaimable_mb"`
	ReclaimablePIDs     []int             `json:"reclaimable_pids"`
	ReclaimableItems    []hostReclaimItem `json:"reclaimable_items"`
	IconDataURL         string            `json:"icon_data_url,omitempty"`
}

type aiEcosystemTelemetry struct {
	SpawnedDevServices    []aiDevService   `json:"spawned_dev_services"`
	TestAndSandboxRunners []aiTestRunner   `json:"test_and_sandbox_runners"`
	OrphanGhostProcesses  []aiGhostProcess `json:"orphan_ghost_processes"`
	ActiveAIHosts         []aiActiveHost   `json:"active_ai_hosts"`
	MCPConfigAudit        []mcpAudit       `json:"mcp_config_audit"`
}

type guardianReport struct {
	LifetimeStats           lifetimeStats         `json:"lifetime_stats"`
	SystemMemory            systemMemory          `json:"system_memory"`
	TotalProcessFootprintGB float64               `json:"total_process_footprint_gb"`
	AdaptiveStrategy        adaptiveStrategy      `json:"adaptive_strategy"`
	FseventsdWatchdog       *fseventsdWatchdog    `json:"fseventsd_watchdog"`
	ScanDurationMS          int                   `json:"scan_duration_ms"`
	LibprocSampledCount     int                   `json:"libproc_sampled_count"`
	TopTrees                []topTree             `json:"top_trees"`
	Findings                []finding             `json:"findings"`
	EcosystemMCPAudit       []mcpAudit            `json:"ecosystem_mcp_audit"`
	AIEcosystemTelemetry    *aiEcosystemTelemetry `json:"ai_ecosystem_telemetry"`
	ReclaimResult           *reclaimResult        `json:"reclaim_result"`
}

type GuardianService struct {
	app *guardianApp
}

func (g *GuardianService) Scan() (*guardianReport, error) {
	return g.app.runEngineCommand("--fast", "--json")
}

func (g *GuardianService) Reclaim(sigID string) (*guardianReport, error) {
	return g.app.runEngineCommand("--fast", "--reclaim-sigs", sigID, "--json")
}

func (g *GuardianService) ReclaimPIDs(pidsCSV string) (*guardianReport, error) {
	return g.app.runEngineCommand("--fast", "--reclaim-pids", pidsCSV, "--json")
}

func (g *GuardianService) ToggleMCP(toolName string, mcpName string, enable bool, killPIDsCSV string) (*guardianReport, error) {
	flag := "--disable-mcp"
	if enable {
		flag = "--enable-mcp"
	}
	spec := fmt.Sprintf("%s:%s", toolName, mcpName)
	if !enable && killPIDsCSV != "" {
		return g.app.runEngineCommand("--fast", flag, spec, "--reclaim-pids", killPIDsCSV, "--json")
	}
	return g.app.runEngineCommand("--fast", flag, spec, "--json")
}

func (g *GuardianService) Quit() {
	mygo.App.Quit()
}

type guardianApp struct {
	win       *mygo.Window
	tray      *mygo.Tray
	quitting  bool
	iconMu    sync.Mutex
	iconCache map[string]string
}

func findPythonBin() string {
	for _, p := range []string{"/opt/homebrew/bin/python3", "/usr/bin/python3"} {
		if _, err := os.Stat(p); err == nil {
			return p
		}
	}
	return "python3"
}

func (s *guardianApp) resolveIconDataURL(bundlePath string) string {
	if bundlePath == "" {
		return ""
	}
	s.iconMu.Lock()
	if s.iconCache == nil {
		s.iconCache = make(map[string]string)
	}
	if cached, ok := s.iconCache[bundlePath]; ok {
		s.iconMu.Unlock()
		return cached
	}
	s.iconMu.Unlock()

	pngBytes, err := mygo.Shell.FileIcon(bundlePath, 64)
	dataURL := ""
	if err == nil && len(pngBytes) > 0 {
		dataURL = "data:image/png;base64," + base64.StdEncoding.EncodeToString(pngBytes)
	}
	s.iconMu.Lock()
	s.iconCache[bundlePath] = dataURL
	s.iconMu.Unlock()
	return dataURL
}

func (s *guardianApp) runEngineCommand(extraArgs ...string) (*guardianReport, error) {
	args := append([]string{resolveEngineScript()}, extraArgs...)
	cmd := exec.Command(findPythonBin(), args...)
	cmd.Env = append(os.Environ(), "PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin")
	out, err := cmd.Output()
	if err != nil {
		return nil, err
	}
	var parsed guardianReport
	if err := json.Unmarshal(out, &parsed); err != nil {
		return nil, err
	}
	for i := range parsed.TopTrees {
		bp := parsed.TopTrees[i].BundlePath
		if bp == "" && strings.HasPrefix(parsed.TopTrees[i].ActualEngine, "/") {
			bp = "/System/Library/CoreServices/Finder.app"
			parsed.TopTrees[i].ActualEngine = "macOS Core Services"
		}
		parsed.TopTrees[i].IconDataURL = s.resolveIconDataURL(bp)
	}
	if parsed.AIEcosystemTelemetry != nil {
		for i := range parsed.AIEcosystemTelemetry.ActiveAIHosts {
			bp := parsed.AIEcosystemTelemetry.ActiveAIHosts[i].BundlePath
			parsed.AIEcosystemTelemetry.ActiveAIHosts[i].IconDataURL = s.resolveIconDataURL(bp)
		}
	}
	s.updateTrayFromReport(&parsed)
	return &parsed, nil
}

func (s *guardianApp) updateTrayFromReport(r *guardianReport) {
	if s.tray == nil || r == nil {
		return
	}
	fp := fmt.Sprintf("%4.1fG", r.TotalProcessFootprintGB)
	var rec float64
	for _, f := range r.Findings {
		rec += f.FootprintMB
	}
	title := strings.ReplaceAll(fp, " ", "\u2007")
	if rec >= 100 {
		title += fmt.Sprintf("·省%.1fG", rec/1024.0)
	}
	s.tray.SetTitle(" " + title)
	s.tray.SetToolTip(fmt.Sprintf("Headroom — 累计已省 %.2f GB", r.LifetimeStats.LifetimeFootprintGB))
}

func (s *guardianApp) show() {
	if s.win == nil || s.tray == nil {
		return
	}
	anchor := s.tray.Bounds()
	if anchor.Width == 0 || anchor.Height == 0 {
		s.win.Center()
	} else {
		area := mygo.Screen.DisplayNearestPoint(mygo.Point{
			X: anchor.X + anchor.Width/2,
			Y: anchor.Y + anchor.Height/2,
		}).WorkArea
		b := s.win.Bounds()
		x := anchor.X + (anchor.Width-b.Width)/2
		y := anchor.Y + anchor.Height + 6
		if y+b.Height > area.Y+area.Height {
			y = anchor.Y - b.Height - 6
		}
		x = max(area.X, min(x, area.X+max(0, area.Width-b.Width)))
		y = max(area.Y, min(y, area.Y+max(0, area.Height-b.Height)))
		s.win.SetPosition(x, y)
	}
	s.win.Show()
}

func (s *guardianApp) toggle() {
	if s.win.IsVisible() {
		s.win.Hide()
	} else {
		s.show()
	}
}

func (s *guardianApp) ready() {
	var err error
	s.tray, err = mygo.NewTray(mygo.TrayOptions{
		Icon:            trayIcon(),
		IconIsTemplate:  true,
		MonospacedTitle: true,
		ToolTip:         "Headroom — 点击打开或收起面板",
	})
	if err != nil {
		log.Fatal("tray: ", err)
	}
	s.tray.SetTitle(" 28.6G")

	s.win = mygo.NewWindow(mygo.WindowOptions{
		Title:             "Headroom",
		URL:               "/",
		Panel:             true,
		Frameless:         true,
		Transparent:       true,
		Vibrancy:          mygo.VibrancyGlass,
		CornerRadius:      22,
		Width:             460,
		Height:            650,
		DisableResize:     true,
		DisableMinimize:   true,
		DisableMaximize:   true,
		DisableFullScreen: true,
		AlwaysOnTop:       true,
		SkipTaskbar:       true,
	})
	s.win.OnBlur(s.win.Hide)
	s.win.OnClose(func(e *mygo.CloseEvent) {
		if !s.quitting {
			e.PreventDefault()
			s.win.Hide()
		}
	})

	menu := mygo.NewMenu([]*mygo.MenuItem{
		{Label: "显示 / 隐藏 Headroom 面板", Click: func(*mygo.MenuItem, *mygo.Window) { s.toggle() }},
		{Label: "立即极速扫描 (libproc)", Click: func(*mygo.MenuItem, *mygo.Window) {
			if s.win != nil && s.win.Page() != nil {
				_, _ = s.win.Page().Eval("triggerRefresh()")
			}
		}},
		{Label: "一键安全释放冗余", Click: func(*mygo.MenuItem, *mygo.Window) {
			if s.win != nil && s.win.Page() != nil {
				_, _ = s.win.Page().Eval("triggerReclaim('ALL')")
			}
		}},
		mygo.Separator(),
		{Role: mygo.RoleQuit},
	})
	if runtime.GOOS == "linux" {
		s.tray.SetMenu(menu)
	} else {
		s.tray.OnClick(s.toggle)
		s.tray.OnRightClick(func() {
			s.win.Hide()
			s.tray.SetMenu(menu)
			defer s.tray.SetMenu(nil)
			s.tray.PopUpMenu()
		})
	}
	mygo.App.OnWillQuit(func(*mygo.QuitEvent) { s.tray.Destroy() })
	s.show()
}

func trayIcon() []byte {
	img := image.NewNRGBA(image.Rect(0, 0, 32, 32))
	ink := color.NRGBA{R: 99, G: 102, B: 241, A: 255}
	if runtime.GOOS == "darwin" {
		ink = color.NRGBA{A: 255}
	}
	for _, r := range []image.Rectangle{
		image.Rect(6, 6, 26, 9), image.Rect(6, 23, 26, 26),
		image.Rect(6, 9, 9, 23), image.Rect(23, 9, 26, 23),
		image.Rect(12, 12, 20, 20),
		image.Rect(11, 2, 14, 6), image.Rect(18, 2, 21, 6),
		image.Rect(11, 26, 14, 30), image.Rect(18, 26, 21, 30),
		image.Rect(2, 11, 6, 14), image.Rect(2, 18, 6, 21),
		image.Rect(26, 11, 30, 14), image.Rect(26, 18, 30, 21),
	} {
		draw.Draw(img, r, image.NewUniform(ink), image.Point{}, draw.Src)
	}
	var b bytes.Buffer
	_ = png.Encode(&b, img)
	return b.Bytes()
}

func main() {
	subFS, err := fs.Sub(embeddedWeb, "web")
	if err != nil {
		log.Fatal(err)
	}
	mygo.SetFrontend(subFS)

	app := &guardianApp{}
	mygo.Bind(&GuardianService{app: app})
	mygo.App.SetName("Headroom")
	mygo.App.SetActivationPolicy(mygo.ActivationPolicyAccessory)
	mygo.App.OnBeforeQuit(func(*mygo.QuitEvent) { app.quitting = true })
	mygo.App.WhenReady(app.ready)
	if err := mygo.App.Run(); err != nil {
		log.Fatal(err)
	}
}
