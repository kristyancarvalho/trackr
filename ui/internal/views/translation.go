package views

import (
	"context"
	"fmt"

	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

type translationBar struct {
	revealer     *gtk.Revealer
	spinner      *gtk.Spinner
	message      *gtk.Label
	action       *gtk.Button
	pending      map[int]bool
	keepOriginal map[int]bool
}

func (view *Window) buildTranslationBar() gtk.Widgetter {
	bar := &view.reader.translationBar
	bar.pending = map[int]bool{}
	bar.keepOriginal = map[int]bool{}
	row := gtk.NewBox(gtk.OrientationHorizontal, 10)
	row.AddCSSClass("translation-bar")
	bar.spinner = gtk.NewSpinner()
	row.Append(bar.spinner)
	bar.message = label("", "heading")
	bar.message.SetHExpand(true)
	row.Append(bar.message)
	bar.action = gtk.NewButton()
	bar.action.ConnectClicked(view.translate)
	row.Append(bar.action)
	bar.revealer = gtk.NewRevealer()
	bar.revealer.SetChild(row)
	view.localize(view.showTranslationState)
	return bar.revealer
}

func (view *Window) showTranslationState() {
	bar := &view.reader.translationBar
	article := view.reader.article
	if bar.revealer == nil || article == nil {
		return
	}
	pending := bar.pending[article.ID]
	translation := view.reader.translation
	saved := view.savedTranslation(*article)
	bar.spinner.SetVisible(pending)
	bar.spinner.SetSpinning(pending)
	bar.action.SetVisible(!pending)
	switch {
	case pending:
		bar.message.SetText(view.text("translating"))
	case translation != nil:
		bar.message.SetText(fmt.Sprintf(view.text("translated_to"), languageName(translation.Language)))
		bar.action.SetLabel(view.text("see_original"))
	case saved != nil:
		bar.message.SetText(view.text("translation_saved"))
		bar.action.SetLabel(view.text("see_translation"))
	}
	bar.revealer.SetRevealChild(pending || translation != nil || saved != nil)
	view.reader.translate.SetSensitive(!pending)
}

func (view *Window) savedTranslation(article api.Article) *api.Translation {
	for index := range article.Translations {
		if article.Translations[index].Language == view.targetLanguage {
			return &article.Translations[index]
		}
	}
	return nil
}

func (view *Window) preferredTranslation(article api.Article) *api.Translation {
	if view.reader.translationBar.keepOriginal[article.ID] {
		return nil
	}
	return view.savedTranslation(article)
}

func (view *Window) showTranslation(translation *api.Translation) {
	view.reader.translation = translation
	view.renderSelected()
}

func (view *Window) translate() {
	article := view.reader.article
	bar := &view.reader.translationBar
	if article == nil || bar.pending[article.ID] {
		return
	}
	view.closeComposer()
	if view.reader.translation != nil {
		bar.keepOriginal[article.ID] = true
		view.showTranslation(nil)
		return
	}
	delete(bar.keepOriginal, article.ID)
	if saved := view.savedTranslation(*article); saved != nil {
		view.showTranslation(saved)
		return
	}
	view.startTranslation(article.ID)
}

func (view *Window) startTranslation(id int) {
	request(view, view.client.Config, func(settings map[string]any) {
		if nestedString(settings, "translation", "provider") == "" || nestedString(settings, "translation", "model") == "" {
			view.toast(view.text("configure_ai"))
			view.openPreferences(aiPage)
			return
		}
		view.requestTranslation(id, nestedString(settings, "translation", "target_language"))
	})
}

func (view *Window) requestTranslation(id int, language string) {
	view.reader.translationBar.pending[id] = true
	view.showTranslationState()
	go func() {
		translation, err := view.client.Translate(context.Background(), id, language)
		onMain(func() { view.finishTranslation(id, translation, err) })
	}()
}

func (view *Window) finishTranslation(id int, translation api.Translation, err error) {
	delete(view.reader.translationBar.pending, id)
	if err != nil {
		view.showError(err)
		view.showTranslationState()
		return
	}
	article := view.reader.article
	if article == nil || article.ID != id {
		view.showTranslationState()
		return
	}
	article.Translations = append(article.Translations, translation)
	view.showTranslation(&translation)
}
