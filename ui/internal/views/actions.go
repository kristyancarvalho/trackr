package views

import (
	"context"
	"errors"
	"strings"

	"github.com/diamondburned/gotk4/pkg/gdk/v4"
	"github.com/diamondburned/gotk4/pkg/glib/v2"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

type selection struct {
	start         int
	end           int
	quoted        string
	translationID *int
}

func (view *Window) toggleSaved() {
	if article := view.reader.article; article != nil {
		view.updateMark("saved", !article.Saved)
	}
}

func (view *Window) toggleFavorite() {
	if article := view.reader.article; article != nil {
		view.updateMark("favorite", !article.Favorite)
	}
}

func (view *Window) updateMark(key string, value bool) {
	id := view.reader.article.ID
	request(view, func(ctx context.Context) (api.Article, error) {
		return view.client.PatchArticle(ctx, id, map[string]bool{key: value})
	}, func(article api.Article) {
		if view.reader.article != nil && view.reader.article.ID == id {
			view.reader.article = &article
			view.renderSelected()
		}
	})
}

func (view *Window) translate() {
	article := view.reader.article
	if article == nil {
		return
	}
	if view.reader.translation != nil {
		view.reader.translation = nil
		view.renderText(*article)
		return
	}
	id := article.ID
	request(view, func(ctx context.Context) (api.Translation, error) {
		settings, err := view.client.Config(ctx)
		if err != nil {
			return api.Translation{}, err
		}
		return view.client.Translate(ctx, id, nestedString(settings, "translation", "target_language"))
	}, func(translation api.Translation) {
		if view.reader.article != nil && view.reader.article.ID == id {
			view.reader.translation = &translation
			view.renderText(*view.reader.article)
		}
	})
}

func (view *Window) currentSelection() (selection, bool) {
	buffer := view.reader.body.Buffer()
	start, end, selected := buffer.SelectionBounds()
	if !selected || strings.TrimSpace(buffer.Text(start, end, true)) == "" {
		return selection{}, false
	}
	result := selection{start: start.Offset(), end: end.Offset(), quoted: buffer.Text(start, end, true)}
	if view.reader.translation != nil {
		id := view.reader.translation.ID
		result.translationID = &id
	}
	return result, true
}

func (view *Window) createHighlight(ctx context.Context, articleID int, selected selection) (api.Highlight, error) {
	return view.client.CreateHighlight(ctx, articleID, selected.start, selected.end, selected.quoted, selected.translationID)
}

func (view *Window) highlightSelection() {
	article := view.reader.article
	if article == nil {
		return
	}
	selected, ok := view.currentSelection()
	if !ok {
		view.showError(errors.New(view.text("select_text")))
		return
	}
	id := article.ID
	view.perform(func(ctx context.Context) error {
		_, err := view.createHighlight(ctx, id, selected)
		return err
	}, func() { view.openArticle(id) })
}

func (view *Window) addNote() {
	article := view.reader.article
	if article == nil {
		return
	}
	id := article.ID
	selected, hasSelection := view.currentSelection()
	dialog := gtk.NewDialog()
	dialog.SetTitle(view.text("note_prompt"))
	dialog.SetTransientFor(&view.window.Window)
	dialog.SetModal(true)
	entry := gtk.NewEntry()
	entry.SetPlaceholderText(view.text("note_prompt"))
	dialog.ContentArea().Append(entry)
	dialog.AddButton(view.text("cancel"), int(gtk.ResponseCancel))
	dialog.AddButton(view.text("apply"), int(gtk.ResponseAccept))
	dialog.ConnectResponse(func(response int) {
		value := strings.TrimSpace(entry.Text())
		dialog.Close()
		if response != int(gtk.ResponseAccept) || value == "" {
			return
		}
		view.perform(func(ctx context.Context) error {
			var highlightID *int
			if hasSelection {
				highlight, err := view.createHighlight(ctx, id, selected)
				if err != nil {
					return err
				}
				highlightID = &highlight.ID
			}
			_, err := view.client.CreateNote(ctx, id, value, highlightID)
			return err
		}, func() { view.openArticle(id) })
	})
	dialog.Present()
}

func (view *Window) deleteHighlight(id int) {
	view.deleteAnnotation(func(ctx context.Context) error { return view.client.DeleteHighlight(ctx, id) })
}

func (view *Window) deleteNote(id int) {
	view.deleteAnnotation(func(ctx context.Context) error { return view.client.DeleteNote(ctx, id) })
}

func (view *Window) deleteAnnotation(remove func(context.Context) error) {
	if article := view.reader.article; article != nil {
		id := article.ID
		view.perform(remove, func() { view.openArticle(id) })
	}
}

func (view *Window) collect() {
	if view.client == nil {
		return
	}
	view.status.SetText(view.text("loading"))
	view.perform(view.client.Collect, func() {
		view.refreshSidebar()
		view.reload()
	})
}

func (view *Window) attachShortcuts() {
	controller := gtk.NewShortcutController()
	controller.SetScope(gtk.ShortcutScopeGlobal)
	shortcuts := map[uint]func(){
		gdk.KEY_j: func() { view.moveSelection(1) },
		gdk.KEY_k: func() { view.moveSelection(-1) },
		gdk.KEY_s: view.toggleSaved,
		gdk.KEY_f: view.toggleFavorite,
		gdk.KEY_h: view.highlightSelection,
		gdk.KEY_n: view.addNote,
		gdk.KEY_t: view.translate,
	}
	for key, callback := range shortcuts {
		action := gtk.NewCallbackAction(func(gtk.Widgetter, *glib.Variant) bool {
			if view.typing() {
				return false
			}
			callback()
			return true
		})
		trigger := gtk.NewKeyvalTrigger(key, gdk.ModifierType(0))
		controller.AddShortcut(gtk.NewShortcut(trigger, action))
	}
	view.window.AddController(controller)
}

func (view *Window) typing() bool {
	_, editing := view.window.Focus().(*gtk.Text)
	return editing || view.window.VisibleDialog() != nil
}
