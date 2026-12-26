package views

import (
	"context"
	"errors"
	"fmt"
	"os"
	"slices"

	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
	"github.com/diamondburned/gotk4/pkg/gio/v2"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
	"github.com/kristyancarvalho/trackr/ui/internal/config"
)

const (
	profilesPage       = "profiles"
	maximumOPML        = 1_000_000
	defaultProfileID   = "technology"
	defaultProfileName = "Technology"
)

type profileState struct {
	items     []api.Profile
	names     []string
	active    string
	selector  *gtk.DropDown
	switching bool
}

func (view *Window) buildProfileSelector() gtk.Widgetter {
	row := gtk.NewBox(gtk.OrientationHorizontal, 4)
	row.SetMarginBottom(8)
	selector := gtk.NewDropDownFromStrings(nil)
	selector.SetHExpand(true)
	view.localize(func() { selector.SetTooltipText(view.text("profile")) })
	selector.Object.NotifyProperty("selected", func() {
		index := int(selector.Selected())
		if !view.profiles.switching && index < len(view.profiles.items) {
			view.selectProfile(view.profiles.items[index].ID)
		}
	})
	view.profiles.selector = selector
	view.localize(func() { view.showProfiles(view.profiles.items) })
	manage := view.iconButton("list-add-symbolic", "manage_profiles")
	manage.ConnectClicked(func() { view.openPreferences(profilesPage) })
	row.Append(selector)
	row.Append(manage)
	return row
}

func (view *Window) profileName(profile api.Profile) string {
	if profile.ID == defaultProfileID && profile.Name == defaultProfileName {
		return view.text("default_profile")
	}
	return profile.Name
}

func (view *Window) activeProfile() (api.Profile, bool) {
	index := view.profileIndex(view.profiles.active)
	if index < 0 {
		return api.Profile{}, false
	}
	return view.profiles.items[index], true
}

func (view *Window) profileIndex(id string) int {
	return slices.IndexFunc(view.profiles.items, func(profile api.Profile) bool { return profile.ID == id })
}

func (view *Window) showProfiles(profiles []api.Profile) {
	view.profiles.items = profiles
	names := make([]string, len(profiles))
	for index, profile := range profiles {
		names[index] = view.profileName(profile)
	}
	view.profiles.switching = true
	if !slices.Equal(view.profiles.names, names) {
		view.profiles.names = names
		view.profiles.selector.SetModel(gtk.NewStringList(names))
	}
	index := view.profileIndex(view.profiles.active)
	if index >= 0 && uint(index) != view.profiles.selector.Selected() {
		view.profiles.selector.SetSelected(uint(index))
	}
	view.profiles.switching = false
}

func (view *Window) refreshProfiles(done func()) {
	request(view, view.client.Profiles, func(profiles []api.Profile) {
		if len(profiles) == 0 {
			return
		}
		previous := view.profiles.active
		view.profiles.items = profiles
		if view.profileIndex(previous) < 0 {
			view.useProfile(profiles[0].ID)
		}
		view.showProfiles(profiles)
		view.showEmptyState()
		changed := previous != view.profiles.active
		if done != nil {
			done()
		}
		view.refreshSources()
		view.refreshTags()
		if changed && done == nil {
			view.reload()
		}
	})
}

func (view *Window) useProfile(id string) {
	view.profiles.active = id
	if err := config.SaveProfile(id); err != nil {
		view.showError(err)
	}
}

func (view *Window) selectProfile(id string) {
	if id == view.profiles.active {
		return
	}
	view.useProfile(id)
	view.showProfiles(view.profiles.items)
	if view.articleList.filter.key == "" {
		view.articleList.filter = newFilter()
		if button, found := view.sidebar.entries[view.articleList.filter.key].(*gtk.Button); found {
			view.markActive(button)
		}
		view.showListTitle()
	}
	view.closeReader()
	view.refreshSources()
	view.refreshTags()
	view.reload()
}

func (view *Window) closeReader() {
	view.reader.requested = 0
	view.reader.article = nil
	view.reader.translation = nil
	view.closeComposer()
	view.renderSelected()
	view.renderMarks(api.Article{})
	setActive(view.reader.translate, false)
	clearBox(view.panel.cards)
}

func (view *Window) profilesGroups(dialog *adw.PreferencesDialog) []*adw.PreferencesGroup {
	group := view.preferencesGroup("profiles")
	group.SetHeaderSuffix(view.dialogHelp("help_profiles"))
	for _, profile := range view.profiles.items {
		group.Add(view.profileRow(dialog, profile))
	}
	creation := view.preferencesGroup("new_profile")
	name := preferenceEntry(view.text("profile_name"), "")
	add := view.dialogButton("list-add-symbolic", "create_profile")
	add.ConnectClicked(func() { view.createProfile(dialog, value(name)) })
	creation.Add(name)
	creation.Add(add)
	return []*adw.PreferencesGroup{group, creation}
}

func (view *Window) createProfile(dialog *adw.PreferencesDialog, name string) {
	if name == "" {
		return
	}
	request(view, func(ctx context.Context) (api.Profile, error) {
		return view.client.CreateProfile(ctx, name)
	}, func(profile api.Profile) {
		dialog.Close()
		view.profiles.items = append(view.profiles.items, profile)
		view.selectProfile(profile.ID)
		view.refreshProfiles(nil)
		view.openPreferences(sourcesPage)
	})
}

func (view *Window) profileRow(dialog *adw.PreferencesDialog, profile api.Profile) *adw.ExpanderRow {
	row := adw.NewExpanderRow()
	row.SetUseMarkup(false)
	shown := view.profileName(profile)
	row.SetTitle(shown)
	row.SetSubtitle(fmt.Sprintf(view.text("profile_summary"), profile.SourceCount, profile.TagCount))
	name := preferenceEntry(view.text("profile_name"), shown)
	row.AddRow(name)

	save := gtk.NewButtonFromIconName("object-select-symbolic")
	save.AddCSSClass("flat")
	save.SetVAlign(gtk.AlignCenter)
	save.SetTooltipText(view.text("save"))
	save.ConnectClicked(func() {
		title := value(name)
		if title == shown {
			return
		}
		view.perform(func(ctx context.Context) error {
			_, err := view.client.RenameProfile(ctx, profile.ID, title)
			return err
		}, func() {
			shown = title
			row.SetTitle(title)
			view.refreshProfiles(nil)
		})
	})
	row.AddSuffix(save)

	remove := gtk.NewButtonFromIconName("edit-delete-symbolic")
	remove.AddCSSClass("flat")
	remove.SetVAlign(gtk.AlignCenter)
	remove.SetTooltipText(view.text("delete_profile"))
	remove.SetSensitive(len(view.profiles.items) > 1)
	remove.ConnectClicked(func() { view.confirmDeletion(dialog, profile) })
	row.AddSuffix(remove)
	return row
}

func (view *Window) confirmDeletion(dialog *adw.PreferencesDialog, profile api.Profile) {
	alert := adw.NewAlertDialog(view.text("delete_profile"), fmt.Sprintf(view.text("delete_profile_body"), view.profileName(profile)))
	alert.AddResponse("cancel", view.text("cancel"))
	alert.AddResponse("delete", view.text("delete_profile"))
	alert.SetResponseAppearance("delete", adw.ResponseDestructive)
	alert.ConnectResponse(func(response string) {
		if response != "delete" {
			return
		}
		view.perform(func(ctx context.Context) error { return view.client.DeleteProfile(ctx, profile.ID) }, func() {
			dialog.Close()
			view.closeReader()
			view.refreshProfiles(nil)
		})
	})
	alert.Present(&view.window.Window)
}

func (view *Window) importGroup(dialog *adw.PreferencesDialog) *adw.PreferencesGroup {
	group := view.preferencesGroup("import_feeds")
	group.SetDescription(view.text("help_opml"))
	button := view.dialogButton("document-open-symbolic", "import_opml")
	button.ConnectClicked(func() { view.chooseOPML(dialog) })
	group.Add(button)
	return group
}

func (view *Window) chooseOPML(dialog *adw.PreferencesDialog) {
	profile := view.profiles.active
	chooser := gtk.NewFileDialog()
	chooser.SetTitle(view.text("import_opml"))
	chooser.Open(context.Background(), &view.window.Window, func(result gio.AsyncResulter) {
		file, err := chooser.OpenFinish(result)
		if err != nil {
			return
		}
		view.importOPML(dialog, profile, file.Path())
	})
}

func readOPML(path string) (string, error) {
	details, err := os.Stat(path)
	if err != nil {
		return "", err
	}
	if !details.Mode().IsRegular() || details.Size() > maximumOPML {
		return "", errors.New("the OPML file must be smaller than 1 MB")
	}
	content, err := os.ReadFile(path)
	return string(content), err
}

func (view *Window) importOPML(dialog *adw.PreferencesDialog, profile, path string) {
	request(view, func(ctx context.Context) (api.ImportResult, error) {
		content, err := readOPML(path)
		if err != nil {
			return api.ImportResult{}, err
		}
		return view.client.ImportOPML(ctx, profile, content)
	}, func(result api.ImportResult) {
		dialog.Close()
		view.toast(fmt.Sprintf(view.text("opml_done"), result.Added, result.Reused, result.Skipped))
		view.refreshProfiles(nil)
		view.collect()
	})
}
