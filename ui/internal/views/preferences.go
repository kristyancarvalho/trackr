package views

import (
	"context"
	"errors"
	"fmt"
	"strconv"
	"strings"

	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

type preferences struct {
	settings  map[string]any
	sources   []api.Source
	providers []api.Provider
	tags      []api.Tag
}

type readingForm struct {
	language   *adw.EntryRow
	provider   *adw.EntryRow
	model      *adw.EntryRow
	keyName    *adw.EntryRow
	baseURL    *adw.EntryRow
	uiLanguage *adw.EntryRow
	retention  *adw.EntryRow
	minScore   *adw.EntryRow
	rerank     *adw.SwitchRow
}

func (view *Window) openPreferences() {
	if view.client == nil {
		return
	}
	request(view, view.fetchPreferences, view.showPreferences)
}

func (view *Window) fetchPreferences(ctx context.Context) (preferences, error) {
	var result preferences
	var failures [4]error
	result.settings, failures[0] = view.client.Config(ctx)
	result.sources, failures[1] = view.client.Sources(ctx)
	result.providers, failures[2] = view.client.Providers(ctx)
	result.tags, failures[3] = view.client.Tags(ctx)
	return result, errors.Join(failures[:]...)
}

func (view *Window) showPreferences(data preferences) {
	dialog := adw.NewPreferencesDialog()
	dialog.SetTitle(view.text("preferences"))
	page := adw.NewPreferencesPage()
	page.SetTitle(view.text("preferences"))
	page.Add(view.readingGroup(dialog, data))
	page.Add(view.sourceGroup(dialog, data.sources))
	page.Add(view.tagGroup(dialog, data.tags))
	dialog.Add(page)
	dialog.Present(&view.window.Window)
}

func (view *Window) readingGroup(dialog *adw.PreferencesDialog, data preferences) *adw.PreferencesGroup {
	translation := nestedMap(data.settings, "translation")
	ranking := nestedMap(data.settings, "ranking")
	providerName := stringValue(translation["provider"])
	provider := nestedMap(nestedMap(data.settings, "providers"), providerName)
	group := adw.NewPreferencesGroup()
	group.SetTitle(view.text("reading"))
	entry := func(key, value string) *adw.EntryRow {
		row := preferenceEntry(view.text(key), value)
		group.Add(row)
		return row
	}
	form := readingForm{
		language:   entry("target_language", stringValue(translation["target_language"])),
		provider:   entry("provider", providerName),
		model:      entry("model", stringValue(translation["model"])),
		keyName:    entry("api_key_environment", providerKeyEnvironment(providerName, stringValue(provider["api_key_env"]))),
		baseURL:    entry("provider_base_url", stringValue(provider["base_url"])),
		uiLanguage: entry("interface_language", stringValue(nestedMap(data.settings, "ui")["language"])),
		retention:  entry("retention_days", stringValue(nestedMap(data.settings, "retention")["days"])),
		minScore:   entry("minimum_score", stringValue(ranking["min_score"])),
		rerank:     adw.NewSwitchRow(),
	}
	form.provider.ConnectChanged(func() {
		if name := providerKeyEnvironment(value(form.provider), ""); name != "" {
			form.keyName.SetText(name)
		}
	})
	status := gtk.NewLabel(view.providerStatus(providerName, data.providers))
	status.SetXAlign(0)
	status.SetWrap(true)
	group.Add(status)
	form.rerank.SetTitle(view.text("ai_rerank"))
	form.rerank.SetSubtitle(view.text("ai_rerank_help"))
	form.rerank.SetActive(boolValue(ranking["ai_rerank"]))
	group.Add(form.rerank)
	apply := gtk.NewButtonWithLabel(view.text("apply"))
	apply.ConnectClicked(func() { view.savePreferences(dialog, form) })
	group.Add(apply)
	return group
}

func (form readingForm) changes() (map[string]any, error) {
	days, dayError := strconv.Atoi(value(form.retention))
	threshold, thresholdError := strconv.Atoi(value(form.minScore))
	if err := errors.Join(dayError, thresholdError); err != nil {
		return nil, err
	}
	changes := map[string]any{
		"translation": map[string]any{
			"target_language": value(form.language),
			"provider":        optional(value(form.provider)),
			"model":           optional(value(form.model)),
		},
		"retention": map[string]any{"days": days},
		"ranking":   map[string]any{"min_score": threshold, "ai_rerank": form.rerank.Active()},
		"ui":        map[string]any{"language": value(form.uiLanguage)},
	}
	if name := value(form.provider); name != "" && value(form.keyName) != "" {
		changes["providers"] = map[string]any{name: map[string]any{
			"api_key_env": value(form.keyName),
			"base_url":    optional(value(form.baseURL)),
		}}
	}
	return changes, nil
}

func (view *Window) savePreferences(dialog *adw.PreferencesDialog, form readingForm) {
	changes, err := form.changes()
	if err != nil {
		view.showError(errors.New(view.text("integer_fields")))
		return
	}
	language := value(form.uiLanguage)
	view.perform(func(ctx context.Context) error { return view.client.PatchConfig(ctx, changes) }, func() {
		dialog.Close()
		view.setLanguage(language)
		view.reload()
		view.notify(view.text("preferences_saved"))
	})
}

func (view *Window) sourceGroup(dialog *adw.PreferencesDialog, sources []api.Source) *adw.PreferencesGroup {
	group := adw.NewPreferencesGroup()
	group.SetTitle(view.text("filter_sources"))
	for _, source := range sources {
		group.Add(view.sourceRow(source))
	}
	name := preferenceEntry(view.text("source_name"), "")
	address := preferenceEntry(view.text("source_url"), "")
	language := preferenceEntry(view.text("source_language"), "en")
	category := preferenceEntry(view.text("source_category"), "news")
	add := view.button("add_source")
	add.ConnectClicked(func() {
		fields := [4]string{value(name), value(address), value(language), value(category)}
		view.perform(func(ctx context.Context) error {
			_, err := view.client.CreateSource(ctx, fields[0], fields[1], fields[2], fields[3])
			return err
		}, func() {
			dialog.Close()
			view.refreshSources()
			view.notify(view.text("source_saved"))
		})
	})
	for _, row := range []*adw.EntryRow{name, address, language, category} {
		group.Add(row)
	}
	group.Add(add)
	return group
}

func (view *Window) sourceRow(source api.Source) *adw.SwitchRow {
	row := adw.NewSwitchRow()
	row.SetUseMarkup(false)
	row.SetTitle(source.Name)
	row.SetSubtitle(source.Language)
	row.SetActive(source.Enabled)
	row.Object.NotifyProperty("active", func() {
		enabled := row.Active()
		view.perform(func(ctx context.Context) error {
			_, err := view.client.PatchSource(ctx, source.ID, enabled)
			return err
		}, func() {
			view.refreshSources()
			view.reload()
		})
	})
	return row
}

func (view *Window) tagGroup(dialog *adw.PreferencesDialog, tags []api.Tag) *adw.PreferencesGroup {
	group := adw.NewPreferencesGroup()
	group.SetTitle(view.text("tags"))
	for _, tag := range tags {
		view.addTagEditor(group, tag)
	}
	name := preferenceEntry(view.text("tag_name"), "")
	keywords := preferenceEntry(view.text("tag_keywords"), "")
	add := view.button("add_tag")
	add.ConnectClicked(func() {
		title, words := value(name), splitKeywords(keywords.Text())
		view.perform(func(ctx context.Context) error {
			_, err := view.client.CreateTag(ctx, title, words)
			return err
		}, func() {
			dialog.Close()
			view.refreshTags()
			view.notify(view.text("tag_saved"))
		})
	})
	group.Add(name)
	group.Add(keywords)
	group.Add(add)
	return group
}

func (view *Window) addTagEditor(group *adw.PreferencesGroup, tag api.Tag) {
	row := gtk.NewBox(gtk.OrientationHorizontal, 8)
	name := preferenceEntry(view.text("tag_name"), tag.Name)
	keywords := preferenceEntry(view.text("tag_keywords"), strings.Join(tag.Keywords, ", "))
	save := view.button("save")
	save.ConnectClicked(func() {
		title, words := value(name), splitKeywords(keywords.Text())
		view.perform(func(ctx context.Context) error {
			_, err := view.client.PatchTag(ctx, tag.ID, title, words)
			return err
		}, func() {
			view.refreshTags()
			view.notify(view.text("tag_saved"))
		})
	})
	remove := view.button("remove")
	remove.ConnectClicked(func() {
		view.perform(func(ctx context.Context) error { return view.client.DeleteTag(ctx, tag.ID) }, func() {
			group.Remove(row)
			view.refreshTags()
		})
	})
	row.Append(name)
	row.Append(keywords)
	row.Append(save)
	row.Append(remove)
	group.Add(row)
}

func (view *Window) providerStatus(name string, providers []api.Provider) string {
	for _, provider := range providers {
		if provider.Name != name {
			continue
		}
		if provider.KeyPresent {
			return view.text("key_detected")
		}
		return fmt.Sprintf("%s %s", view.text("key_missing"), provider.APIKeyEnv)
	}
	return view.text("choose_provider")
}

func providerKeyEnvironment(provider, configured string) string {
	if configured != "" {
		return configured
	}
	environments := map[string]string{
		"openrouter":  "OPENROUTER_API_KEY",
		"huggingface": "HF_TOKEN",
		"openai":      "OPENAI_API_KEY",
		"anthropic":   "ANTHROPIC_API_KEY",
		"google":      "GEMINI_API_KEY",
	}
	return environments[strings.ToLower(provider)]
}

func preferenceEntry(title, text string) *adw.EntryRow {
	row := adw.NewEntryRow()
	row.SetTitle(title)
	row.SetText(text)
	return row
}

func value(row *adw.EntryRow) string {
	return strings.TrimSpace(row.Text())
}

func optional(text string) any {
	if text == "" {
		return nil
	}
	return text
}

func splitKeywords(text string) []string {
	parts := strings.Split(text, ",")
	keywords := make([]string, 0, len(parts))
	for _, part := range parts {
		if keyword := strings.TrimSpace(part); keyword != "" {
			keywords = append(keywords, keyword)
		}
	}
	return keywords
}

func nestedMap(values map[string]any, key string) map[string]any {
	result, _ := values[key].(map[string]any)
	if result == nil {
		return map[string]any{}
	}
	return result
}

func nestedString(values map[string]any, section, key string) string {
	return stringValue(nestedMap(values, section)[key])
}

func stringValue(item any) string {
	if item == nil {
		return ""
	}
	return fmt.Sprint(item)
}

func boolValue(item any) bool {
	result, _ := item.(bool)
	return result
}
