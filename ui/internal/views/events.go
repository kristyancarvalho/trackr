package views

import (
	"context"
	"time"
)

const (
	streamLifetime = 30 * time.Minute
	retryDelay     = time.Second
)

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
	events := make(chan string, 4)
	finished := make(chan error, 1)
	go func() {
		finished <- view.client.Events(ctx, events)
		close(events)
	}()
	for event := range events {
		if event == "" || event == "collection.finished" {
			onMain(func() {
				view.refreshSidebar()
				view.reload()
			})
		}
	}
	if err := <-finished; err != nil && ctx.Err() == nil {
		onMain(func() { view.status.SetText(view.text("reconnecting")) })
	}
}
