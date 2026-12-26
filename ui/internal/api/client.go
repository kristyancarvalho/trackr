package api

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"sync"
	"time"

	"golang.org/x/sync/singleflight"
)

const (
	requestTimeout = 30 * time.Second
	longTimeout    = 15 * time.Minute

	maximumEventBytes = 4 << 20
	pageSize          = "50"
)

type Client struct {
	mutex    sync.RWMutex
	changed  chan struct{}
	baseURL  string
	token    string
	http     *http.Client
	long     *http.Client
	articles singleflight.Group
}

type Article struct {
	Summaries    []Summary     `json:"summaries"`
	ReadAt       string        `json:"read_at"`
	ID           int           `json:"id"`
	Title        string        `json:"title"`
	Author       string        `json:"author"`
	Language     string        `json:"language"`
	Source       *SourceRef    `json:"source"`
	PublishedAt  string        `json:"published_at"`
	CollectedAt  string        `json:"collected_at"`
	Cover        string        `json:"cover"`
	Summary      string        `json:"summary"`
	HTML         string        `json:"html"`
	Text         string        `json:"text"`
	Spans        []Span        `json:"spans"`
	URL          string        `json:"url"`
	Score        int           `json:"score"`
	Read         bool          `json:"read"`
	Saved        bool          `json:"saved"`
	Tags         []string      `json:"tags"`
	Images       []Image       `json:"images"`
	Highlights   []Highlight   `json:"highlights"`
	Notes        []Note        `json:"notes"`
	Translations []Translation `json:"translations"`
}

type SourceRef struct {
	ID   int    `json:"id"`
	Name string `json:"name"`
}

type Event struct {
	Name string
	Data []byte
}

type Image struct {
	ID  int    `json:"id"`
	URL string `json:"url"`
}

type Highlight struct {
	ID            int    `json:"id"`
	TranslationID *int   `json:"translation_id"`
	Start         int    `json:"start"`
	End           int    `json:"end"`
	QuotedText    string `json:"quoted_text"`
	Context       string `json:"context"`
	Color         string `json:"color"`
	Detached      bool   `json:"detached"`
}

type Note struct {
	ID          int    `json:"id"`
	ArticleID   int    `json:"article_id"`
	HighlightID *int   `json:"highlight_id"`
	Markdown    string `json:"markdown"`
}

type Span struct {
	Start int    `json:"start"`
	End   int    `json:"end"`
	Kind  string `json:"kind"`
	Href  string `json:"href"`
}

type Translation struct {
	ID       int    `json:"id"`
	Language string `json:"language"`
	Title    string `json:"title"`
	HTML     string `json:"html"`
	Text     string `json:"text"`
	Spans    []Span `json:"spans"`
}

type TranslationProgress struct {
	ArticleID  int      `json:"article_id"`
	Language   string   `json:"language"`
	Completed  int      `json:"completed"`
	Total      int      `json:"total"`
	Start      int      `json:"start"`
	Paragraphs []string `json:"paragraphs"`
	Preview    string   `json:"preview"`
}

type Summary struct {
	ID       int    `json:"id"`
	Language string `json:"language"`
	Text     string `json:"text"`
}

type ArticlePage struct {
	Items      []Article `json:"items"`
	NextCursor string    `json:"next_cursor"`
}

type Source struct {
	ID        int      `json:"id"`
	Name      string   `json:"name"`
	Language  string   `json:"language"`
	Enabled   bool     `json:"enabled"`
	LastError string   `json:"last_error"`
	Profiles  []string `json:"profiles"`
}

type Tag struct {
	ID       int      `json:"id"`
	Name     string   `json:"name"`
	Keywords []string `json:"keywords"`
}

type Provider struct {
	Name       string `json:"name"`
	Configured bool   `json:"configured"`
	KeyPresent bool   `json:"key_present"`
	KeySource  string `json:"key_source"`
	APIKeyEnv  string `json:"api_key_env"`
	BaseURL    string `json:"base_url"`
}

type APIError struct {
	Code    string `json:"code"`
	Message string `json:"message"`
}

func New(baseURL, token string) *Client {
	return &Client{
		baseURL: strings.TrimRight(baseURL, "/"),
		token:   token,
		http:    &http.Client{Timeout: requestTimeout},
		long:    &http.Client{Timeout: longTimeout},
	}
}

type ArticleQuery struct {
	Search    string
	Tag       string
	Language  string
	Cursor    string
	Source    int
	Profile   string
	Saved     bool
	Unread    bool
	Annotated bool
	History   bool
}

func (query ArticleQuery) values() url.Values {
	values := url.Values{"limit": {pageSize}}
	texts := map[string]string{"q": query.Search, "tag": query.Tag, "language": query.Language, "cursor": query.Cursor, "profile": query.Profile}
	for key, value := range texts {
		if value != "" {
			values.Set(key, value)
		}
	}
	flags := map[string]bool{"saved": query.Saved, "unread": query.Unread, "annotated": query.Annotated, "history": query.History}
	for key, enabled := range flags {
		if enabled {
			values.Set(key, "true")
		}
	}
	if query.Source > 0 {
		values.Set("source", strconv.Itoa(query.Source))
	}
	return values
}

func (client *Client) Articles(ctx context.Context, query ArticleQuery) (ArticlePage, error) {
	return do[ArticlePage](client, ctx, http.MethodGet, "/articles?"+query.values().Encode(), nil)
}

func (client *Client) Article(ctx context.Context, id int) (Article, error) {
	value, err, _ := client.articles.Do(strconv.Itoa(id), func() (any, error) {
		return do[Article](client, ctx, http.MethodGet, articlePath(id), nil)
	})
	if err != nil {
		return Article{}, err
	}
	article, ok := value.(Article)
	if !ok {
		return Article{}, errors.New("article request returned an invalid response")
	}
	return article, nil
}

func (client *Client) PatchArticle(ctx context.Context, id int, changes map[string]bool) (Article, error) {
	return do[Article](client, ctx, http.MethodPatch, articlePath(id), changes)
}

func (client *Client) Sources(ctx context.Context) ([]Source, error) {
	return do[[]Source](client, ctx, http.MethodGet, "/sources", nil)
}

func (client *Client) CreateSource(ctx context.Context, profile, name, address, language, category string) (Source, error) {
	fields := map[string]string{"name": name, "url": address, "language": language, "category": category}
	if profile != "" {
		fields["profile"] = profile
	}
	return do[Source](client, ctx, http.MethodPost, "/sources", fields)
}

func (client *Client) PatchSource(ctx context.Context, id int, enabled bool) (Source, error) {
	return do[Source](client, ctx, http.MethodPatch, fmt.Sprintf("/sources/%d", id), map[string]bool{"enabled": enabled})
}

func (client *Client) Tags(ctx context.Context, profile string) ([]Tag, error) {
	return do[[]Tag](client, ctx, http.MethodGet, "/tags?"+url.Values{"profile": {profile}}.Encode(), nil)
}

func (client *Client) CreateTag(ctx context.Context, profile, name string, keywords []string) (Tag, error) {
	return do[Tag](client, ctx, http.MethodPost, "/tags", map[string]any{"profile": profile, "name": name, "keywords": keywords})
}

func (client *Client) PatchTag(ctx context.Context, id int, name string, keywords []string) (Tag, error) {
	return do[Tag](client, ctx, http.MethodPatch, fmt.Sprintf("/tags/%d", id), map[string]any{"name": name, "keywords": keywords})
}

func (client *Client) DeleteTag(ctx context.Context, id int) error {
	_, err := do[map[string]bool](client, ctx, http.MethodDelete, fmt.Sprintf("/tags/%d", id), nil)
	return err
}

func (client *Client) Providers(ctx context.Context) ([]Provider, error) {
	return do[[]Provider](client, ctx, http.MethodGet, "/providers", nil)
}

func (client *Client) Config(ctx context.Context) (map[string]any, error) {
	return do[map[string]any](client, ctx, http.MethodGet, "/config", nil)
}

func (client *Client) PatchConfig(ctx context.Context, values map[string]any) error {
	_, err := do[map[string]any](client, ctx, http.MethodPatch, "/config", values)
	return err
}

func (client *Client) Translate(ctx context.Context, articleID int, language string) (Translation, error) {
	return send[Translation](client, client.long, ctx, http.MethodPost, fmt.Sprintf("/articles/%d/translations", articleID), map[string]string{"language": language})
}

func (client *Client) Summarize(ctx context.Context, articleID int, language string) (Summary, error) {
	return send[Summary](client, client.long, ctx, http.MethodPost, fmt.Sprintf("/articles/%d/summary", articleID), map[string]string{"language": language})
}

func (client *Client) CreateHighlight(ctx context.Context, articleID, start, end int, quoted string, translationID *int) (Highlight, error) {
	return do[Highlight](client, ctx, http.MethodPost, fmt.Sprintf("/articles/%d/highlights", articleID), map[string]any{"start": start, "end": end, "quoted_text": quoted, "color": "gray", "translation_id": translationID})
}

func (client *Client) CreateNote(ctx context.Context, articleID int, markdown string, highlightID *int) (Note, error) {
	return do[Note](client, ctx, http.MethodPost, fmt.Sprintf("/articles/%d/notes", articleID), map[string]any{"markdown": markdown, "highlight_id": highlightID})
}

func (client *Client) Notes(ctx context.Context) ([]Note, error) {
	return do[[]Note](client, ctx, http.MethodGet, "/notes", nil)
}

func (client *Client) DeleteHighlight(ctx context.Context, id int) error {
	_, err := do[map[string]bool](client, ctx, http.MethodDelete, fmt.Sprintf("/highlights/%d", id), nil)
	return err
}

func (client *Client) DeleteNote(ctx context.Context, id int) error {
	_, err := do[map[string]bool](client, ctx, http.MethodDelete, fmt.Sprintf("/notes/%d", id), nil)
	return err
}

func (client *Client) Collect(ctx context.Context) error {
	_, err := send[map[string]any](client, client.long, ctx, http.MethodPost, "/collect", map[string]any{})
	return err
}

func (client *Client) Media(ctx context.Context, path string) ([]byte, error) {
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, client.BaseURL()+path, nil)
	if err != nil {
		return nil, err
	}
	client.authorize(request)
	response, err := client.http.Do(request)
	if err != nil {
		return nil, err
	}
	defer response.Body.Close()
	if response.StatusCode < 200 || response.StatusCode >= 300 {
		return nil, fmt.Errorf("image request returned HTTP %d", response.StatusCode)
	}
	return io.ReadAll(io.LimitReader(response.Body, 10_000_001))
}

func (client *Client) Events(ctx context.Context, output chan<- Event) error {
	ctx, cancel := client.untilReconfigured(ctx)
	defer cancel()
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, client.BaseURL()+"/events", nil)
	if err != nil {
		return err
	}
	client.authorize(request)
	request.Header.Set("Accept", "text/event-stream")
	streamClient := &http.Client{
		Transport:     client.http.Transport,
		CheckRedirect: client.http.CheckRedirect,
		Jar:           client.http.Jar,
	}
	response, err := streamClient.Do(request)
	if err != nil {
		return err
	}
	defer response.Body.Close()
	if response.StatusCode < 200 || response.StatusCode >= 300 {
		return fmt.Errorf("event stream returned HTTP %d", response.StatusCode)
	}
	if !emit(ctx, output, Event{}) {
		return ctx.Err()
	}
	scanner := bufio.NewScanner(response.Body)
	scanner.Buffer(make([]byte, 0, 64*1024), maximumEventBytes)
	var name string
	for scanner.Scan() {
		line := scanner.Text()
		if value, found := strings.CutPrefix(line, "event: "); found {
			name = value
			continue
		}
		data, found := strings.CutPrefix(line, "data: ")
		if found && !emit(ctx, output, Event{Name: name, Data: []byte(data)}) {
			return ctx.Err()
		}
	}
	return scanner.Err()
}

func emit(ctx context.Context, output chan<- Event, event Event) bool {
	select {
	case output <- event:
		return true
	case <-ctx.Done():
		return false
	}
}

func (client *Client) SetProviderKey(ctx context.Context, name, key string) error {
	_, err := do[map[string]bool](client, ctx, http.MethodPut, providerPath(name, "key"), map[string]string{"key": key})
	return err
}

func (client *Client) DeleteProviderKey(ctx context.Context, name string) error {
	_, err := do[map[string]bool](client, ctx, http.MethodDelete, providerPath(name, "key"), nil)
	return err
}

func (client *Client) Models(ctx context.Context, name string) ([]string, error) {
	return do[[]string](client, ctx, http.MethodGet, providerPath(name, "models"), nil)
}

func (client *Client) TestProvider(ctx context.Context) error {
	_, err := send[map[string]bool](client, client.long, ctx, http.MethodPost, "/providers/test", map[string]any{})
	return err
}

func (client *Client) UpdateNote(ctx context.Context, id int, markdown string) error {
	_, err := do[Note](client, ctx, http.MethodPatch, fmt.Sprintf("/notes/%d", id), map[string]string{"markdown": markdown})
	return err
}

func providerPath(name, resource string) string {
	return "/providers/" + url.PathEscape(name) + "/" + resource
}

func (client *Client) authorize(request *http.Request) {
	request.Header.Set("Authorization", "Bearer "+client.Token())
}

func do[T any](client *Client, ctx context.Context, method, path string, body any) (T, error) {
	return send[T](client, client.http, ctx, method, path, body)
}

func send[T any](client *Client, transport *http.Client, ctx context.Context, method, path string, body any) (T, error) {
	var result T
	var requestBody io.Reader
	if body != nil {
		encoded, err := json.Marshal(body)
		if err != nil {
			return result, err
		}
		requestBody = bytes.NewReader(encoded)
	}
	request, err := http.NewRequestWithContext(ctx, method, client.BaseURL()+path, requestBody)
	if err != nil {
		return result, err
	}
	client.authorize(request)
	request.Header.Set("Accept", "application/json")
	if body != nil {
		request.Header.Set("Content-Type", "application/json")
	}
	response, err := transport.Do(request)
	if err != nil {
		return result, err
	}
	defer response.Body.Close()
	var envelope struct {
		Data  T         `json:"data"`
		Error *APIError `json:"error"`
	}
	if err := json.NewDecoder(io.LimitReader(response.Body, 5_000_001)).Decode(&envelope); err != nil {
		return result, err
	}
	if response.StatusCode < 200 || response.StatusCode >= 300 {
		if envelope.Error != nil && envelope.Error.Message != "" {
			return result, errors.New(envelope.Error.Message)
		}
		return result, fmt.Errorf("request returned HTTP %s", strconv.Itoa(response.StatusCode))
	}
	return envelope.Data, nil
}

func articlePath(id int) string {
	return fmt.Sprintf("/articles/%d", id)
}
