package api

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
)

const (
	testToken   = "test-token"
	contentType = "Content-Type"
)

func TestArticlesAppliesFiltersAndBearerToken(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		if request.Header.Get("Authorization") != "Bearer "+testToken {
			t.Fatalf("unexpected authorization header: %q", request.Header.Get("Authorization"))
		}
		query := request.URL.Query()
		if query.Get("q") != "kernel" || query.Get("source") != "12" || query.Get("annotated") != "true" {
			t.Fatalf("unexpected filters: %v", query)
		}
		writer.Header().Set(contentType, "application/json")
		_ = json.NewEncoder(writer).Encode(map[string]any{
			"data": map[string]any{"items": []any{map[string]any{"id": 7, "title": "Kernel story"}}},
		})
	}))
	defer server.Close()
	client := New(server.URL, testToken)
	page, err := client.Articles(context.Background(), ArticleQuery{Search: "kernel", Source: 12, Annotated: true})
	if err != nil {
		t.Fatal(err)
	}
	if len(page.Items) != 1 || page.Items[0].ID != 7 {
		t.Fatalf("unexpected article page: %#v", page)
	}
}

func TestAPIErrorUsesStandardMessage(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		writer.WriteHeader(http.StatusServiceUnavailable)
		_, _ = writer.Write([]byte(`{"error":{"code":"provider_unavailable","message":"provider is offline"}}`))
	}))
	defer server.Close()
	client := New(server.URL, testToken)
	_, err := client.Article(context.Background(), 1)
	if err == nil || err.Error() != "provider is offline" {
		t.Fatalf("unexpected API error: %v", err)
	}
}

func TestCreateSourceSendsValidatedSourceFields(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		if request.Method != http.MethodPost || request.URL.Path != "/sources" {
			t.Fatalf("unexpected request: %s %s", request.Method, request.URL.Path)
		}
		var payload map[string]string
		if err := json.NewDecoder(request.Body).Decode(&payload); err != nil {
			t.Fatal(err)
		}
		if payload["name"] != "Example" || payload["url"] != "https://example.org/feed.xml" {
			t.Fatalf("unexpected source payload: %#v", payload)
		}
		writer.Header().Set(contentType, "application/json")
		_, _ = writer.Write([]byte(`{"data":{"id":4,"name":"Example","enabled":true}}`))
	}))
	defer server.Close()
	client := New(server.URL, testToken)
	source, err := client.CreateSource(
		context.Background(), "", "Example", "https://example.org/feed.xml", "en", "news",
	)
	if err != nil {
		t.Fatal(err)
	}
	if source.ID != 4 || source.Name != "Example" {
		t.Fatalf("unexpected source: %#v", source)
	}
}

func TestEventsSignalsConnectionAndReadsServerEvents(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		writer.Header().Set(contentType, "text/event-stream")
		_, _ = writer.Write([]byte("event: collection.finished\ndata: {}\n\n"))
	}))
	defer server.Close()
	client := New(server.URL, testToken)
	events := make(chan Event, 2)
	if err := client.Events(context.Background(), events); err != nil {
		t.Fatal(err)
	}
	if connection := <-events; connection.Name != "" {
		t.Fatalf("unexpected connection signal: %q", connection.Name)
	}
	if event := <-events; event.Name != "collection.finished" || string(event.Data) != "{}" {
		t.Fatalf("unexpected event: %q", event.Name)
	}
}
