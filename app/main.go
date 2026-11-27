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
	"image/png"
	"io/fs"
	"log"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"time"

	"github.com/egoist/mygo"
)

//go:embed web
var embeddedWeb embed.FS

//go:embed mygo.json
var embeddedManifest []byte

func resolveAppVersion() string {
	var m struct {
		Version string `json:"version"`
	}
	if err := json.Unmarshal(embeddedManifest, &m); err == nil {
		v := strings.TrimSpace(m.Version)
		if v != "" {
			if strings.HasPrefix(strings.ToLower(v), "v") {
				return "v" + v[1:]
			}
			return "v" + v
		}
	}
	return "v0.1.2"
}

func resolveEngineScript() string {
	if exe, err := os.Executable(); err == nil {
		exeDir := filepath.Dir(exe)
		candidates := []string{
			filepath.Join(exeDir, "..", "Resources", "engine", "inspect_memory.py"),
			filepath.Join(exeDir, "..", "Resources", "inspect_memory.py"),
			filepath.Join(exeDir, "..", "engine", "inspect_memory.py"),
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
			filepath.Join(wd, "..", "engine", "inspect_memory.py"),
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

type topChild struct {
	PID         int     `json:"pid"`
	Role        string  `json:"role"`
	FootprintMB float64 `json:"footprint_mb"`
	RssMB       float64 `json:"rss_mb"`
	Etime       string  `json:"etime"`
	Reclaimable bool    `json:"reclaimable"`
}

type topTree struct {
	RootPID      int        `json:"root_pid"`
	BundlePath   string     `json:"bundle_path"`
	ActualEngine string     `json:"actual_engine"`
	BundleID     string     `json:"bundle_id"`
	FootprintMB  float64    `json:"footprint_mb"`
	RssMB        float64    `json:"rss_mb"`
	ProcCount    int        `json:"proc_count"`
	Etime        string     `json:"etime"`
	TopChildren  []topChild `json:"top_children"`
	IconDataURL  string     `json:"icon_data_url,omitempty"`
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

const (
	defaultAppearance  = "system"
	defaultAccentColor = "#10B981"
)

type userSettings struct {
	Appearance  string `json:"appearance"`
	AccentColor string `json:"accent_color"`
}

type themeState struct {
	Appearance    string `json:"appearance"`
	EffectiveDark bool   `json:"effective_dark"`
	AccentColor   string `json:"accent_color"`
	AppVersion    string `json:"app_version"`
}

func defaultUserSettings() userSettings {
	return userSettings{
		Appearance:  defaultAppearance,
		AccentColor: defaultAccentColor,
	}
}

func isValidHexColor(s string) bool {
	if len(s) != 7 || s[0] != '#' {
		return false
	}
	for i := 1; i < 7; i++ {
		c := s[i]
		isDigit := c >= '0' && c <= '9'
		isUpperHex := c >= 'A' && c <= 'F'
		isLowerHex := c >= 'a' && c <= 'f'
		if !isDigit && !isUpperHex && !isLowerHex {
			return false
		}
	}
	return true
}

func normalizeSettings(in userSettings) userSettings {
	out := defaultUserSettings()
	switch strings.ToLower(strings.TrimSpace(in.Appearance)) {
	case "light", "dark", "system":
		out.Appearance = strings.ToLower(strings.TrimSpace(in.Appearance))
	}
	hex := strings.ToUpper(strings.TrimSpace(in.AccentColor))
	if !strings.HasPrefix(hex, "#") && len(hex) == 6 {
		hex = "#" + hex
	}
	if isValidHexColor(hex) {
		out.AccentColor = hex
	}
	return out
}

func defaultSettingsPath() string {
	home, err := os.UserHomeDir()
	if err != nil || home == "" {
		return "settings.json"
	}
	return filepath.Join(home, ".mac-memory-guardian", "settings.json")
}

func loadSettingsFromPath(path string) userSettings {
	raw, err := os.ReadFile(path)
	if err != nil {
		return defaultUserSettings()
	}
	var parsed userSettings
	if err := json.Unmarshal(raw, &parsed); err != nil {
		return defaultUserSettings()
	}
	return normalizeSettings(parsed)
}

func saveSettingsToPath(path string, cfg userSettings) error {
	norm := normalizeSettings(cfg)
	dir := filepath.Dir(path)
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return err
	}
	payload, err := json.MarshalIndent(norm, "", "  ")
	if err != nil {
		return err
	}
	payload = append(payload, '\n')
	tmpPath := path + ".tmp"
	if err := os.WriteFile(tmpPath, payload, 0o600); err != nil {
		return err
	}
	return os.Rename(tmpPath, path)
}

func themeSourceForAppearance(appearance string) mygo.ThemeSource {
	switch strings.ToLower(strings.TrimSpace(appearance)) {
	case "light":
		return mygo.ThemeLight
	case "dark":
		return mygo.ThemeDark
	default:
		return mygo.ThemeSystem
	}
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
	SampledAt               string                `json:"sampled_at"`
	AppVersion              string                `json:"app_version"`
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

func (g *GuardianService) GetSettings() (*themeState, error) {
	return g.app.getThemeState(), nil
}

func (g *GuardianService) UpdateSettings(appearance string, accentColor string) (*themeState, error) {
	return g.app.updateSettings(userSettings{
		Appearance:  appearance,
		AccentColor: accentColor,
	})
}

func (g *GuardianService) ResetSettings() (*themeState, error) {
	return g.app.updateSettings(defaultUserSettings())
}

func (g *GuardianService) Quit() {
	mygo.App.Quit()
}

type guardianApp struct {
	win          *mygo.Window
	tray         *mygo.Tray
	quitting     bool
	appReady     bool
	settingsMu   sync.Mutex
	settings     userSettings
	settingsPath string
	iconMu       sync.Mutex
	iconCache    map[string]string
}

func (s *guardianApp) initSettings() {
	s.settingsMu.Lock()
	if s.settingsPath == "" {
		s.settingsPath = defaultSettingsPath()
	}
	cfg := loadSettingsFromPath(s.settingsPath)
	s.settings = cfg
	s.settingsMu.Unlock()
	mygo.Theme.SetSource(themeSourceForAppearance(cfg.Appearance))
}

func (s *guardianApp) getThemeState() *themeState {
	s.settingsMu.Lock()
	cfg := normalizeSettings(s.settings)
	ready := s.appReady
	s.settingsMu.Unlock()

	effDark := cfg.Appearance == "dark"
	if ready && cfg.Appearance == "system" {
		effDark = mygo.Theme.IsDark()
	}
	return &themeState{
		Appearance:    cfg.Appearance,
		EffectiveDark: effDark,
		AccentColor:   cfg.AccentColor,
		AppVersion:    resolveAppVersion(),
	}
}

func (s *guardianApp) updateSettings(next userSettings) (*themeState, error) {
	norm := normalizeSettings(next)
	s.settingsMu.Lock()
	if s.settingsPath == "" {
		s.settingsPath = defaultSettingsPath()
	}
	path := s.settingsPath
	s.settings = norm
	ready := s.appReady
	s.settingsMu.Unlock()

	if err := saveSettingsToPath(path, norm); err != nil {
		return nil, err
	}
	mygo.Theme.SetSource(themeSourceForAppearance(norm.Appearance))

	effDark := norm.Appearance == "dark"
	if ready && norm.Appearance == "system" {
		effDark = mygo.Theme.IsDark()
	}
	return &themeState{
		Appearance:    norm.Appearance,
		EffectiveDark: effDark,
		AccentColor:   norm.AccentColor,
		AppVersion:    resolveAppVersion(),
	}, nil
}

func (s *guardianApp) pushThemeToFrontend() {
	if s.win == nil || s.win.Page() == nil {
		return
	}
	st := s.getThemeState()
	raw, err := json.Marshal(st)
	if err != nil {
		return
	}
	_, _ = s.win.Page().Eval(fmt.Sprintf("window.onNativeThemeUpdated && window.onNativeThemeUpdated(%s)", string(raw)))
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
	parsed.SampledAt = time.Now().Format("15:04:05")
	parsed.AppVersion = resolveAppVersion()
	s.updateTrayFromReport(&parsed)
	return &parsed, nil
}

func formatTrayTitle(footprintGB float64) string {
	return fmt.Sprintf("%.1fG", math.Max(0, footprintGB))
}

func (s *guardianApp) updateTrayFromReport(r *guardianReport) {
	if s.tray == nil || r == nil {
		return
	}
	totalRAM := math.Max(16.0, r.SystemMemory.TotalRamGB)
	ratio := math.Min(0.95, math.Max(0.12, r.TotalProcessFootprintGB/totalRAM))
	s.tray.SetIcon(trayGaugeIcon(ratio), true)
	s.tray.SetTitle(formatTrayTitle(r.TotalProcessFootprintGB))
	s.tray.SetToolTip(fmt.Sprintf("Headroom %s — 进程实占 %.2f GB (%.0f%%) · 累计已省 %.2f GB", resolveAppVersion(), r.TotalProcessFootprintGB, (r.TotalProcessFootprintGB/totalRAM)*100, r.LifetimeStats.LifetimeFootprintGB))
}

func (s *guardianApp) show() {
	if s.win == nil {
		return
	}
	s.win.Show()
}

func (s *guardianApp) toggle() {
	if s.win == nil {
		return
	}
	if s.win.IsVisible() {
		s.win.Hide()
	} else {
		s.win.Show()
	}
}

func (s *guardianApp) ready() {
	s.settingsMu.Lock()
	s.appReady = true
	s.settingsMu.Unlock()

	var err error
	s.tray, err = mygo.NewTray(mygo.TrayOptions{
		Icon:            trayGaugeIcon(0.28),
		IconIsTemplate:  true,
		MonospacedTitle: false,
		ToolTip:         "Headroom — 点击打开或收起面板",
	})
	if err != nil {
		log.Fatal("tray: ", err)
	}
	s.tray.SetTitle("28.6G")

	s.win = mygo.NewFlyout(mygo.FlyoutOptions{
		Tray:      s.tray,
		Placement: mygo.PlacementBottom,
		Popover:   true,
		Focusable: true,
		Width:     416,
		Height:    596,
		URL:       "/",
	})
	s.win.OnClose(func(e *mygo.CloseEvent) {
		if !s.quitting {
			e.PreventDefault()
			s.win.Hide()
		}
	})

	mygo.Theme.OnUpdated(func() {
		s.pushThemeToFrontend()
	})

	menu := mygo.NewMenu([]*mygo.MenuItem{
		{Label: "显示 / 隐藏 Headroom 面板", Click: func(*mygo.MenuItem, *mygo.Window) { s.toggle() }},
		{Label: "偏好设置…", Click: func(*mygo.MenuItem, *mygo.Window) {
			s.show()
			if s.win != nil && s.win.Page() != nil {
				_, _ = s.win.Page().Eval("window.openSettingsView && window.openSettingsView()")
			}
		}},
		mygo.Separator(),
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

// trayGaugeIcon draws an anti-aliased 32x32 Retina circular memory gauge (template icon for macOS MenuBar).
// The outer ring track is drawn at 32% alpha, the active arc (starting at 12 o'clock) at 100% alpha,
// with a crisp center core dot.
func trayGaugeIcon(ratio float64) []byte {
	const size = 32
	img := image.NewNRGBA(image.Rect(0, 0, size, size))
	cx, cy := 15.5, 15.5
	outerR := 12.2
	innerR := 8.6
	coreR := 2.8

	for y := 0; y < size; y++ {
		for x := 0; x < size; x++ {
			dx := float64(x) - cx
			dy := float64(y) - cy
			dist := math.Hypot(dx, dy)

			var alpha float64
			// Center core dot with 1px smooth anti-aliasing
			if dist <= coreR+0.7 {
				alpha = math.Max(0, math.Min(1, coreR+0.5-dist)) * 0.92
			} else if dist >= innerR-0.7 && dist <= outerR+0.7 {
				// Ring coverage factor (smooth inner & outer edges)
				covOuter := math.Max(0, math.Min(1, outerR+0.5-dist))
				covInner := math.Max(0, math.Min(1, dist-(innerR-0.5)))
				ringCov := covOuter * covInner

				// Angle from 12 o'clock clockwise in [0, 1)
				ang := math.Atan2(dx, -dy) / (2 * math.Pi)
				if ang < 0 {
					ang += 1.0
				}
				if ang <= ratio {
					alpha = ringCov * 1.0
				} else {
					alpha = ringCov * 0.30
				}
			}

			if alpha > 0.01 {
				a8 := uint8(math.Round(alpha * 255))
				if runtime.GOOS == "darwin" {
					img.SetNRGBA(x, y, color.NRGBA{R: 0, G: 0, B: 0, A: a8})
				} else {
					img.SetNRGBA(x, y, color.NRGBA{R: 16, G: 185, B: 129, A: a8})
				}
			}
		}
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
	app.initSettings()
	mygo.Bind(&GuardianService{app: app})
	mygo.App.SetName("Headroom")
	mygo.App.SetActivationPolicy(mygo.ActivationPolicyAccessory)
	mygo.App.OnBeforeQuit(func(*mygo.QuitEvent) { app.quitting = true })
	mygo.App.WhenReady(app.ready)
	if err := mygo.App.Run(); err != nil {
		log.Fatal(err)
	}
}
