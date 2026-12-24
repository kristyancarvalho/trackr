package config

import (
	"encoding/json"
	"os"
	"path/filepath"
)

type Reading struct {
	Theme   string  `json:"theme"`
	Family  string  `json:"family"`
	Size    int     `json:"size"`
	Spacing float64 `json:"spacing"`
	Width   int     `json:"width"`
}

func DefaultReading() Reading {
	return Reading{Theme: "system", Family: "serif", Size: 13, Spacing: 1.5, Width: 720}
}

func LoadReading() Reading {
	reading := DefaultReading()
	path, err := readingPath()
	if err != nil {
		return reading
	}
	content, err := os.ReadFile(path)
	if err != nil || json.Unmarshal(content, &reading) != nil {
		return DefaultReading()
	}
	return reading
}

func SaveReading(reading Reading) error {
	path, err := readingPath()
	if err != nil {
		return err
	}
	content, err := json.Marshal(reading)
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return err
	}
	return os.WriteFile(path, content, 0o600)
}

func directory() (string, error) {
	configHome := os.Getenv("XDG_CONFIG_HOME")
	if configHome == "" {
		userHome, err := os.UserHomeDir()
		if err != nil {
			return "", err
		}
		configHome = filepath.Join(userHome, ".config")
	}
	return filepath.Join(configHome, "trackr"), nil
}

func readingPath() (string, error) {
	base, err := directory()
	return filepath.Join(base, "reader.json"), err
}
