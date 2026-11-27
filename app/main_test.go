package main

import (
	"os"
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
	if ver != "v0.1.2" {
		t.Fatalf("unexpected app version %q, want v0.1.2", ver)
	}

	title := formatTrayTitle(32.04)
	if title != "32.0G" {
		t.Fatalf("unexpected tray title %q, want %q", title, "32.0G")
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
			want: userSettings{Appearance: "system", AccentColor: "#10B981"},
		},
		{
			name: "valid dark and lowercase hex without hash",
			in:   userSettings{Appearance: " DARK ", AccentColor: "5e5ce6"},
			want: userSettings{Appearance: "dark", AccentColor: "#5E5CE6"},
		},
		{
			name: "valid light and hash hex",
			in:   userSettings{Appearance: "light", AccentColor: "#ec4899"},
			want: userSettings{Appearance: "light", AccentColor: "#EC4899"},
		},
		{
			name: "invalid values fallback safely",
			in:   userSettings{Appearance: "neon", AccentColor: "#GGGGGG"},
			want: userSettings{Appearance: "system", AccentColor: "#10B981"},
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
	input := userSettings{Appearance: "dark", AccentColor: "#3b82f6"}
	if err := saveSettingsToPath(cfgPath, input); err != nil {
		t.Fatalf("saveSettingsToPath failed: %v", err)
	}
	loaded := loadSettingsFromPath(cfgPath)
	want := userSettings{Appearance: "dark", AccentColor: "#3B82F6"}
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
