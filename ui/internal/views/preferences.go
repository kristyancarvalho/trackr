package views

import (
	"context"
	"errors"
	"fmt"
	"html"
	"slices"
	"strings"

	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

const (
	aiPage      = "ai"
	sourcesPage = "sources"
)

var interfaceLanguages = []string{"system", "en", "pt-BR"}

type preferences struct {
	settings  map[string]any
	sources   []api.Source
	providers []api.Provider
	tags      []api.Tag
	profiles  []api.Profile
}

func (view *Window) openPreferences(page string) {
	if !view.client.Configured() {
		view.showServerDialog()
		return
	}
	profile := view.profiles.active
	go func() {
		data, err := view.fetchPreferences(context.Background(), profile)
		onMain(func() {
			if err != nil {
				view.showError(err)
				view.showServerDialog()
				return
			}
			view.showPreferences(data, page)
		})
	}()
}

func (view *Window) fetchPreferences(ctx context.Context, profile string) (preferences, error) {
	var result preferences
	var failures [5]error
	result.settings, failures[0] = view.client.Config(ctx)
	result.sources, failures[1] = view.client.Sources(ctx)
	result.providers, failures[2] = view.client.Providers(ctx)
	result.tags, failures[3] = view.client.Tags(ctx, profile)
	result.profiles, failures[4] = view.client.Profiles(ctx)
	return result, errors.Join(failures[:]...)
}

func (view *Window) showPreferences(data preferences, initial string) {
	view.showProfiles(data.profiles)
	dialog := adw.NewPreferencesDialog()
	dialog.SetTitle(view.text("preferences"))
	dialog.SetContentWidth(640)
	dialog.SetContentHeight(720)
	general := view.preferencesPage("general", "preferences-system-symbolic")
	general.Add(view.generalGroup(data.settings))
	general.Add(view.notificationGroup(data.settings))
	general.Add(view.sidebarGroup())
	general.Add(view.collectionGroup(data.settings))
	ai := view.preferencesPage("ai", "applications-science-symbolic")
	view.fillAIPage(dialog, ai, data)
	profiles := view.preferencesPage(profilesPage, "system-users-symbolic")
	for _, group := range view.profilesGroups(dialog) {
		profiles.Add(group)
	}
	sources := view.preferencesPage(sourcesPage, "network-server-symbolic")
	sources.Add(view.addSourceGroup(dialog))
	sources.Add(view.importGroup(dialog))
	sources.Add(view.sourceGroup(data.sources))
	tags := view.preferencesPage("tags", "bookmark-new-symbolic")
	tags.Add(view.tagGroup(dialog, data.tags))
	for _, page := range []*adw.PreferencesPage{general, profiles, sources, tags, ai, view.serverPage(dialog)} {
		dialog.Add(page)
	}
	named := map[string]*adw.PreferencesPage{aiPage: ai, profilesPage: profiles, sourcesPage: sources}
	if page, found := named[initial]; found {
		dialog.SetVisiblePage(page)
	}
	dialog.Present(&view.window.Window)
}

func (view *Window) preferencesPage(key, icon string) *adw.PreferencesPage {
	page := adw.NewPreferencesPage()
	page.SetTitle(view.text(key))
	page.SetIconName(icon)
	return page
}

func (view *Window) preferencesGroup(key string) *adw.PreferencesGroup {
	group := adw.NewPreferencesGroup()
	group.SetTitle(view.text(key))
	return group
}

func (view *Window) save(changes map[string]any) {
	view.perform(func(ctx context.Context) error { return view.client.PatchConfig(ctx, changes) }, func() {
		view.refreshSettings()
		view.reload()
	})
}

func (view *Window) comboRow(key, help string, names []string, selected int, change func(int)) *adw.ComboRow {
	row := adw.NewComboRow()
	row.SetTitle(view.text(key))
	row.SetModel(gtk.NewStringList(names))
	if selected >= 0 {
		row.SetSelected(uint(selected))
	}
	if help != "" {
		row.AddSuffix(view.dialogHelp(help))
	}
	row.Object.NotifyProperty("selected", func() {
		if index := int(row.Selected()); index < len(names) {
			change(index)
		}
	})
	return row
}

func (view *Window) switchRow(key, help string, active bool, change func(bool)) *adw.SwitchRow {
	row := adw.NewSwitchRow()
	row.SetTitle(view.text(key))
	row.SetActive(active)
	if help != "" {
		row.AddSuffix(view.dialogHelp(help))
	}
	row.Object.NotifyProperty("active", func() { change(row.Active()) })
	return row
}

func (view *Window) spinRow(key, help string, minimum, maximum, current float64, change func(int)) *adw.SpinRow {
	row := adw.NewSpinRowWithRange(minimum, maximum, 1)
	row.SetTitle(view.text(key))
	row.SetValue(current)
	if help != "" {
		row.AddSuffix(view.dialogHelp(help))
	}
	row.Object.NotifyProperty("value", func() { change(int(row.Value())) })
	return row
}

func (view *Window) generalGroup(settings map[string]any) *adw.PreferencesGroup {
	ui := nestedMap(settings, "ui")
	group := view.preferencesGroup("interface")
	names := []string{view.text("language_system"), "English", "Português (Brasil)"}
	current := slices.Index(interfaceLanguages, stringValue(ui["language"]))
	group.Add(view.comboRow("interface_language", "", names, current, func(index int) {
		view.save(map[string]any{"ui": map[string]any{"language": interfaceLanguages[index]}})
	}))
	return group
}

func (view *Window) notificationGroup(settings map[string]any) *adw.PreferencesGroup {
	ui := nestedMap(settings, "ui")
	group := view.preferencesGroup("notification_settings")
	group.Add(view.switchRow("notifications", "", boolValue(ui["notifications"]), func(active bool) {
		view.notify = active
		view.save(map[string]any{"ui": map[string]any{"notifications": active}})
	}))
	group.Add(view.switchRow("background", "help_background", boolValue(ui["background"]), func(active bool) {
		view.save(map[string]any{"ui": map[string]any{"background": active}})
	}))
	return group
}

func (view *Window) sidebarGroup() *adw.PreferencesGroup {
	group := view.preferencesGroup("sidebar_items")
	for _, key := range sidebarKeys {
		group.Add(view.switchRow(key, "", !view.hiddenSidebar[key], func(active bool) {
			view.hiddenSidebar[key] = !active
			view.showSidebarEntries()
			view.save(map[string]any{"ui": map[string]any{"hidden_sidebar": view.hiddenKeys()}})
		}))
	}
	return group
}

func (view *Window) hiddenKeys() []string {
	hidden := []string{}
	for _, key := range sidebarKeys {
		if view.hiddenSidebar[key] {
			hidden = append(hidden, key)
		}
	}
	return hidden
}

func (view *Window) collectionGroup(settings map[string]any) *adw.PreferencesGroup {
	group := view.preferencesGroup("reading")
	days := numberValue(nestedMap(settings, "retention")["days"])
	group.Add(view.spinRow("retention_days", "", 1, 365, days, func(value int) {
		view.save(map[string]any{"retention": map[string]any{"days": value}})
	}))
	score := numberValue(nestedMap(settings, "ranking")["min_score"])
	group.Add(view.spinRow("minimum_score", "help_score", 0, 100, score, func(value int) {
		view.save(map[string]any{"ranking": map[string]any{"min_score": value}})
	}))
	return group
}

func (view *Window) sourceGroup(sources []api.Source) *adw.PreferencesGroup {
	group := view.preferencesGroup("filter_sources")
	view.describeProfile(group, "sources_of")
	for _, source := range sources {
		group.Add(view.sourceRow(source))
	}
	return group
}

func (view *Window) describeProfile(group *adw.PreferencesGroup, key string) {
	if profile, known := view.activeProfile(); known {
		group.SetDescription(html.EscapeString(fmt.Sprintf(view.text(key), view.profileName(profile))))
	}
}

func (view *Window) addSourceGroup(dialog *adw.PreferencesDialog) *adw.PreferencesGroup {
	group := view.preferencesGroup("add_source")
	name := preferenceEntry(view.text("source_name"), "")
	address := preferenceEntry(view.text("source_url"), "")
	language := preferenceEntry(view.text("source_language"), "en")
	category := preferenceEntry(view.text("source_category"), "news")
	add := view.dialogButton("list-add-symbolic", "add_source")
	add.ConnectClicked(func() {
		fields := [4]string{value(name), value(address), value(language), value(category)}
		profile := view.profiles.active
		view.perform(func(ctx context.Context) error {
			_, err := view.client.CreateSource(ctx, profile, fields[0], fields[1], fields[2], fields[3])
			return err
		}, func() {
			dialog.Close()
			view.refreshProfiles(nil)
			view.toast(view.text("source_saved"))
			view.collect()
		})
	})
	for _, row := range []*adw.EntryRow{name, address, language, category} {
		group.Add(row)
	}
	group.Add(add)
	return group
}

func (view *Window) dialogButton(icon, key string) *gtk.Button {
	button := gtk.NewButton()
	content := adw.NewButtonContent()
	content.SetIconName(icon)
	content.SetLabel(view.text(key))
	button.SetChild(content)
	button.SetHAlign(gtk.AlignEnd)
	button.SetMarginTop(8)
	return button
}

func (view *Window) sourceRow(source api.Source) *adw.SwitchRow {
	row := adw.NewSwitchRow()
	row.SetUseMarkup(false)
	row.SetTitle(source.Name)
	row.SetSubtitle(languageName(source.Language))
	profile := view.profiles.active
	row.SetActive(source.Enabled && slices.Contains(source.Profiles, profile))
	row.Object.NotifyProperty("active", func() {
		member := row.Active()
		view.perform(func(ctx context.Context) error {
			if member && !source.Enabled {
				if _, err := view.client.PatchSource(ctx, source.ID, true); err != nil {
					return err
				}
			}
			return view.client.SetProfileSource(ctx, profile, source.ID, member)
		}, func() {
			view.refreshProfiles(nil)
			view.reload()
		})
	})
	return row
}

func (view *Window) tagGroup(dialog *adw.PreferencesDialog, tags []api.Tag) *adw.PreferencesGroup {
	group := view.preferencesGroup("tags")
	group.SetHeaderSuffix(view.dialogHelp("help_tags"))
	view.describeProfile(group, "tags_of")
	for _, tag := range tags {
		view.addTagEditor(group, tag)
	}
	name := preferenceEntry(view.text("tag_name"), "")
	keywords := preferenceEntry(view.text("tag_keywords"), "")
	add := view.dialogButton("list-add-symbolic", "add_tag")
	add.ConnectClicked(func() {
		title, words := value(name), splitKeywords(keywords.Text())
		profile := view.profiles.active
		view.perform(func(ctx context.Context) error {
			_, err := view.client.CreateTag(ctx, profile, title, words)
			return err
		}, func() {
			dialog.Close()
			view.refreshTags()
			view.toast(view.text("tag_saved"))
		})
	})
	group.Add(name)
	group.Add(keywords)
	group.Add(add)
	return group
}

func (view *Window) addTagEditor(group *adw.PreferencesGroup, tag api.Tag) {
	row := adw.NewExpanderRow()
	row.SetUseMarkup(false)
	row.SetTitle(tag.Name)
	row.SetSubtitle(strings.Join(tag.Keywords, ", "))
	name := preferenceEntry(view.text("tag_name"), tag.Name)
	keywords := preferenceEntry(view.text("tag_keywords"), strings.Join(tag.Keywords, ", "))
	save := gtk.NewButtonFromIconName("object-select-symbolic")
	save.AddCSSClass("flat")
	save.SetTooltipText(view.text("save"))
	save.ConnectClicked(func() {
		title, words := value(name), splitKeywords(keywords.Text())
		view.perform(func(ctx context.Context) error {
			_, err := view.client.PatchTag(ctx, tag.ID, title, words)
			return err
		}, func() {
			row.SetTitle(title)
			row.SetSubtitle(strings.Join(words, ", "))
			view.followTag(tag.Name, title)
			tag.Name = title
			view.refreshTags()
			view.toast(view.text("tag_saved"))
		})
	})
	remove := gtk.NewButtonFromIconName("edit-delete-symbolic")
	remove.AddCSSClass("flat")
	remove.SetTooltipText(view.text("remove"))
	remove.ConnectClicked(func() {
		view.perform(func(ctx context.Context) error { return view.client.DeleteTag(ctx, tag.ID) }, func() {
			group.Remove(row)
			view.followTag(tag.Name, "")
			view.refreshTags()
		})
	})
	row.AddSuffix(save)
	row.AddSuffix(remove)
	row.AddRow(name)
	row.AddRow(keywords)
	group.Add(row)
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
