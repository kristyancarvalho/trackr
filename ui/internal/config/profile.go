package config

import (
	"os"
	"path/filepath"
	"strings"
)

func LoadProfile() string {
	path, err := profilePath()
	if err != nil {
		return ""
	}
	content, err := os.ReadFile(path)
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(content))
}

func SaveProfile(profile string) error {
	path, err := profilePath()
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return err
	}
	return os.WriteFile(path, []byte(profile+"\n"), 0o600)
}

func profilePath() (string, error) {
	base, err := directory()
	return filepath.Join(base, "profile"), err
}
