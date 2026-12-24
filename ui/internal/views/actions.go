package views

import (
	"context"
	"errors"

	"github.com/diamondburned/gotk4/pkg/gdk/v4"
	"github.com/diamondburned/gotk4/pkg/gio/v2"
	"github.com/diamondburned/gotk4/pkg/glib/v2"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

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
			view.renderMarks(article)
		}
	})
}

func (view *Window) translate() {
	article := view.reader.article
	if article == nil {
		return
	}
	view.closeComposer()
	if view.reader.translation != nil {
		view.reader.translation = nil
		view.renderSelected()
		return
	}
	id := article.ID
	view.status.SetText(view.text("translating"))
	request(view, func(ctx context.Context) (map[string]any, error) {
		return view.client.Config(ctx)
	}, func(settings map[string]any) {
		if nestedString(settings, "translation", "provider") == "" || nestedString(settings, "translation", "model") == "" {
			view.status.SetText("")
			view.toast(view.text("configure_ai"))
			view.openPreferences(aiPage)
			return
		}
		view.requestTranslation(id, nestedString(settings, "translation", "target_language"))
	})
}

func (view *Window) requestTranslation(id int, language string) {
	request(view, func(ctx context.Context) (api.Translation, error) {
		return view.client.Translate(ctx, id, language)
	}, func(translation api.Translation) {
		if view.reader.article != nil && view.reader.article.ID == id {
			view.reader.translation = &translation
			view.renderSelected()
			view.status.SetText(languageName(translation.Language))
		}
	})
}

func (view *Window) highlightSelection() {
	article := view.reader.article
	if article == nil {
		return
	}
	selected, ok := view.currentSelection()
	if !ok {
		view.toast(view.text("select_text"))
		return
	}
	id, existing := article.ID, article.Highlights
	view.perform(func(ctx context.Context) error {
		_, err := view.ensureHighlight(ctx, id, selected, existing)
		return err
	}, func() { view.openArticle(id) })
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
		view.showError(errors.New(view.text("backend_error")))
		return
	}
	view.status.SetText(view.text("collecting"))
	view.perform(view.client.Collect, func() {
		view.refreshSidebar()
		view.reload()
	})
}

func (view *Window) addActions() {
	show := gio.NewSimpleAction("show", nil)
	show.ConnectActivate(func(*glib.Variant) { view.Present() })
	view.application.AddAction(show)
	quit := gio.NewSimpleAction("quit", nil)
	quit.ConnectActivate(func(*glib.Variant) { view.application.Quit() })
	view.application.AddAction(quit)
	view.application.SetAccelsForAction("app.quit", []string{"<Control>q"})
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
	switch focused := view.window.Focus().(type) {
	case *gtk.Text:
		return true
	case *gtk.TextView:
		return focused.Editable()
	}
	return view.window.VisibleDialog() != nil
}
