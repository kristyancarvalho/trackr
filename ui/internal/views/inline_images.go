package views

import (
	"strings"

	"github.com/diamondburned/gotk4/pkg/gdk/v4"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/diamondburned/gotk4/pkg/pango"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

const (
	imageHeight = 360
	imageShare  = 0.7
	imageMark   = "\ufffc"
	imageSpan   = "image"
)

type fittedImage struct {
	picture *gtk.Picture
	width   int
	height  int
	share   float64
}

func fitSize(width, height, column int, share float64) (int, int) {
	if width <= 0 || height <= 0 {
		return 0, 0
	}
	scale := min(1, float64(column)*share/float64(width), float64(imageHeight)/float64(height))
	return max(int(float64(width)*scale), 1), max(int(float64(height)*scale), 1)
}

func placesImages(spans []api.Span) bool {
	for _, span := range spans {
		if span.Kind == imageSpan {
			return true
		}
	}
	return false
}

func withoutImageMarks(text string) string {
	return strings.ReplaceAll(text, imageMark, "")
}

func (view *Window) column() int {
	if width := view.reader.body.Width(); width > 0 {
		return width
	}
	return view.look.settings.Width
}

func (view *Window) fitImages() {
	column := view.column()
	for _, image := range view.reader.fitted {
		width, height := fitSize(image.width, image.height, column, image.share)
		image.picture.SetSizeRequest(width, height)
	}
}

func (view *Window) fittedPicture(texture *gdk.Texture, share float64) gtk.Widgetter {
	picture := gtk.NewPictureForPaintable(texture)
	picture.SetContentFit(gtk.ContentFitContain)
	picture.SetCanShrink(true)
	image := fittedImage{picture: picture, width: texture.Width(), height: texture.Height(), share: share}
	picture.SetSizeRequest(fitSize(image.width, image.height, view.column(), share))
	view.reader.fitted = append(view.reader.fitted, image)
	button := gtk.NewButton()
	button.AddCSSClass("article-image")
	button.SetHAlign(gtk.AlignCenter)
	button.SetCursorFromName("zoom-in")
	button.SetChild(picture)
	button.ConnectClicked(func() { view.enlarge(texture) })
	return button
}

func (view *Window) enlarge(texture *gdk.Texture) {
	window := gtk.NewWindow()
	window.SetTransientFor(&view.window.Window)
	window.SetModal(true)
	window.SetTitle(view.text("image"))
	window.SetDefaultSize(view.window.Width()*9/10, view.window.Height()*9/10)
	picture := gtk.NewPictureForPaintable(texture)
	picture.SetContentFit(gtk.ContentFitScaleDown)
	picture.SetCanShrink(true)
	window.SetChild(picture)
	keys := gtk.NewEventControllerKey()
	keys.ConnectKeyPressed(func(key, _ uint, _ gdk.ModifierType) bool {
		if key != gdk.KEY_Escape {
			return false
		}
		window.Close()
		return true
	})
	window.AddController(keys)
	click := gtk.NewGestureClick()
	click.ConnectReleased(func(int, float64, float64) { window.Close() })
	picture.AddController(click)
	window.Present()
}

func (view *Window) embedImages(buffer *gtk.TextBuffer, spans []api.Span) {
	article := view.reader.article
	length := buffer.CharCount()
	var centered *gtk.TextTag
	for _, span := range spans {
		if span.Kind != imageSpan || span.Start < 0 || span.Start >= length {
			continue
		}
		start, end := buffer.IterAtOffset(span.Start), buffer.IterAtOffset(span.Start+1)
		if buffer.Slice(start, end, true) != imageMark {
			continue
		}
		buffer.Delete(start, end)
		anchor := buffer.CreateChildAnchor(buffer.IterAtOffset(span.Start))
		if span.Href == "" {
			continue
		}
		holder := gtk.NewBox(gtk.OrientationVertical, 0)
		view.reader.body.AddChildAtAnchor(holder, anchor)
		if centered == nil {
			centered = newTag(buffer, textStyle{"justification": gtk.JustifyCenter, "weight": int(pango.WeightNormal)})
		}
		applyTag(buffer, centered, span.Start, span.Start+1)
		view.loadImage(span.Href+"?size=reader", func(texture *gdk.Texture) {
			if view.reader.article != nil && view.reader.article.ID == article.ID && !anchor.Deleted() {
				holder.Append(view.fittedPicture(texture, imageShare))
			}
		})
	}
}
