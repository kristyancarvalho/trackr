package config

import "testing"

func TestActiveProfileIsRemembered(t *testing.T) {
	t.Setenv("XDG_CONFIG_HOME", t.TempDir())
	if profile := LoadProfile(); profile != "" {
		t.Fatalf("unexpected profile before saving: %q", profile)
	}
	if err := SaveProfile("science"); err != nil {
		t.Fatal(err)
	}
	if profile := LoadProfile(); profile != "science" {
		t.Fatalf("unexpected profile: %q", profile)
	}
}
