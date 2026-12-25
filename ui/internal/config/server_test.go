package config

import (
	"os"
	"path/filepath"
	"testing"
)

func TestSaveKeepsSettingsPrivateAndLoadable(t *testing.T) {
	configHome := t.TempDir()
	t.Setenv("XDG_CONFIG_HOME", configHome)
	wanted := Settings{APIURL: "https://news.example:8000", Token: "remote-token"}
	if err := Save(Settings{APIURL: wanted.APIURL + "\n", Token: wanted.Token}); err != nil {
		t.Fatal(err)
	}
	loaded, err := Load()
	if err != nil || loaded != wanted {
		t.Fatalf("unexpected settings: %#v %v", loaded, err)
	}
	info, err := os.Stat(filepath.Join(configHome, "trackr", "ui.env"))
	if err != nil || info.Mode().Perm() != 0o600 {
		t.Fatalf("unexpected mode: %v %v", info, err)
	}
}

func TestOnlyPlainRemoteAddressesAreExposed(t *testing.T) {
	cases := map[string]bool{
		"http://127.0.0.1:8000": false,
		"http://localhost:8000": false,
		"http://[::1]:8000":     false,
		"https://news.example":  false,
		"http://192.168.1.10":   true,
	}
	for address, exposed := range cases {
		if IsExposed(address) != exposed {
			t.Fatalf("unexpected result for %s", address)
		}
	}
}
