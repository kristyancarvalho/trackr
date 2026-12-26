package api

import (
	"context"
	"fmt"
	"net/http"
	"net/url"
)

type Profile struct {
	ID          string `json:"id"`
	Name        string `json:"name"`
	SourceCount int    `json:"source_count"`
	TagCount    int    `json:"tag_count"`
}

type ImportResult struct {
	Added   int `json:"added"`
	Reused  int `json:"reused"`
	Skipped int `json:"skipped"`
}

func profileRoute(id string) string {
	return "/profiles/" + url.PathEscape(id)
}

func (client *Client) Profiles(ctx context.Context) ([]Profile, error) {
	return do[[]Profile](client, ctx, http.MethodGet, "/profiles", nil)
}

func (client *Client) CreateProfile(ctx context.Context, name string) (Profile, error) {
	return do[Profile](client, ctx, http.MethodPost, "/profiles", map[string]string{"name": name})
}

func (client *Client) RenameProfile(ctx context.Context, id, name string) (Profile, error) {
	return do[Profile](client, ctx, http.MethodPatch, profileRoute(id), map[string]string{"name": name})
}

func (client *Client) DeleteProfile(ctx context.Context, id string) error {
	_, err := do[map[string]bool](client, ctx, http.MethodDelete, profileRoute(id), nil)
	return err
}

func (client *Client) SetProfileSource(ctx context.Context, id string, sourceID int, member bool) error {
	method := http.MethodDelete
	if member {
		method = http.MethodPut
	}
	_, err := do[map[string]bool](client, ctx, method, fmt.Sprintf("%s/sources/%d", profileRoute(id), sourceID), nil)
	return err
}

func (client *Client) ImportOPML(ctx context.Context, id, content string) (ImportResult, error) {
	return send[ImportResult](client, client.long, ctx, http.MethodPost, profileRoute(id)+"/opml", map[string]string{"content": content})
}
