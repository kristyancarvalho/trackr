package config

import (
	"bufio"
	"errors"
	"os"
	"path/filepath"
	"strings"
)

type Settings struct {
	APIURL string
	Token  string
}

func Load() (Settings, error) {
	configHome := os.Getenv("XDG_CONFIG_HOME")
	if configHome == "" {
		userHome, err := os.UserHomeDir()
		if err != nil {
			return Settings{}, err
		}
		configHome = filepath.Join(userHome, ".config")
	}
	file, err := os.Open(filepath.Join(configHome, "trackr", "ui.env"))
	if err != nil {
		return Settings{}, errors.New("run make setup to create the desktop configuration")
	}
	defer file.Close()
	values := map[string]string{}
	scanner := bufio.NewScanner(file)
	for scanner.Scan() {
		key, value, found := strings.Cut(scanner.Text(), "=")
		if found {
			values[strings.TrimSpace(key)] = strings.TrimSpace(value)
		}
	}
	if err := scanner.Err(); err != nil {
		return Settings{}, err
	}
	settings := Settings{APIURL: values["TRACKR_API_URL"], Token: values["TRACKR_TOKEN"]}
	if settings.APIURL == "" || settings.Token == "" {
		return Settings{}, errors.New("desktop configuration is missing the API address or token")
	}
	return settings, nil
}
