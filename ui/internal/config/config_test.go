package config

import (
	"os"
	"path/filepath"
	"testing"
)

func TestLoadReadsUserConfiguration(t *testing.T) {
	configHome := t.TempDir()
	directory := filepath.Join(configHome, "trackr")
	if err := os.MkdirAll(directory, 0o700); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(directory, "ui.env")
	if err := os.WriteFile(path, []byte("TRACKR_API_URL=http://127.0.0.1:8000\nTRACKR_TOKEN=local-token\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	t.Setenv("XDG_CONFIG_HOME", configHome)
	settings, err := Load()
	if err != nil {
		t.Fatal(err)
	}
	if settings.APIURL != "http://127.0.0.1:8000" || settings.Token != "local-token" {
		t.Fatalf("unexpected settings: %#v", settings)
	}
}

func TestLoadExplainsMissingSetup(t *testing.T) {
	t.Setenv("XDG_CONFIG_HOME", t.TempDir())
	_, err := Load()
	if err == nil || err.Error() != "run make setup to create the desktop configuration" {
		t.Fatalf("unexpected error: %v", err)
	}
}
