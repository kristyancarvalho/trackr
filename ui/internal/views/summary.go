package views

import (
	"context"

	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

type summaryCard struct {
	revealer *gtk.Revealer
	spinner  *gtk.Spinner
	body     *gtk.Label
	button   *gtk.Button
	pending  map[int]bool
	open     map[int]bool
}

func (view *Window) buildSummaryCard() gtk.Widgetter {
	card := &view.reader.summaryCard
	card.pending = map[int]bool{}
	card.open = map[int]bool{}
	box := gtk.NewBox(gtk.OrientationVertical, 8)
	box.AddCSSClass("card")
	box.AddCSSClass("summary-card")
	header := gtk.NewBox(gtk.OrientationHorizontal, 8)
	title := label("TL;DR", "heading")
	title.SetHExpand(true)
	header.Append(title)
	card.spinner = gtk.NewSpinner()
	header.Append(card.spinner)
	closing := view.iconButton("window-close-symbolic", "close_summary")
	closing.ConnectClicked(view.toggleSummary)
	header.Append(closing)
	box.Append(header)
	card.body = label("")
	card.body.SetSelectable(true)
	box.Append(card.body)
	card.revealer = gtk.NewRevealer()
	card.revealer.SetChild(box)
	view.localize(view.showSummaryState)
	return card.revealer
}

func (view *Window) savedSummary(article api.Article) *api.Summary {
	for index := range article.Summaries {
		if article.Summaries[index].Language == view.targetLanguage {
			return &article.Summaries[index]
		}
	}
	return nil
}

func (view *Window) showSummaryState() {
	card := &view.reader.summaryCard
	article := view.reader.article
	if card.revealer == nil || article == nil {
		return
	}
	pending := card.pending[article.ID]
	saved := view.savedSummary(*article)
	visible := card.open[article.ID] && (pending || saved != nil)
	card.spinner.SetVisible(pending)
	card.spinner.SetSpinning(pending)
	switch {
	case pending:
		card.body.SetText(view.text("summarizing"))
	case saved != nil:
		card.body.SetText(saved.Text)
	}
	card.revealer.SetRevealChild(visible)
	card.revealer.SetVisible(visible)
	setActive(card.button, visible)
}

func (view *Window) toggleSummary() {
	article := view.reader.article
	card := &view.reader.summaryCard
	if article == nil {
		return
	}
	id := article.ID
	if card.open[id] && (card.pending[id] || view.savedSummary(*article) != nil) {
		card.open[id] = false
		view.showSummaryState()
		return
	}
	card.open[id] = true
	if card.pending[id] || view.savedSummary(*article) != nil {
		view.showSummaryState()
		view.reader.scroller.VAdjustment().SetValue(0)
		return
	}
	view.withAI(func(language string) { view.requestSummary(id, language) })
}

func (view *Window) requestSummary(id int, language string) {
	card := &view.reader.summaryCard
	if card.pending[id] {
		return
	}
	card.pending[id] = true
	view.showSummaryState()
	view.reader.scroller.VAdjustment().SetValue(0)
	go func() {
		summary, err := view.client.Summarize(context.Background(), id, language)
		onMain(func() { view.finishSummary(id, summary, err) })
	}()
}

func (view *Window) finishSummary(id int, summary api.Summary, err error) {
	card := &view.reader.summaryCard
	delete(card.pending, id)
	article := view.reader.article
	if err != nil {
		card.open[id] = false
		view.showError(err)
	} else if article != nil && article.ID == id {
		article.Summaries = append(article.Summaries, summary)
	}
	view.showSummaryState()
}
