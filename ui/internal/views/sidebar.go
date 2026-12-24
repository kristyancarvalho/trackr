package views

import (
	"slices"

	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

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
}

func (view *Window) buildSidebar() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 8)
	setMargins(box, 12, 12)
	filters := []filter{
		newFilter(),
		{key: "saved", query: api.ArticleQuery{Saved: true}},
		{key: "favorites", query: api.ArticleQuery{Favorite: true}},
		{key: "annotated", query: api.ArticleQuery{Annotated: true}},
	}
	for _, item := range filters {
		button := view.button(item.key)
		button.ConnectClicked(func() { view.selectFilter(item) })
		box.Append(button)
	}
	view.sidebar = sidebar{
		sources:   gtk.NewBox(gtk.OrientationVertical, 2),
		tags:      gtk.NewBox(gtk.OrientationVertical, 2),
		languages: gtk.NewBox(gtk.OrientationVertical, 2),
	}
	box.Append(view.heading("sources"))
	box.Append(view.sidebar.sources)
	box.Append(view.heading("tags"))
	box.Append(view.sidebar.tags)
	box.Append(view.heading("languages"))
	box.Append(view.sidebar.languages)
	scroller := gtk.NewScrolledWindow()
	scroller.SetChild(box)
	scroller.SetMinContentWidth(195)
	return scroller
}

func (view *Window) refreshSidebar() {
	view.refreshSources()
	view.refreshTags()
}

func (view *Window) refreshSources() {
	request(view, view.client.Sources, func(sources []api.Source) {
		clearBox(view.sidebar.sources)
		var languages []string
		for _, source := range sources {
			if !source.Enabled {
				continue
			}
			languages = append(languages, source.Language)
			view.addSourceButton(source)
		}
		view.showLanguages(languages)
	})
}

func (view *Window) addSourceButton(source api.Source) {
	item := filter{name: source.Name, query: api.ArticleQuery{Source: source.ID}}
	button := view.filterButton(source.Name, item)
	if source.LastError != "" {
		button.SetLabel("! " + source.Name)
		button.SetTooltipText(source.LastError)
	}
	view.sidebar.sources.Append(button)
}

func (view *Window) showLanguages(languages []string) {
	slices.Sort(languages)
	clearBox(view.sidebar.languages)
	for _, language := range slices.Compact(languages) {
		item := filter{name: language, query: api.ArticleQuery{Language: language}}
		view.sidebar.languages.Append(view.filterButton(language, item))
	}
}

func (view *Window) refreshTags() {
	request(view, view.client.Tags, func(tags []api.Tag) {
		clearBox(view.sidebar.tags)
		for _, tag := range tags {
			item := filter{name: tag.Name, query: api.ArticleQuery{Tag: tag.Name}}
			view.sidebar.tags.Append(view.filterButton(tag.Name, item))
		}
	})
}

func (view *Window) filterButton(label string, item filter) *gtk.Button {
	button := gtk.NewButtonWithLabel(label)
	button.ConnectClicked(func() { view.selectFilter(item) })
	return button
}

func (view *Window) selectFilter(item filter) {
	view.articleList.filter = item
	view.articleList.search.SetText("")
	view.contentView.SetShowContent(false)
	view.reload()
}
