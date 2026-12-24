package views

import (
	"context"
	"fmt"
	"slices"
	"strings"

	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

const shownModels = 200

type providerGuide struct {
	title   string
	keyPage string
}

var (
	providerGuides = map[string]providerGuide{
		"openrouter":  {"OpenRouter", "https://openrouter.ai/settings/keys"},
		"huggingface": {"Hugging Face", "https://huggingface.co/settings/tokens"},
		"openai":      {"OpenAI", "https://platform.openai.com/api-keys"},
		"anthropic":   {"Anthropic", "https://platform.claude.com/settings/keys"},
		"google":      {"Google Gemini", "https://aistudio.google.com/apikey"},
	}
	targetLanguages = []string{"pt-BR", "en", "es", "fr", "de", "it", "ja", "zh-CN", "ko", "ru"}
)

type aiForm struct {
	dialog   *adw.PreferencesDialog
	settings map[string]any
	provider api.Provider
}

func (view *Window) fillAIPage(dialog *adw.PreferencesDialog, page *adw.PreferencesPage, data preferences) {
	current := nestedString(data.settings, "translation", "provider")
	form := aiForm{dialog: dialog, settings: data.settings}
	names := []string{view.text("choose_one")}
	selected := 0
	for index, provider := range data.providers {
		names = append(names, providerTitle(provider.Name))
		if provider.Name == current {
			selected, form.provider = index+1, provider
		}
	}
	group := view.preferencesGroup("step_provider")
	group.Add(view.comboRow("provider", "help_provider", names, selected, func(index int) {
		name := ""
		if index > 0 {
			name = data.providers[index-1].Name
		}
		view.reopenAI(dialog, map[string]any{"translation": map[string]any{"provider": optional(name), "model": nil}})
	}))
	page.Add(group)
	if form.provider.Name != "" {
		page.Add(view.keyGroup(form))
		page.Add(view.modelGroup(form))
	}
	page.Add(view.translationGroup(form))
}

func (view *Window) reopenAI(dialog *adw.PreferencesDialog, changes map[string]any) {
	view.perform(func(ctx context.Context) error { return view.client.PatchConfig(ctx, changes) }, func() {
		dialog.ForceClose()
		view.openPreferences(aiPage)
	})
}

func providerTitle(name string) string {
	if guide, known := providerGuides[name]; known {
		return guide.title
	}
	return name
}

func (view *Window) keyGroup(form aiForm) *adw.PreferencesGroup {
	group := view.preferencesGroup("step_key")
	group.SetHeaderSuffix(view.dialogHelp("help_key"))
	status := adw.NewActionRow()
	status.SetTitle(view.text(pick(form.provider.KeyPresent, "key_detected", "key_missing")))
	if form.provider.KeySource != "" {
		status.SetSubtitle(view.text("key_source_" + form.provider.KeySource))
	}
	status.AddPrefix(gtk.NewImageFromIconName(pick(form.provider.KeyPresent, "object-select-symbolic", "dialog-warning-symbolic")))
	if form.provider.KeySource == "app" {
		status.AddSuffix(view.removeKeyButton(form))
	}
	group.Add(status)
	entry := adw.NewPasswordEntryRow()
	entry.SetTitle(view.text("paste_key"))
	entry.SetShowApplyButton(true)
	entry.ConnectApply(func() { view.storeKey(form, entry.Text()) })
	group.Add(entry)
	if guide, known := providerGuides[form.provider.Name]; known {
		link := view.dialogButton("web-browser-symbolic", "get_key")
		link.ConnectClicked(func() { view.openLink(guide.keyPage) })
		group.Add(link)
	}
	return group
}

func (view *Window) storeKey(form aiForm, key string) {
	view.perform(func(ctx context.Context) error {
		return view.client.SetProviderKey(ctx, form.provider.Name, key)
	}, func() {
		form.dialog.ForceClose()
		view.openPreferences(aiPage)
	})
}

func (view *Window) removeKeyButton(form aiForm) *gtk.Button {
	button := gtk.NewButtonFromIconName("edit-delete-symbolic")
	button.AddCSSClass("flat")
	button.SetVAlign(gtk.AlignCenter)
	button.SetTooltipText(view.text("remove_key"))
	button.ConnectClicked(func() {
		view.perform(func(ctx context.Context) error {
			return view.client.DeleteProviderKey(ctx, form.provider.Name)
		}, func() {
			form.dialog.ForceClose()
			view.openPreferences(aiPage)
		})
	})
	return button
}

func (view *Window) modelGroup(form aiForm) *adw.PreferencesGroup {
	group := view.preferencesGroup("step_model")
	group.SetHeaderSuffix(view.dialogHelp("help_model"))
	model := preferenceEntry(view.text("model"), nestedString(form.settings, "translation", "model"))
	model.SetShowApplyButton(true)
	store := func(name string) {
		view.save(map[string]any{"translation": map[string]any{"model": optional(name)}})
	}
	model.ConnectApply(func() { store(value(model)) })
	model.AddSuffix(view.modelPicker(form, func(name string) {
		model.SetText(name)
		store(name)
	}))
	group.Add(model)
	if form.provider.BaseURL != "" || providerGuides[form.provider.Name].title == "" {
		group.Add(view.baseURLRow(form))
	}
	test := view.dialogButton("media-playback-start-symbolic", "test_connection")
	test.ConnectClicked(func() {
		form.dialog.AddToast(adw.NewToast(view.text("testing")))
		view.testConnection(form.dialog)
	})
	group.Add(test)
	return group
}

func (view *Window) testConnection(dialog *adw.PreferencesDialog) {
	go func() {
		err := view.client.TestProvider(context.Background())
		onMain(func() {
			message := view.text("test_ok")
			if err != nil {
				message = err.Error()
			}
			toast := adw.NewToast(message)
			toast.SetUseMarkup(false)
			dialog.AddToast(toast)
		})
	}()
}

func (view *Window) baseURLRow(form aiForm) *adw.EntryRow {
	row := preferenceEntry(view.text("provider_base_url"), form.provider.BaseURL)
	row.SetShowApplyButton(true)
	row.ConnectApply(func() {
		view.save(map[string]any{"providers": map[string]any{form.provider.Name: map[string]any{
			"api_key_env": form.provider.APIKeyEnv,
			"base_url":    optional(value(row)),
		}}})
	})
	return row
}

func (view *Window) modelPicker(form aiForm, choose func(string)) *gtk.MenuButton {
	button := gtk.NewMenuButton()
	button.SetIconName("view-list-symbolic")
	button.AddCSSClass("flat")
	button.SetVAlign(gtk.AlignCenter)
	button.SetTooltipText(view.text("list_models"))
	search := gtk.NewSearchEntry()
	status := label(view.text("loading_models"), dimClass)
	list := gtk.NewBox(gtk.OrientationVertical, 0)
	scroller := scrolled(list)
	scroller.SetMinContentHeight(320)
	scroller.SetMinContentWidth(360)
	box := gtk.NewBox(gtk.OrientationVertical, 6)
	box.Append(search)
	box.Append(status)
	box.Append(scroller)
	popover := gtk.NewPopover()
	popover.SetChild(box)
	button.SetPopover(popover)
	var models []string
	show := func() {
		view.showModels(list, status, models, search.Text(), func(name string) {
			popover.Popdown()
			choose(name)
		})
	}
	search.ConnectSearchChanged(show)
	popover.ConnectShow(func() {
		if models != nil {
			return
		}
		go func() {
			found, err := view.client.Models(context.Background(), form.provider.Name)
			onMain(func() {
				if err != nil {
					status.SetText(err.Error())
					return
				}
				models = found
				show()
			})
		}()
	})
	return button
}

func (view *Window) showModels(list *gtk.Box, status *gtk.Label, models []string, query string, choose func(string)) {
	clearBox(list)
	needle := strings.ToLower(strings.TrimSpace(query))
	matches := slices.DeleteFunc(slices.Clone(models), func(name string) bool {
		return !strings.Contains(strings.ToLower(name), needle)
	})
	status.SetText(fmt.Sprintf(view.text("model_count"), len(matches)))
	for _, name := range matches[:min(len(matches), shownModels)] {
		button := gtk.NewButton()
		button.SetChild(label(name))
		button.AddCSSClass("flat")
		button.ConnectClicked(func() { choose(name) })
		list.Append(button)
	}
}

func (view *Window) translationGroup(form aiForm) *adw.PreferencesGroup {
	group := view.preferencesGroup("step_translation")
	languages := slices.Clone(targetLanguages)
	current := nestedString(form.settings, "translation", "target_language")
	if !slices.Contains(languages, current) {
		languages = append(languages, current)
	}
	names := make([]string, len(languages))
	for index, code := range languages {
		names[index] = languageName(code)
	}
	group.Add(view.comboRow("target_language", "help_target_language", names, slices.Index(languages, current), func(index int) {
		view.save(map[string]any{"translation": map[string]any{"target_language": languages[index]}})
	}))
	rerank := boolValue(nestedMap(form.settings, "ranking")["ai_rerank"])
	group.Add(view.switchRow("ai_rerank", "help_rerank", rerank, func(active bool) {
		view.save(map[string]any{"ranking": map[string]any{"ai_rerank": active}})
	}))
	return group
}
