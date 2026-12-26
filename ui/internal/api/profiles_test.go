package api

import (
	"context"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestProfileRequestsAreScoped(t *testing.T) {
	var requests []string
	server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		requests = append(requests, request.Method+" "+request.URL.RequestURI())
		writer.Header().Set(contentType, "application/json")
		if request.URL.Path == "/articles" {
			_, _ = writer.Write([]byte(`{"data":{"items":[]}}`))
			return
		}
		_, _ = writer.Write([]byte(`{"data":{}}`))
	}))
	defer server.Close()
	client := New(server.URL, testToken)
	ctx := context.Background()
	if _, err := client.Articles(ctx, ArticleQuery{Profile: "games", Saved: true}); err != nil {
		t.Fatal(err)
	}
	if err := client.SetProfileSource(ctx, "games", 3, true); err != nil {
		t.Fatal(err)
	}
	if err := client.SetProfileSource(ctx, "games", 3, false); err != nil {
		t.Fatal(err)
	}
	if _, err := client.ImportOPML(ctx, "games", "<opml/>"); err != nil {
		t.Fatal(err)
	}
	expected := []string{
		"GET /articles?limit=50&profile=games&saved=true",
		"PUT /profiles/games/sources/3",
		"DELETE /profiles/games/sources/3",
		"POST /profiles/games/opml",
	}
	for index, request := range expected {
		if index >= len(requests) || requests[index] != request {
			t.Fatalf("unexpected requests: %v", requests)
		}
	}
}
