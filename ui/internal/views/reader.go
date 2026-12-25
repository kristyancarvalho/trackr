package views

import (
	"context"
	"strings"
	"unicode/utf8"

	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
	"github.com/diamondburned/gotk4/pkg/gdk/v4"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

const (
	wordsPerMinute = 220
	emptyPage      = "empty"
	articlePage    = "article"
)

type reader struct {
	pages    *gtk.Stack
	progress *gtk.ProgressBar

	translationBar translationBar
	summaryCard    summaryCard

	clamp       *adw.Clamp
	cover       *gtk.Box
	title       *gtk.Label
	metadata    *gtk.Label
	body        *gtk.TextView
	images      *gtk.Box
	scroller    *gtk.ScrolledWindow
	save        *gtk.Button
	favorite    *gtk.Button
	translate   *gtk.Button
	article     *api.Article
	translation *api.Translation
	requested   int
	links       []api.Span
	fitted      []fittedImage
	pointer     selectionPointer
}

func (view *Window) buildReader() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 0)
	box.AddCSSClass("reader-surface")
	box.Append(view.buildActions())
	view.reader.progress = gtk.NewProgressBar()
	view.reader.progress.AddCSSClass("reading-progress")
	view.reader.progress.SetVisible(false)
	view.localize(func() { view.reader.progress.SetTooltipText(view.text("reading_progress")) })
	box.Append(view.reader.progress)
	box.Append(view.buildTranslationBar())
	view.reader.pages = gtk.NewStack()
	view.reader.pages.SetVExpand(true)
	view.reader.pages.AddNamed(view.buildEmptyPage(), emptyPage)
	view.reader.pages.AddNamed(view.buildArticlePage(), articlePage)
	box.Append(view.reader.pages)
	return box
}

func (view *Window) buildEmptyPage() gtk.Widgetter {
	page := adw.NewStatusPage()
	page.SetIconName("x-office-document-symbolic")
	view.localize(func() {
		page.SetTitle(view.text("empty"))
		page.SetDescription(view.text("empty_help"))
	})
	return page
}

func (view *Window) buildArticlePage() gtk.Widgetter {
	content := gtk.NewBox(gtk.OrientationVertical, 14)
	setMargins(content, 24, 24)
	view.reader.cover = gtk.NewBox(gtk.OrientationVertical, 0)
	content.Append(view.reader.cover)
	view.reader.title = label("", "reader-title")
	view.reader.title.SetSelectable(true)
	content.Append(view.reader.title)
	view.reader.metadata = label("", dimClass)
	content.Append(view.reader.metadata)
	content.Append(gtk.NewSeparator(gtk.OrientationHorizontal))
	view.reader.body = gtk.NewTextView()
	view.reader.body.SetEditable(false)
	view.reader.body.SetWrapMode(gtk.WrapWordChar)
	view.reader.body.AddCSSClass("reader-text")
	view.attachSelection()
	content.Append(view.buildSummaryCard())
	content.Append(view.reader.body)
	view.reader.images = gtk.NewBox(gtk.OrientationVertical, 12)
	content.Append(view.reader.images)
	view.reader.clamp = adw.NewClamp()
	view.reader.clamp.SetChild(content)
	viewport := gtk.NewViewport(nil, nil)
	viewport.SetScrollToFocus(false)
	viewport.SetChild(view.reader.clamp)
	view.reader.scroller = scrolled(viewport)
	position := view.reader.scroller.VAdjustment()
	position.ConnectValueChanged(view.showProgress)
	position.ConnectChanged(view.showProgress)
	view.reader.scroller.HAdjustment().ConnectChanged(func() { onMain(view.fitImages) })
	return view.reader.scroller
}

func (view *Window) showProgress() {
	position := view.reader.scroller.VAdjustment()
	scrollable := position.Upper() - position.PageSize()
	fraction := 1.0
	if scrollable > 0 {
		fraction = min(max(position.Value()/scrollable, 0), 1)
	}
	view.reader.progress.SetFraction(fraction)
}

func (view *Window) buildActions() gtk.Widgetter {
	bar := gtk.NewBox(gtk.OrientationHorizontal, 4)
	bar.AddCSSClass("toolbar")
	view.reader.save = view.iconButton("bookmark-new-symbolic", "save")
	view.reader.favorite = view.iconButton("non-starred-symbolic", "favorite")
	view.reader.translate = view.iconButton("accessories-dictionary-symbolic", "translate")
	view.reader.summaryCard.button = view.iconButton("view-list-bullet-symbolic", "tldr")
	view.reader.summaryCard.button.ConnectClicked(view.toggleSummary)
	highlight := view.iconButton("format-text-underline-symbolic", "highlight")
	note := view.iconButton("document-edit-symbolic", "note")
	browser := view.iconButton("web-browser-symbolic", "open_browser")
	view.reader.save.ConnectClicked(view.toggleSaved)
	view.reader.favorite.ConnectClicked(view.toggleFavorite)
	view.reader.translate.ConnectClicked(view.translate)
	highlight.ConnectClicked(view.highlightSelection)
	note.ConnectClicked(view.addNote)
	browser.ConnectClicked(view.openInBrowser)
	for _, button := range []*gtk.Button{view.reader.save, view.reader.favorite, view.reader.translate, view.reader.summaryCard.button, highlight, note, browser} {
		bar.Append(button)
	}
	spacer := gtk.NewBox(gtk.OrientationHorizontal, 0)
	spacer.SetHExpand(true)
	bar.Append(spacer)
	bar.Append(view.appearanceButton())
	panel := view.iconButton("sidebar-show-right-symbolic", "annotations")
	panel.ConnectClicked(func() { view.panelView.SetShowSidebar(!view.panelView.ShowSidebar()) })
	bar.Append(panel)
	return bar
}

func (view *Window) openInBrowser() {
	if article := view.reader.article; article != nil {
		view.openLink(article.URL)
	}
}

func (view *Window) openArticle(id int) {
	if !view.client.Configured() {
		return
	}
	view.reader.requested = id
	request(view, func(ctx context.Context) (api.Article, error) {
		return view.client.Article(ctx, id)
	}, func(article api.Article) {
		view.recordOpening(id)
		if view.reader.requested == id {
			article.Read = true
			view.showArticle(article)
			view.markRead(id)
			if view.listView.Collapsed() {
				view.listView.SetShowSidebar(false)
			}
		}
	})
}

func (view *Window) recordOpening(id int) {
	view.perform(func(ctx context.Context) error {
		_, err := view.client.PatchArticle(ctx, id, map[string]bool{"read": true})
		return err
	}, func() {})
}

func (view *Window) showArticle(article api.Article) {
	changed := view.reader.article == nil || view.reader.article.ID != article.ID
	offset := view.reader.scroller.VAdjustment().Value()
	view.reader.article = &article
	if changed {
		view.reader.translation = view.preferredTranslation(article)
		view.closeComposer()
		offset = 0
	}
	view.renderSelected()
	glibRestore(view.reader.scroller, offset)
}

func glibRestore(scroller *gtk.ScrolledWindow, offset float64) {
	onMain(func() { scroller.VAdjustment().SetValue(offset) })
}

func (view *Window) renderSelected() {
	article := view.reader.article
	if article == nil {
		view.reader.pages.SetVisibleChildName(emptyPage)
		view.reader.progress.SetVisible(false)
		return
	}
	view.reader.pages.SetVisibleChildName(articlePage)
	view.reader.progress.SetVisible(true)
	view.showTranslationState()
	view.showSummaryState()
	view.renderMarks(*article)
	view.renderText(*article)
	view.showPartialText()
	view.renderImages(*article)
	view.renderPanel()
}

func (view *Window) renderMarks(article api.Article) {
	view.reader.save.SetIconName(pick(article.Saved, "user-bookmarks-symbolic", "bookmark-new-symbolic"))
	view.reader.favorite.SetIconName(pick(article.Favorite, "starred-symbolic", "non-starred-symbolic"))
	view.reader.save.SetTooltipText(view.text(pick(article.Saved, "saved_mark", "save")))
	setActive(view.reader.save, article.Saved)
	setActive(view.reader.favorite, article.Favorite)
}

func setActive(button *gtk.Button, active bool) {
	if active {
		button.AddCSSClass(activeClass)
		return
	}
	button.RemoveCSSClass(activeClass)
}

func pick(condition bool, yes, no string) string {
	if condition {
		return yes
	}
	return no
}

func (view *Window) shownText() (string, string, int) {
	if translation := view.reader.translation; translation != nil {
		return translation.Title, translation.Text, translation.ID
	}
	return view.reader.article.Title, view.reader.article.Text, 0
}

func (view *Window) shownSpans() []api.Span {
	if translation := view.reader.translation; translation != nil {
		return translation.Spans
	}
	return view.reader.article.Spans
}

func (view *Window) renderText(article api.Article) {
	title, body, _ := view.shownText()
	view.reader.title.SetText(title)
	parts := []string{view.byline(article)}
	if article.Author != "" {
		parts = append(parts, article.Author)
	}
	minutes := max(len(strings.Fields(withoutImageMarks(body)))/wordsPerMinute, 1)
	parts = append(parts, languageName(article.Language), strings.Replace(view.text("reading_time"), "%d", itoa(minutes), 1))
	view.reader.metadata.SetText(strings.Join(parts, " · "))
	view.reader.translate.SetTooltipText(view.text(pick(view.reader.translation != nil, "original", "translate")))
	setActive(view.reader.translate, view.reader.translation != nil)
	buffer := view.reader.body.Buffer()
	buffer.SetText(body)
	view.reader.links = nil
	view.reader.fitted = nil
	spans := view.shownSpans()
	view.applyFormatting(buffer, spans, utf8.RuneCountInString(body))
	view.embedImages(buffer, spans)
	view.applyHighlights(buffer)
}

func (view *Window) renderImages(article api.Article) {
	clearBox(view.reader.cover)
	clearBox(view.reader.images)
	placed := placesImages(view.shownSpans())
	for _, image := range article.Images {
		target, share := view.reader.images, imageShare
		if image.URL == article.Cover {
			target, share = view.reader.cover, 1
		} else if placed {
			continue
		}
		view.loadImage(image.URL+"?size=reader", func(texture *gdk.Texture) {
			if view.reader.article != nil && view.reader.article.ID == article.ID {
				target.Append(view.fittedPicture(texture, share))
			}
		})
	}
}
