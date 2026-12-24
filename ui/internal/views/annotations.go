package views

import (
	"context"
	"errors"
	"strings"

	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

type draft struct {
	noteID      *int
	highlightID *int
	selection   *selection
}

type panel struct {
	composer *gtk.Box
	quote    *gtk.Label
	editor   *gtk.TextView
	cards    *gtk.Box
	draft    draft
}

func (view *Window) buildPanel() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 10)
	setMargins(box, 10, 10)
	header := gtk.NewBox(gtk.OrientationHorizontal, 6)
	title := label("", "title-4")
	title.SetHExpand(true)
	view.localize(func() { title.SetText(view.text("annotations")) })
	header.Append(title)
	header.Append(view.helpButton("help_annotations"))
	add := view.iconButton("list-add-symbolic", "note")
	add.ConnectClicked(view.addNote)
	header.Append(add)
	box.Append(header)
	box.Append(view.buildComposer())
	view.panel.cards = gtk.NewBox(gtk.OrientationVertical, 10)
	box.Append(scrolled(view.panel.cards))
	return box
}

func (view *Window) buildComposer() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 8)
	box.AddCSSClass("card")
	inner := gtk.NewBox(gtk.OrientationVertical, 8)
	setMargins(inner, 10, 10)
	view.panel.quote = label("")
	inner.Append(view.panel.quote)
	view.panel.editor = gtk.NewTextView()
	view.panel.editor.SetWrapMode(gtk.WrapWordChar)
	view.panel.editor.SetTopMargin(8)
	view.panel.editor.SetBottomMargin(8)
	view.panel.editor.SetLeftMargin(8)
	view.panel.editor.SetRightMargin(8)
	frame := gtk.NewFrame("")
	frame.SetLabelWidget(nil)
	editor := scrolled(view.panel.editor)
	editor.SetMinContentHeight(120)
	editor.SetVExpand(false)
	frame.SetChild(editor)
	inner.Append(frame)
	buttons := gtk.NewBox(gtk.OrientationHorizontal, 8)
	buttons.SetHAlign(gtk.AlignEnd)
	cancel := view.labelButton("window-close-symbolic", "cancel")
	cancel.ConnectClicked(func() {
		view.closeComposer()
		view.renderSelected()
	})
	save := view.labelButton("object-select-symbolic", "save_note")
	save.AddCSSClass("suggested-action")
	save.ConnectClicked(view.saveNote)
	buttons.Append(cancel)
	buttons.Append(save)
	inner.Append(buttons)
	box.Append(inner)
	box.SetVisible(false)
	view.panel.composer = box
	return box
}

func (view *Window) composing() bool {
	return view.panel.composer.Visible()
}

func (view *Window) openComposer(next draft, text string) {
	view.panel.draft = next
	view.panel.editor.Buffer().SetText(text)
	view.showQuote()
	view.panel.composer.SetVisible(true)
	view.panelView.SetShowSidebar(true)
	view.renderSelected()
	view.panel.editor.GrabFocus()
}

func (view *Window) closeComposer() {
	view.panel.draft = draft{}
	view.panel.composer.SetVisible(false)
}

func (view *Window) showQuote() {
	current := view.panel.draft
	quoted := view.text("select_to_quote")
	switch {
	case current.selection != nil:
		quoted = current.selection.quoted
	case current.highlightID != nil:
		quoted = view.quoteOf(*current.highlightID)
	}
	view.panel.quote.SetText(quoted)
	view.panel.quote.SetCSSClasses([]string{"quote"})
}

func (view *Window) quoteSelection(selected selection) {
	view.panel.draft.selection = &selected
	view.panel.draft.highlightID = nil
	view.showQuote()
	view.renderText(*view.reader.article)
}

func (view *Window) quoteOf(highlightID int) string {
	for _, highlight := range view.reader.article.Highlights {
		if highlight.ID == highlightID {
			return highlight.QuotedText
		}
	}
	return ""
}

func (view *Window) addNote() {
	if view.reader.article == nil {
		return
	}
	next := draft{}
	if selected, ok := view.currentSelection(); ok {
		next.selection = &selected
	}
	view.openComposer(next, "")
}

func (view *Window) noteOnHighlight(highlight api.Highlight) {
	view.openComposer(draft{highlightID: &highlight.ID}, "")
}

func (view *Window) saveNote() {
	buffer := view.panel.editor.Buffer()
	start, end := buffer.Bounds()
	text := strings.TrimSpace(buffer.Text(start, end, false))
	article := view.reader.article
	if article == nil || text == "" {
		view.showError(errors.New(view.text("write_note")))
		return
	}
	id, current := article.ID, view.panel.draft
	existing := article.Highlights
	view.perform(func(ctx context.Context) error {
		return view.storeNote(ctx, id, current, existing, text)
	}, func() {
		view.closeComposer()
		view.openArticle(id)
	})
}

func (view *Window) storeNote(ctx context.Context, articleID int, current draft, existing []api.Highlight, text string) error {
	if current.noteID != nil {
		return view.client.UpdateNote(ctx, *current.noteID, text)
	}
	highlightID := current.highlightID
	if current.selection != nil {
		found, err := view.ensureHighlight(ctx, articleID, *current.selection, existing)
		if err != nil {
			return err
		}
		highlightID = &found
	}
	_, err := view.client.CreateNote(ctx, articleID, text, highlightID)
	return err
}

func (view *Window) ensureHighlight(ctx context.Context, articleID int, selected selection, existing []api.Highlight) (int, error) {
	for _, highlight := range existing {
		same := highlight.Start == selected.start && highlight.End == selected.end
		if same && highlight.QuotedText == selected.quoted {
			return highlight.ID, nil
		}
	}
	created, err := view.client.CreateHighlight(ctx, articleID, selected.start, selected.end, selected.quoted, selected.translationID)
	return created.ID, err
}

func (view *Window) notesFor(highlightID int) []api.Note {
	var notes []api.Note
	for _, note := range view.reader.article.Notes {
		if note.HighlightID != nil && *note.HighlightID == highlightID {
			notes = append(notes, note)
		}
	}
	return notes
}

func (view *Window) renderPanel() {
	clearBox(view.panel.cards)
	article := view.reader.article
	for _, highlight := range article.Highlights {
		view.panel.cards.Append(view.highlightCard(highlight))
	}
	for _, note := range article.Notes {
		if note.HighlightID == nil {
			card, inner := newCard()
			inner.Append(view.noteRow(note))
			view.panel.cards.Append(card)
		}
	}
	if len(article.Highlights)+len(article.Notes) == 0 {
		view.panel.cards.Append(label(view.text("no_annotations"), dimClass))
	}
}

func newCard() (*gtk.Box, *gtk.Box) {
	card := gtk.NewBox(gtk.OrientationVertical, 0)
	card.AddCSSClass("card")
	inner := gtk.NewBox(gtk.OrientationVertical, 8)
	setMargins(inner, 10, 10)
	card.Append(inner)
	return card, inner
}

func (view *Window) highlightCard(highlight api.Highlight) gtk.Widgetter {
	card, inner := newCard()
	quote := gtk.NewButton()
	quote.AddCSSClass("flat")
	text := label(highlight.QuotedText, "quote")
	if highlight.Detached {
		text.SetText(highlight.QuotedText + " (" + view.text("detached") + ")")
	}
	quote.SetChild(text)
	quote.SetTooltipText(view.text("go_to_text"))
	quote.ConnectClicked(func() { view.scrollTo(highlight) })
	inner.Append(quote)
	for _, note := range view.notesFor(highlight.ID) {
		inner.Append(view.noteRow(note))
	}
	row := gtk.NewBox(gtk.OrientationHorizontal, 4)
	row.SetHAlign(gtk.AlignEnd)
	row.Append(view.menuButton("list-add-symbolic", "note", func() { view.noteOnHighlight(highlight) }))
	row.Append(view.menuButton("edit-delete-symbolic", "remove_highlight", func() { view.deleteHighlight(highlight.ID) }))
	inner.Append(row)
	return card
}

func (view *Window) noteRow(note api.Note) gtk.Widgetter {
	row := gtk.NewBox(gtk.OrientationHorizontal, 4)
	text := label(note.Markdown)
	text.SetHExpand(true)
	text.SetSelectable(true)
	row.Append(text)
	row.Append(view.menuButton("document-edit-symbolic", "edit", func() {
		view.openComposer(draft{noteID: &note.ID, highlightID: note.HighlightID}, note.Markdown)
	}))
	row.Append(view.menuButton("edit-delete-symbolic", "remove", func() { view.deleteNote(note.ID) }))
	return row
}

func (view *Window) scrollTo(highlight api.Highlight) {
	buffer := view.reader.body.Buffer()
	location := view.reader.body.IterLocation(buffer.IterAtOffset(highlight.Start))
	_, top, ok := view.reader.body.TranslateCoordinates(view.reader.clamp, 0, float64(location.Y()))
	if ok {
		view.reader.scroller.VAdjustment().SetValue(top - 80)
	}
}
