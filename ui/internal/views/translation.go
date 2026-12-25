package views

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"

	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

type partialTranslation struct {
	completed  int
	total      int
	paragraphs []string
}

type translationBar struct {
	revealer     *gtk.Revealer
	spinner      *gtk.Spinner
	message      *gtk.Label
	action       *gtk.Button
	pending      map[int]*partialTranslation
	keepOriginal map[int]bool
}

func (view *Window) buildTranslationBar() gtk.Widgetter {
	bar := &view.reader.translationBar
	bar.pending = map[int]*partialTranslation{}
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
	partial := bar.pending[article.ID]
	pending := partial != nil
	translation := view.reader.translation
	saved := view.savedTranslation(*article)
	bar.spinner.SetVisible(pending)
	bar.spinner.SetSpinning(pending)
	bar.action.SetVisible(!pending)
	switch {
	case pending:
		text := view.text("translating")
		if partial.total > 1 {
			text = fmt.Sprintf("%s %d/%d", text, partial.completed, partial.total)
		}
		bar.message.SetText(text)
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
	if article == nil || bar.pending[article.ID] != nil {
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
	view.withAI(func(language string) { view.requestTranslation(id, language) })
}

func (view *Window) withAI(use func(language string)) {
	request(view, view.client.Config, func(settings map[string]any) {
		if nestedString(settings, "translation", "provider") == "" || nestedString(settings, "translation", "model") == "" {
			view.toast(view.text("configure_ai"))
			view.openPreferences(aiPage)
			return
		}
		use(nestedString(settings, "translation", "target_language"))
	})
}

func (view *Window) requestTranslation(id int, language string) {
	view.reader.translationBar.pending[id] = &partialTranslation{}
	view.showTranslationState()
	go func() {
		translation, err := view.client.Translate(context.Background(), id, language)
		onMain(func() { view.finishTranslation(id, translation, err) })
	}()
}

func (view *Window) handleProgress(data []byte) {
	var progress api.TranslationProgress
	if json.Unmarshal(data, &progress) != nil {
		return
	}
	partial := view.reader.translationBar.pending[progress.ArticleID]
	article := view.reader.article
	if partial == nil || article == nil || article.ID != progress.ArticleID {
		return
	}
	partial.completed, partial.total = max(partial.completed, progress.Completed), progress.Total
	if progress.Preview != "" {
		partial.paragraphs = []string{progress.Preview}
		view.showTranslationState()
		view.showPartialText()
		return
	}
	if partial.paragraphs == nil {
		partial.paragraphs = paragraphs(article.Text)
	}
	if progress.Start < 0 || progress.Start+len(progress.Paragraphs) > len(partial.paragraphs) {
		return
	}
	copy(partial.paragraphs[progress.Start:], progress.Paragraphs)
	view.showTranslationState()
	view.showPartialText()
}

func (view *Window) showPartialText() {
	article := view.reader.article
	if article == nil {
		return
	}
	partial := view.reader.translationBar.pending[article.ID]
	if partial == nil || partial.paragraphs == nil || view.reader.translation != nil {
		return
	}
	view.reader.links = nil
	view.reader.body.Buffer().SetText(strings.Join(partial.paragraphs, "\n\n"))
}

func paragraphs(text string) []string {
	var result []string
	for _, line := range strings.Split(text, "\n") {
		if line = strings.TrimSpace(line); line != "" {
			result = append(result, line)
		}
	}
	return result
}

func (view *Window) finishTranslation(id int, translation api.Translation, err error) {
	delete(view.reader.translationBar.pending, id)
	if err != nil {
		view.showError(err)
		view.renderSelected()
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
