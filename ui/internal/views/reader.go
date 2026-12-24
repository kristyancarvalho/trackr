package views

import (
	"context"
	"fmt"
	"unicode/utf8"

	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
	"github.com/diamondburned/gotk4/pkg/gdk/v4"
	"github.com/diamondburned/gotk4/pkg/glib/v2"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

const (
	highlightBackground = "#c9c9c9"
	highlightForeground = "#111111"
	imageMaxWidth       = 640
)

type reader struct {
	title       *gtk.Label
	metadata    *gtk.Label
	body        *gtk.TextView
	scroller    *gtk.ScrolledWindow
	images      *gtk.Box
	annotations *gtk.Box
	save        *gtk.Button
	favorite    *gtk.Button
	translate   *gtk.Button
	article     *api.Article
	translation *api.Translation
	requested   int
	links       []api.Span
}

func (view *Window) buildReader() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 12)
	setMargins(box, 18, 20)
	view.reader.title = gtk.NewLabel(view.text("empty"))
	view.reader.title.SetXAlign(0)
	view.reader.title.SetWrap(true)
	view.reader.title.AddCSSClass("title-2")
	box.Append(view.reader.title)
	view.reader.metadata = gtk.NewLabel("")
	view.reader.metadata.SetXAlign(0)
	view.reader.metadata.SetWrap(true)
	view.reader.metadata.SetSelectable(true)
	view.reader.metadata.AddCSSClass("dim-label")
	box.Append(view.reader.metadata)
	box.Append(view.buildActions())
	box.Append(view.buildArticleBody())
	return box
}

func (view *Window) buildArticleBody() gtk.Widgetter {
	content := gtk.NewBox(gtk.OrientationVertical, 12)
	view.reader.images = gtk.NewBox(gtk.OrientationVertical, 8)
	content.Append(view.reader.images)
	view.reader.body = gtk.NewTextView()
	view.reader.body.SetEditable(false)
	view.reader.body.SetCursorVisible(true)
	view.reader.body.SetWrapMode(gtk.WrapWordChar)
	view.reader.body.SetLeftMargin(8)
	view.reader.body.SetRightMargin(8)
	view.attachLinks()
	content.Append(view.reader.body)
	view.reader.annotations = gtk.NewBox(gtk.OrientationVertical, 6)
	content.Append(view.reader.annotations)
	view.reader.scroller = gtk.NewScrolledWindow()
	view.reader.scroller.SetPolicy(gtk.PolicyNever, gtk.PolicyAutomatic)
	view.reader.scroller.SetChild(content)
	view.reader.scroller.SetVExpand(true)
	return view.reader.scroller
}

func (view *Window) buildActions() gtk.Widgetter {
	actions := gtk.NewFlowBox()
	actions.SetSelectionMode(gtk.SelectionNone)
	actions.SetMaxChildrenPerLine(5)
	view.reader.save = view.button("save")
	view.reader.favorite = view.button("favorite")
	view.reader.translate = view.button("translate")
	highlight := view.button("highlight")
	note := view.button("note")
	view.reader.save.ConnectClicked(view.toggleSaved)
	view.reader.favorite.ConnectClicked(view.toggleFavorite)
	view.reader.translate.ConnectClicked(view.translate)
	highlight.ConnectClicked(view.highlightSelection)
	note.ConnectClicked(view.addNote)
	for _, button := range []*gtk.Button{view.reader.save, view.reader.favorite, view.reader.translate, highlight, note} {
		actions.Append(button)
	}
	return actions
}

func (view *Window) openArticle(id int) {
	if view.client == nil {
		return
	}
	view.reader.requested = id
	request(view, func(ctx context.Context) (api.Article, error) {
		article, err := view.client.Article(ctx, id)
		if err != nil || article.Read {
			return article, err
		}
		_, err = view.client.PatchArticle(ctx, id, map[string]bool{"read": true})
		article.Read = true
		return article, err
	}, func(article api.Article) {
		if view.reader.requested == id {
			view.showArticle(article)
			view.contentView.SetShowContent(true)
		}
	})
}

func (view *Window) showArticle(article api.Article) {
	newArticle := view.reader.article == nil || view.reader.article.ID != article.ID
	view.reader.article = &article
	view.reader.translation = nil
	view.renderSelected()
	if newArticle {
		view.reader.scroller.VAdjustment().SetValue(0)
	}
}

func (view *Window) renderSelected() {
	article := view.reader.article
	if article == nil {
		view.reader.title.SetText(view.text("empty"))
		return
	}
	view.reader.metadata.SetText(fmt.Sprintf("%s · %d · %s", article.Language, article.Score, article.URL))
	view.reader.save.SetLabel(view.markLabel(article.Saved, "saved_mark", "save"))
	view.reader.favorite.SetLabel(view.text("favorite"))
	if article.Favorite {
		view.reader.favorite.SetLabel("♥ " + view.text("favorite"))
	}
	view.renderText(*article)
	view.renderAnnotations(*article)
	view.renderImages(*article)
}

func (view *Window) markLabel(marked bool, on, off string) string {
	if marked {
		return view.text(on)
	}
	return view.text(off)
}

func (view *Window) renderText(article api.Article) {
	title, body, translationID := article.Title, article.Text, 0
	label := "translate"
	if translation := view.reader.translation; translation != nil {
		title, body, translationID = translation.Title, translation.Text, translation.ID
		label = "original"
	}
	view.reader.title.SetText(title)
	view.reader.translate.SetLabel(view.text(label))
	buffer := view.reader.body.Buffer()
	buffer.SetText(body)
	view.reader.links = nil
	if view.reader.translation == nil {
		view.applyFormatting(buffer, article.Spans, utf8.RuneCountInString(body))
	}
	tag := gtk.NewTextTag("")
	tag.Object.SetObjectProperty("background", highlightBackground)
	tag.Object.SetObjectProperty("foreground", highlightForeground)
	buffer.TagTable().Add(tag)
	length := utf8.RuneCountInString(body)
	for _, highlight := range article.Highlights {
		if appliesTo(highlight, translationID, length) {
			buffer.ApplyTag(tag, buffer.IterAtOffset(highlight.Start), buffer.IterAtOffset(highlight.End))
		}
	}
}

func appliesTo(highlight api.Highlight, translationID, length int) bool {
	target := 0
	if highlight.TranslationID != nil {
		target = *highlight.TranslationID
	}
	return target == translationID && !highlight.Detached &&
		highlight.Start >= 0 && highlight.Start < highlight.End && highlight.End <= length
}

func (view *Window) renderAnnotations(article api.Article) {
	clearBox(view.reader.annotations)
	for _, highlight := range article.Highlights {
		view.addAnnotation("“"+highlight.QuotedText+"”", func() { view.deleteHighlight(highlight.ID) })
	}
	for _, note := range article.Notes {
		view.addAnnotation(note.Markdown, func() { view.deleteNote(note.ID) })
	}
}

func (view *Window) addAnnotation(text string, remove func()) {
	row := gtk.NewBox(gtk.OrientationHorizontal, 8)
	label := gtk.NewLabel(text)
	label.SetXAlign(0)
	label.SetWrap(true)
	label.SetHExpand(true)
	row.Append(label)
	button := gtk.NewButtonWithLabel("×")
	button.ConnectClicked(remove)
	row.Append(button)
	view.reader.annotations.Append(row)
}

func (view *Window) renderImages(article api.Article) {
	clearBox(view.reader.images)
	for _, image := range article.Images {
		request(view, func(ctx context.Context) ([]byte, error) {
			return view.client.Media(ctx, image.URL)
		}, func(data []byte) {
			view.addImage(article.ID, data)
		})
	}
}

func (view *Window) addImage(articleID int, data []byte) {
	if view.reader.article == nil || view.reader.article.ID != articleID {
		return
	}
	texture, err := gdk.NewTextureFromBytes(glib.NewBytesWithGo(data))
	if err != nil {
		return
	}
	picture := gtk.NewPictureForPaintable(texture)
	picture.SetContentFit(gtk.ContentFitContain)
	picture.SetCanShrink(true)
	clamp := adw.NewClamp()
	clamp.SetMaximumSize(imageMaxWidth)
	clamp.SetChild(picture)
	view.reader.images.Append(clamp)
}
