package views

import (
	"fmt"
	"strings"
)

func nestedMap(values map[string]any, key string) map[string]any {
	result, _ := values[key].(map[string]any)
	if result == nil {
		return map[string]any{}
	}
	return result
}

func nestedString(values map[string]any, section, key string) string {
	return stringValue(nestedMap(values, section)[key])
}

func stringValue(item any) string {
	if item == nil {
		return ""
	}
	return fmt.Sprint(item)
}

func boolValue(item any) bool {
	result, _ := item.(bool)
	return result
}

func numberValue(item any) float64 {
	result, _ := item.(float64)
	return result
}

func optional(text string) any {
	if text == "" {
		return nil
	}
	return text
}

func splitKeywords(text string) []string {
	parts := strings.Split(text, ",")
	keywords := make([]string, 0, len(parts))
	for _, part := range parts {
		if keyword := strings.TrimSpace(part); keyword != "" {
			keywords = append(keywords, keyword)
		}
	}
	return keywords
}
