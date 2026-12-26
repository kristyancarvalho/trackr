package views

import (
	"context"
	"fmt"
	"strings"
	"time"

	"github.com/diamondburned/gotk4/pkg/gdk/v4"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/diamondburned/gotk4/pkg/pango"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

const thumbnailSize = 84

type articleList struct {
	search   *gtk.SearchEntry
	rows     *gtk.ListBox
	more     *gtk.Button
	empty    *gtk.Label
	addFeeds *gtk.Button
	filter   filter
	items    []api.Article
	titles   map[int]*gtk.Label
	pins     map[int]*gtk.Box
	heading  *gtk.Label
	count    *gtk.Label
	cursor   string
	revision int
	focused  bool
}

func (view *Window) buildArticleList() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 8)
	box.AddCSSClass("article-column")
	setMargins(box, 8, 8)
	box.Append(view.buildListHeader())
	view.articleList.search = gtk.NewSearchEntry()
	view.localize(func() { view.articleList.search.SetPlaceholderText(view.text("search")) })
	view.articleList.search.ConnectActivate(func() {
		view.focusList()
		view.reload()
	})
	view.articleList.search.ConnectStopSearch(func() {
		view.articleList.search.SetText("")
		view.focusList()
		view.reload()
	})
	box.Append(view.articleList.search)
	view.articleList.empty = label("", dimClass)
	view.articleList.empty.SetVisible(false)
	box.Append(view.articleList.empty)
	view.articleList.addFeeds = view.labelButton("list-add-symbolic", "add_feeds")
	view.articleList.addFeeds.SetHAlign(gtk.AlignStart)
	view.articleList.addFeeds.ConnectClicked(func() { view.openPreferences(sourcesPage) })
	view.articleList.addFeeds.SetVisible(false)
	box.Append(view.articleList.addFeeds)
	view.articleList.rows = gtk.NewListBox()
	view.articleList.rows.SetSelectionMode(gtk.SelectionSingle)
	view.articleList.rows.AddCSSClass("article-list")
	view.articleList.rows.ConnectRowActivated(func(row *gtk.ListBoxRow) {
		index := row.Index()
		if index >= 0 && index < len(view.articleList.items) {
			view.openArticle(view.articleList.items[index].ID)
		}
	})
	box.Append(scrolled(view.articleList.rows))
	view.articleList.more = view.labelButton("view-more-symbolic", "load_more")
	view.articleList.more.ConnectClicked(view.loadMore)
	view.articleList.more.SetVisible(false)
	box.Append(view.articleList.more)
	return box
}

func (view *Window) buildListHeader() gtk.Widgetter {
	header := gtk.NewBox(gtk.OrientationHorizontal, 8)
	view.articleList.heading = label("", "title-3")
	view.articleList.heading.SetHExpand(true)
	view.articleList.heading.SetWrap(false)
	view.articleList.heading.SetEllipsize(pango.EllipsizeEnd)
	header.Append(view.articleList.heading)
	view.articleList.count = label("", dimClass, "numeric")
	header.Append(view.articleList.count)
	collapse := view.iconButton("go-previous-symbolic", "collapse_list")
	collapse.ConnectClicked(func() { view.listView.SetShowSidebar(false) })
	header.Append(collapse)
	view.localize(view.showListTitle)
	return header
}

func (view *Window) showListTitle() {
	name := view.articleList.filter.name
	if key := view.articleList.filter.key; key != "" {
		name = view.text(key)
	}
	view.articleList.heading.SetText(name)
}

func (view *Window) reload() {
	view.articleList.cursor = ""
	view.load(false)
}

func (view *Window) loadMore() {
	view.load(true)
}

func (view *Window) load(appendPage bool) {
	if !view.client.Configured() {
		return
	}
	view.articleList.revision++
	revision := view.articleList.revision
	query := view.articleList.filter.query
	query.Profile = view.profiles.active
	query.Search = view.articleList.search.Text()
	query.Cursor = view.articleList.cursor
	view.status.SetText(view.text("loading"))
	request(view, func(ctx context.Context) (api.ArticlePage, error) {
		return view.client.Articles(ctx, query)
	}, func(page api.ArticlePage) {
		if revision == view.articleList.revision {
			view.showPage(page, appendPage)
		}
	})
}

func (view *Window) showPage(page api.ArticlePage, appendPage bool) {
	if !appendPage {
		view.articleList.items = nil
		view.articleList.titles = map[int]*gtk.Label{}
		view.articleList.pins = map[int]*gtk.Box{}
		view.articleList.rows.RemoveAll()
	}
	for _, article := range page.Items {
		view.articleList.items = append(view.articleList.items, article)
		view.articleList.rows.Append(view.articleRow(article))
	}
	view.articleList.cursor = page.NextCursor
	view.articleList.more.SetVisible(page.NextCursor != "")
	view.showEmptyState()
	if !view.articleList.focused {
		view.articleList.focused = view.focusList()
	}
	view.showListTitle()
	view.articleList.count.SetText(itoa(len(view.articleList.items)) + pick(page.NextCursor != "", "+", ""))
	view.status.SetText("")
}

func (view *Window) showEmptyState() {
	profile, known := view.activeProfile()
	withoutFeeds := known && profile.SourceCount == 0
	empty := len(view.articleList.items) == 0
	view.articleList.empty.SetText(view.text(pick(withoutFeeds, "empty_profile", "no_articles")))
	view.articleList.empty.SetVisible(empty)
	view.articleList.addFeeds.SetVisible(empty && withoutFeeds)
}

func (view *Window) focusList() bool {
	row := view.articleList.rows.RowAtIndex(0)
	return row != nil && row.GrabFocus()
}

func (view *Window) articleRow(article api.Article) *gtk.ListBoxRow {
	content := gtk.NewBox(gtk.OrientationHorizontal, 10)
	setMargins(content, 12, 8)
	content.Append(view.unreadPin(article))
	texts := gtk.NewBox(gtk.OrientationVertical, 4)
	texts.SetHExpand(true)
	texts.Append(view.articleDetails(article))
	title := clamped(article.Title, 3, "article-title")
	if !article.Read {
		title.AddCSSClass("unread")
	}
	view.articleList.titles[article.ID] = title
	texts.Append(title)
	if article.Summary != "" {
		texts.Append(clamped(article.Summary, 2, dimClass, "caption"))
	}
	content.Append(texts)
	if article.Cover != "" {
		content.Append(view.thumbnail(article.Cover))
	}
	row := gtk.NewListBoxRow()
	row.SetChild(content)
	return row
}

func clamped(text string, lines int, classes ...string) *gtk.Label {
	result := label(strings.Join(strings.Fields(text), " "), classes...)
	result.SetLines(lines)
	result.SetEllipsize(pango.EllipsizeEnd)
	result.SetWrapMode(pango.WrapWordChar)
	return result
}

func (view *Window) unreadPin(article api.Article) *gtk.Box {
	pin := gtk.NewBox(gtk.OrientationHorizontal, 0)
	pin.AddCSSClass("unread-pin")
	pin.SetVAlign(gtk.AlignStart)
	pin.SetHAlign(gtk.AlignCenter)
	pin.SetMarginTop(4)
	if !article.Read {
		pin.AddCSSClass("unread")
		pin.SetTooltipText(view.text("unread"))
	}
	view.articleList.pins[article.ID] = pin
	return pin
}

func (view *Window) thumbnail(cover string) *gtk.Image {
	image := gtk.NewImageFromIconName("image-x-generic-symbolic")
	image.SetPixelSize(thumbnailSize)
	image.AddCSSClass("thumbnail")
	image.SetVAlign(gtk.AlignCenter)
	view.loadImage(cover+"?thumbnail=true", func(texture *gdk.Texture) { image.SetFromPaintable(texture) })
	return image
}

func (view *Window) articleDetails(article api.Article) gtk.Widgetter {
	line := gtk.NewBox(gtk.OrientationHorizontal, 6)
	details := label(view.byline(article), dimClass, "caption")
	details.SetWrap(false)
	details.SetEllipsize(pango.EllipsizeEnd)
	details.SetHExpand(true)
	line.Append(details)
	if article.Saved {
		line.Append(gtk.NewImageFromIconName("user-bookmarks-symbolic"))
	}
	return line
}

func (view *Window) byline(article api.Article) string {
	parts := []string{}
	if article.Source != nil {
		parts = append(parts, article.Source.Name)
	}
	date := article.PublishedAt
	if date == "" {
		date = article.CollectedAt
	}
	if age := view.age(date); age != "" {
		parts = append(parts, age)
	}
	return strings.Join(parts, " · ")
}

func (view *Window) age(value string) string {
	moment, err := parseTime(value)
	if err != nil {
		return ""
	}
	elapsed := time.Since(moment)
	switch {
	case elapsed < time.Hour:
		return fmt.Sprintf(view.text("minutes_ago"), max(int(elapsed.Minutes()), 1))
	case elapsed < 24*time.Hour:
		return fmt.Sprintf(view.text("hours_ago"), int(elapsed.Hours()))
	default:
		return moment.Local().Format(view.text("date_format"))
	}
}

func parseTime(value string) (time.Time, error) {
	if moment, err := time.Parse(time.RFC3339Nano, value); err == nil {
		return moment, nil
	}
	return time.Parse("2006-01-02T15:04:05.999999", value)
}

func (view *Window) markRead(id int) {
	if title, listed := view.articleList.titles[id]; listed {
		title.RemoveCSSClass("unread")
		view.articleList.pins[id].RemoveCSSClass("unread")
	}
}

func (view *Window) moveSelection(delta int) {
	items := view.articleList.items
	if len(items) == 0 {
		return
	}
	current := -1
	for index, article := range items {
		if view.reader.article != nil && article.ID == view.reader.article.ID {
			current = index
			break
		}
	}
	next := min(max(current+delta, 0), len(items)-1)
	row := view.articleList.rows.RowAtIndex(next)
	view.articleList.rows.SelectRow(row)
	row.GrabFocus()
	view.openArticle(items[next].ID)
}
