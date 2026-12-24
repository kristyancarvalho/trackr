package views

import (
	"context"
	"fmt"

	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

type articleList struct {
	search   *gtk.SearchEntry
	rows     *gtk.ListBox
	more     *gtk.Button
	filter   filter
	items    []api.Article
	cursor   string
	revision int
	focused  bool
}

func (view *Window) buildArticleList() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 8)
	setMargins(box, 8, 12)
	view.articleList.search = gtk.NewSearchEntry()
	view.articleList.search.SetPlaceholderText(view.text("search"))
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
	view.articleList.rows = gtk.NewListBox()
	view.articleList.rows.SetSelectionMode(gtk.SelectionSingle)
	view.articleList.rows.ConnectRowActivated(func(row *gtk.ListBoxRow) {
		index := row.Index()
		if index >= 0 && index < len(view.articleList.items) {
			view.openArticle(view.articleList.items[index].ID)
		}
	})
	scroller := gtk.NewScrolledWindow()
	scroller.SetChild(view.articleList.rows)
	scroller.SetVExpand(true)
	box.Append(scroller)
	view.articleList.more = view.button("load_more")
	view.articleList.more.ConnectClicked(view.loadMore)
	view.articleList.more.SetVisible(false)
	box.Append(view.articleList.more)
	return box
}

func (view *Window) reload() {
	view.articleList.cursor = ""
	view.load(false)
}

func (view *Window) loadMore() {
	view.load(true)
}

func (view *Window) load(appendPage bool) {
	if view.client == nil {
		return
	}
	view.articleList.revision++
	revision := view.articleList.revision
	query := view.articleList.filter.query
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
		view.articleList.rows.RemoveAll()
	}
	for _, article := range page.Items {
		view.articleList.items = append(view.articleList.items, article)
		view.articleList.rows.Append(articleRow(article))
	}
	view.articleList.cursor = page.NextCursor
	if !view.articleList.focused {
		view.articleList.focused = view.focusList()
	}
	view.articleList.more.SetVisible(page.NextCursor != "")
	name := view.articleList.filter.name
	if key := view.articleList.filter.key; key != "" {
		name = view.text(key)
	}
	view.status.SetText(fmt.Sprintf("%d · %s", len(view.articleList.items), name))
}

func (view *Window) focusList() bool {
	row := view.articleList.rows.RowAtIndex(0)
	return row != nil && row.GrabFocus()
}

func articleRow(article api.Article) *gtk.ListBoxRow {
	content := gtk.NewBox(gtk.OrientationVertical, 4)
	setMargins(content, 8, 10)
	title := gtk.NewLabel(article.Title)
	title.SetXAlign(0)
	title.SetWrap(true)
	content.Append(title)
	details := gtk.NewLabel(fmt.Sprintf("%s · %d", article.Language, article.Score))
	details.SetXAlign(0)
	details.AddCSSClass("dim-label")
	content.Append(details)
	row := gtk.NewListBoxRow()
	row.SetChild(content)
	return row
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
	view.articleList.rows.SelectRow(view.articleList.rows.RowAtIndex(next))
	view.openArticle(items[next].ID)
}
