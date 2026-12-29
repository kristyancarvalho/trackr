package views

import (
	"context"
	"slices"

	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/diamondburned/gotk4/pkg/pango"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

const activeClass = "nav-active"

type filter struct {
	key   string
	name  string
	query api.ArticleQuery
}

func newFilter() filter {
	return filter{key: "new", query: api.ArticleQuery{Unread: true}}
}

type sidebar struct {
	sources   *gtk.Box
	tags      *gtk.Box
	languages *gtk.Box
	active    *gtk.Button
	entries   map[string]gtk.Widgetter
}

func (view *Window) buildSidebar() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 2)
	setMargins(box, 8, 8)
	box.Append(view.buildProfileSelector())
	entries := []struct {
		icon string
		item filter
	}{
		{"mail-unread-symbolic", newFilter()},
		{"user-bookmarks-symbolic", filter{key: "saved", query: api.ArticleQuery{Saved: true}}},
		{"document-edit-symbolic", filter{key: "annotated", query: api.ArticleQuery{Annotated: true}}},
		{"view-list-symbolic", filter{key: "all"}},
		{"document-open-recent-symbolic", filter{key: "history", query: api.ArticleQuery{History: true}}},
	}
	view.sidebar.entries = map[string]gtk.Widgetter{}
	for _, entry := range entries {
		button, caption := view.navButton(entry.icon, entry.item)
		view.localize(func() { caption.SetText(view.text(entry.item.key)) })
		box.Append(button)
		view.sidebar.entries[entry.item.key] = button
	}
	view.sidebar.tags = view.section(box, "bookmark-new-symbolic", "tags", true)
	view.sidebar.sources = view.section(box, "network-server-symbolic", "sources", true)
	view.sidebar.languages = view.section(box, "preferences-desktop-locale-symbolic", "languages", false)
	return scrolled(box)
}

func (view *Window) section(parent *gtk.Box, icon, key string, expanded bool) *gtk.Box {
	header := gtk.NewBox(gtk.OrientationHorizontal, 8)
	header.Append(gtk.NewImageFromIconName(icon))
	title := label("", "heading")
	view.localize(func() { title.SetText(view.text(key)) })
	title.SetHExpand(true)
	header.Append(title)
	content := gtk.NewBox(gtk.OrientationVertical, 2)
	expander := gtk.NewExpander("")
	expander.SetLabelWidget(header)
	expander.SetChild(content)
	expander.SetExpanded(expanded)
	expander.SetMarginTop(12)
	parent.Append(expander)
	view.sidebar.entries[key] = expander
	return content
}

func (view *Window) navButton(icon string, item filter) (*gtk.Button, *gtk.Label) {
	content := gtk.NewBox(gtk.OrientationHorizontal, 10)
	if icon != "" {
		content.Append(gtk.NewImageFromIconName(icon))
	}
	caption := label(item.name)
	caption.SetWrap(false)
	caption.SetEllipsize(pango.EllipsizeEnd)
	content.Append(caption)
	button := gtk.NewButton()
	button.SetChild(content)
	button.AddCSSClass("flat")
	button.AddCSSClass("nav-row")
	button.ConnectClicked(func() {
		view.markActive(button)
		view.selectFilter(item)
	})
	if view.articleList.filter == item {
		view.markActive(button)
	}
	return button, caption
}

func (view *Window) markActive(button *gtk.Button) {
	if view.sidebar.active != nil {
		view.sidebar.active.RemoveCSSClass(activeClass)
	}
	button.AddCSSClass(activeClass)
	view.sidebar.active = button
}

func (view *Window) refreshSidebar() {
	if !view.client.Configured() {
		return
	}
	view.refreshProfiles(nil)
}

func (view *Window) refreshSources() {
	request(view, view.client.Sources, func(sources []api.Source) {
		clearBox(view.sidebar.sources)
		var languages []string
		for _, source := range sources {
			if !source.Enabled || !slices.Contains(source.Profiles, view.profiles.active) {
				continue
			}
			languages = append(languages, source.Language)
			view.addSourceButton(source)
		}
		view.showLanguages(languages)
	})
}

func (view *Window) addSourceButton(source api.Source) {
	icon := ""
	if source.LastError != "" {
		icon = "dialog-warning-symbolic"
	}
	button, _ := view.navButton(icon, filter{name: source.Name, query: api.ArticleQuery{Source: source.ID}})
	button.SetTooltipText(source.LastError)
	view.sidebar.sources.Append(button)
}

func (view *Window) showLanguages(languages []string) {
	slices.Sort(languages)
	clearBox(view.sidebar.languages)
	for _, language := range slices.Compact(languages) {
		item := filter{name: languageName(language), query: api.ArticleQuery{Language: language}}
		button, _ := view.navButton("", item)
		view.sidebar.languages.Append(button)
	}
}

func (view *Window) refreshTags() {
	profile := view.profiles.active
	request(view, func(ctx context.Context) ([]api.Tag, error) {
		return view.client.Tags(ctx, profile)
	}, func(tags []api.Tag) {
		if profile != view.profiles.active {
			return
		}
		clearBox(view.sidebar.tags)
		if len(tags) == 0 {
			view.sidebar.tags.Append(label(view.text("no_tags"), dimClass, "caption"))
		}
		for _, tag := range tags {
			button, _ := view.navButton("bookmark-new-symbolic", filter{name: tag.Name, query: api.ArticleQuery{Tag: tag.Name}})
			view.sidebar.tags.Append(button)
		}
	})
}

func (view *Window) followTag(previous, current string) {
	if view.articleList.filter.query.Tag != previous {
		return
	}
	item := filter{key: "all"}
	if current != "" {
		item = filter{name: current, query: api.ArticleQuery{Tag: current}}
	}
	view.articleList.filter = item
	view.showListTitle()
	view.reload()
}

func (view *Window) selectFilter(item filter) {
	view.articleList.filter = item
	view.articleList.search.SetText("")
	view.listView.SetShowSidebar(true)
	view.showListTitle()
	view.reload()
}

var sidebarKeys = []string{"new", "saved", "annotated", "all", "history", "tags", "sources", "languages"}

func (view *Window) applyHiddenSidebar(value any) {
	view.hiddenSidebar = map[string]bool{}
	items, _ := value.([]any)
	for _, item := range items {
		view.hiddenSidebar[stringValue(item)] = true
	}
	view.showSidebarEntries()
}

func (view *Window) showSidebarEntries() {
	for key, widget := range view.sidebar.entries {
		gtk.BaseWidget(widget).SetVisible(!view.hiddenSidebar[key])
	}
}

func languageName(code string) string {
	names := map[string]string{
		"bn": "বাংলা", "cs": "Čeština", "de": "Deutsch", "en": "English", "es": "Español",
		"fr": "Français", "it": "Italiano", "ja": "日本語", "ko": "한국어", "pt": "Português",
		"pt-BR": "Português (Brasil)", "ru": "Русский", "vi": "Tiếng Việt", "zh": "中文", "zh-CN": "简体中文",
	}
	if name, known := names[code]; known {
		return name
	}
	return code
}
