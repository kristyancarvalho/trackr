package api

import (
	"context"
	"strings"
)

func (client *Client) Configure(baseURL, token string) {
	client.mutex.Lock()
	defer client.mutex.Unlock()
	client.baseURL = strings.TrimRight(baseURL, "/")
	client.token = token
	if client.changed != nil {
		close(client.changed)
		client.changed = nil
	}
}

func (client *Client) Configured() bool {
	base, token := client.endpoint()
	return base != "" && token != ""
}

func (client *Client) BaseURL() string {
	base, _ := client.endpoint()
	return base
}

func (client *Client) Token() string {
	_, token := client.endpoint()
	return token
}

func (client *Client) endpoint() (string, string) {
	client.mutex.RLock()
	defer client.mutex.RUnlock()
	return client.baseURL, client.token
}

func (client *Client) untilReconfigured(parent context.Context) (context.Context, context.CancelFunc) {
	client.mutex.Lock()
	if client.changed == nil {
		client.changed = make(chan struct{})
	}
	changed := client.changed
	client.mutex.Unlock()
	ctx, cancel := context.WithCancel(parent)
	go func() {
		select {
		case <-changed:
			cancel()
		case <-ctx.Done():
		}
	}()
	return ctx, cancel
}
