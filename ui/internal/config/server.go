package config

import (
	"net"
	"net/url"
	"os"
	"path/filepath"
	"strings"
)

func Save(settings Settings) error {
	base, err := directory()
	if err != nil {
		return err
	}
	if err := os.MkdirAll(base, 0o700); err != nil {
		return err
	}
	file, err := os.CreateTemp(base, ".ui-*.env")
	if err != nil {
		return err
	}
	defer os.Remove(file.Name())
	content := "TRACKR_API_URL=" + singleLine(settings.APIURL) + "\nTRACKR_TOKEN=" + singleLine(settings.Token) + "\n"
	_, err = file.WriteString(content)
	if closeError := file.Close(); err == nil {
		err = closeError
	}
	if err != nil {
		return err
	}
	return os.Rename(file.Name(), filepath.Join(base, "ui.env"))
}

func singleLine(value string) string {
	return strings.TrimSpace(strings.NewReplacer("\n", "", "\r", "").Replace(value))
}

func IsLocal(address string) bool {
	parsed, err := url.Parse(address)
	if err != nil {
		return false
	}
	host := parsed.Hostname()
	if strings.EqualFold(host, "localhost") {
		return true
	}
	ip := net.ParseIP(host)
	return ip != nil && ip.IsLoopback()
}

func IsExposed(address string) bool {
	return strings.HasPrefix(strings.ToLower(strings.TrimSpace(address)), "http://") && !IsLocal(strings.TrimSpace(address))
}
