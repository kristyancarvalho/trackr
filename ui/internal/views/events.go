package views

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"
	"time"

	"github.com/diamondburned/gotk4/pkg/gio/v2"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

const (
	streamLifetime  = 30 * time.Minute
	retryDelay      = time.Second
	collectionEvent = "collection.finished"
	progressEvent   = "translation.progress"
	rankedEvent     = "articles.ranked"
)

type collection struct {
	NewArticles int      `json:"new_articles"`
	Titles      []string `json:"titles"`
}

func (view *Window) watchEvents() {
	go func() {
		for {
			view.listen()
			time.Sleep(retryDelay)
		}
	}()
}

func (view *Window) listen() {
	ctx, cancel := context.WithTimeout(context.Background(), streamLifetime)
	defer cancel()
	events := make(chan api.Event, 4)
	finished := make(chan error, 1)
	go func() {
		finished <- view.client.Events(ctx, events)
		close(events)
	}()
	for event := range events {
		onMain(func() { view.handleEvent(event) })
	}
	if err := <-finished; err != nil && ctx.Err() == nil && view.client.Configured() {
		onMain(func() { view.status.SetText(view.text("reconnecting")) })
	}
}

func (view *Window) handleEvent(event api.Event) {
	if event.Name == progressEvent {
		view.handleProgress(event.Data)
		return
	}
	if event.Name != "" && event.Name != collectionEvent && event.Name != rankedEvent {
		return
	}
	view.refreshSidebar()
	view.reload()
	var result collection
	if event.Name == collectionEvent && json.Unmarshal(event.Data, &result) == nil && result.NewArticles > 0 {
		view.announce(result)
	}
}

func (view *Window) announce(result collection) {
	title := view.text("new_article")
	if result.NewArticles > 1 {
		title = fmt.Sprintf(view.text("new_articles"), result.NewArticles)
	}
	if !view.notify {
		return
	}
	view.toast(title)
	notification := gio.NewNotification(title)
	notification.SetIcon(gio.NewThemedIcon(view.application.ApplicationID()))
	notification.SetBody(strings.Join(result.Titles, "\n"))
	notification.SetDefaultAction("app.show")
	view.application.SendNotification("new-articles", notification)
}
