package main

import (
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"github.com/egoist/mygo"
)

func TestEmbeddedFrontendAndEngine(t *testing.T) {
	data, err := embeddedWeb.ReadFile("web/index.html")
	if err != nil {
		t.Fatal(err)
	}
	html := string(data)
	for _, want := range []string{
		"Headroom",
		"偏好设置",
		"上次采样",
		`id="app-version"`,
		">退出</button>",
		"GuardianService.GetSettings",
		"GuardianService.UpdateSettings",
	} {
		if !strings.Contains(html, want) {
			t.Fatalf("missing %q in embedded index.html", want)
		}
	}
	if strings.Contains(html, "退出 Headroom") {
		t.Fatal("legacy button label '退出 Headroom' should be replaced by '退出'")
	}
}

func TestAppVersionAndTrayTitle(t *testing.T) {
	ver := resolveAppVersion()
	if ver != "v0.3.0" {
		t.Fatalf("unexpected app version %q, want v0.3.0", ver)
	}

	title := formatTrayTitle(32.04)
	if title != "32.0 GB" {
		t.Fatalf("unexpected tray title %q, want %q", title, "32.0 GB")
	}
	if strings.Contains(title, "省") || strings.Contains(title, "%") || strings.HasPrefix(title, " ") {
		t.Fatalf("tray title %q must be compact footprint GB without leading space, percentage, or savings badge", title)
	}
}

func TestNormalizeSettings(t *testing.T) {
	cases := []struct {
		name string
		in   userSettings
		want userSettings
	}{
		{
			name: "empty defaults",
			in:   userSettings{},
			want: userSettings{Theme: "instrument", Appearance: "system", AccentColor: "#10B981"},
		},
		{
			name: "valid dark and lowercase hex without hash",
			in:   userSettings{Appearance: " DARK ", AccentColor: "5e5ce6"},
			want: userSettings{Theme: "instrument", Appearance: "dark", AccentColor: "#5E5CE6"},
		},
		{
			name: "valid light and hash hex",
			in:   userSettings{Appearance: "light", AccentColor: "#ec4899"},
			want: userSettings{Theme: "instrument", Appearance: "light", AccentColor: "#EC4899"},
		},
		{
			name: "invalid values fallback safely",
			in:   userSettings{Appearance: "neon", AccentColor: "#GGGGGG"},
			want: userSettings{Theme: "instrument", Appearance: "system", AccentColor: "#10B981"},
		},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			got := normalizeSettings(tc.in)
			if got != tc.want {
				t.Fatalf("normalizeSettings(%+v) = %+v, want %+v", tc.in, got, tc.want)
			}
		})
	}
}

func TestSettingsPersistenceRoundTrip(t *testing.T) {
	tmpDir := t.TempDir()
	cfgPath := filepath.Join(tmpDir, "nested", "settings.json")

	// Missing file returns default
	if got := loadSettingsFromPath(cfgPath); got != defaultUserSettings() {
		t.Fatalf("missing file got %+v, want %+v", got, defaultUserSettings())
	}

	// Save and reload
	input := userSettings{Theme: "glass", Appearance: "dark", AccentColor: "#3b82f6"}
	if err := saveSettingsToPath(cfgPath, input); err != nil {
		t.Fatalf("saveSettingsToPath failed: %v", err)
	}
	loaded := loadSettingsFromPath(cfgPath)
	want := userSettings{Theme: "glass", Appearance: "dark", AccentColor: "#3B82F6"}
	if loaded != want {
		t.Fatalf("loaded %+v, want %+v", loaded, want)
	}

	// Corrupt file falls back safely without panic
	if err := os.WriteFile(cfgPath, []byte("{broken-json"), 0o600); err != nil {
		t.Fatal(err)
	}
	if got := loadSettingsFromPath(cfgPath); got != defaultUserSettings() {
		t.Fatalf("corrupt file got %+v, want %+v", got, defaultUserSettings())
	}
}

func TestThemeSourceMapping(t *testing.T) {
	if got := themeSourceForAppearance("light"); got != mygo.ThemeLight {
		t.Fatalf("light mapped to %q", got)
	}
	if got := themeSourceForAppearance("dark"); got != mygo.ThemeDark {
		t.Fatalf("dark mapped to %q", got)
	}
	if got := themeSourceForAppearance("system"); got != mygo.ThemeSystem {
		t.Fatalf("system mapped to %q", got)
	}
}

func TestPendingReclaimReport(t *testing.T) {
	var report guardianReport
	if err := json.Unmarshal([]byte(`{"reclaim_result":{"status":"confirmation_required","pending_signatures":["SIG-001"]}}`), &report); err != nil {
		t.Fatal(err)
	}
	r := report.ReclaimResult
	if r == nil || r.Status != "confirmation_required" || len(r.PendingSignatures) != 1 || r.PendingSignatures[0] != "SIG-001" {
		t.Fatalf("lost pending decision: %+v", r)
	}
}

func TestMeasuredUsageMissingVsZero(t *testing.T) {
	for _, raw := range []string{`{}`, `{"measured_total_mb":null}`, `{"measured_total_mb":0}`} {
		var usage applicationUsage
		if err := json.Unmarshal([]byte(raw), &usage); err != nil {
			t.Fatal(err)
		}
		if (usage.MeasuredMB != nil) != (raw == `{"measured_total_mb":0}`) {
			t.Fatalf("lost measurement availability: %s", raw)
		}
	}
}

func TestDecisionContext(t *testing.T) {
	var r guardianReport
	raw := `{"application_usage":{"top":[{"name":"Editor","footprint_mb":32}],"missing_count":2},"system_memory":{"free_percentage":0},"findings":[{"requires_user_confirmation":true,"instance_context":[{"pid":12,"directory":null,"footprint_mb":null}]}],"lifetime_stats":{"recent_events":[{"measurement":"host_delta_v2","host_delta_mb":-20}]},"reclaim_result":{"status":"partial","survived_pids":[14]}}`
	if err := json.Unmarshal([]byte(raw), &r); err != nil {
		t.Fatal(err)
	}
	if r.Applications.Top[0].Name != "Editor" || r.Applications.Missing != 2 || r.SystemMemory.FreePercentage == nil || *r.SystemMemory.FreePercentage != 0 || !*r.Findings[0].RequiresConfirmation || r.Findings[0].Context[0].FootprintMB != nil || *r.LifetimeStats.Recent[0].HostDeltaMB != -20 || r.ReclaimResult.Survived[0] != 14 || r.ReclaimResult.ReclaimedFootprintMB != nil {
		t.Fatal("lost context, status or nullability")
	}
}

func TestReviewedScope(t *testing.T) {
	token := strings.Repeat("b", 64)
	yes := true
	f := []finding{{Decision: token, RequiresConfirmation: &yes, Units: []decisionUnit{{PID: 31}, {PID: 32, Blocked: true}, {PID: 33}}}}
	for _, csv := range []string{"", "31,", "31,31", "31,32", "0", "31,44", "-1", "31:33"} {
		if _, err := reviewedRequest(f, token, csv); err == nil {
			t.Fatalf("accepted %q", csv)
		}
	}
	if _, err := reviewedRequest(f, token, "31,33"); err != nil {
		t.Fatal(err)
	}
	if _, err := reviewedRequest(f, strings.Repeat("a", 64), "31"); err == nil {
		t.Fatal("accepted stale scope")
	}
}

func TestReadOnlyScanIntegration(t *testing.T) {
	if os.Getenv("HEADROOM_SCAN_TEST") != "1" {
		t.Skip("opt-in local process scan")
	}
	raw, err := exec.Command(findPythonBin(), resolveEngineScript(), "--fast", "--json", "--panel", "--reclaim-pids", "1", "--dry-run").Output()
	if err != nil {
		t.Fatal(err)
	}
	var r guardianReport
	if err = json.Unmarshal(raw, &r); err != nil {
		t.Fatal(err)
	}
	if r.ReclaimResult == nil || r.ReclaimResult.Status != "noop" || r.LibprocSampledCount == 0 || r.Findings == nil || r.Applications.MeasuredMB == nil || *r.Applications.MeasuredMB <= 0 {
		t.Fatal("invalid scan or unprotected PID 1")
	}
	t.Logf("%d apps, %d findings", len(r.Applications.Top), len(r.Findings))
}

func TestVisualThemes(t *testing.T) {
	path := filepath.Join(t.TempDir(), "settings.json")
	for _, theme := range []string{"instrument", "glass", "flat", "analog", "soft", "editorial"} {
		cfg := userSettings{Theme: theme, Appearance: "light", AccentColor: "#AABBCC"}
		if err := saveSettingsToPath(path, cfg); err != nil {
			t.Fatal(err)
		}
		if got := loadSettingsFromPath(path); got != cfg {
			t.Fatalf("lost settings: %+v", got)
		}
	}
	for _, raw := range []string{`{"appearance":"dark","accent_color":"#abcdef"}`, `{"theme":"invalid","appearance":"dark","accent_color":"#abcdef"}`} {
		if err := os.WriteFile(path, []byte(raw), 0600); err != nil {
			t.Fatal(err)
		}
		if got := loadSettingsFromPath(path); got.Theme != "instrument" || got.Appearance != "dark" || got.AccentColor != "#ABCDEF" {
			t.Fatal(got)
		}
	}
}
