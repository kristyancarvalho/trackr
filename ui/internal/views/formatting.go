package views

import (
	"context"

	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/diamondburned/gotk4/pkg/pango"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

type textStyle map[string]any

var textStyles = map[string]textStyle{
	"bold":    {"weight": int(pango.WeightBold)},
	"italic":  {"style": pango.StyleItalic},
	"heading": {"weight": int(pango.WeightBold), "scale": 1.25},
	"quote":   {"left-margin": 32, "style": pango.StyleItalic},
	"code":    {"family": "monospace"},
	"pre":     {"family": "monospace", "left-margin": 24},
	"link":    {"underline": pango.UnderlineSingle},
}

func (view *Window) applyFormatting(buffer *gtk.TextBuffer, spans []api.Span, length int) {
	tags := map[string]*gtk.TextTag{}
	for _, span := range spans {
		style, known := textStyles[span.Kind]
		if !known || span.Start < 0 || span.Start >= span.End || span.End > length {
			continue
		}
		tag := tags[span.Kind]
		if tag == nil {
			tag = newTag(buffer, style)
			tags[span.Kind] = tag
		}
		buffer.ApplyTag(tag, buffer.IterAtOffset(span.Start), buffer.IterAtOffset(span.End))
		if span.Kind == "link" {
			view.reader.links = append(view.reader.links, span)
		}
	}
}

func newTag(buffer *gtk.TextBuffer, style textStyle) *gtk.TextTag {
	tag := gtk.NewTextTag("")
	for name, value := range style {
		tag.Object.SetObjectProperty(name, value)
	}
	buffer.TagTable().Add(tag)
	return tag
}

func (view *Window) attachLinks() {
	click := gtk.NewGestureClick()
	click.ConnectReleased(func(_ int, x, y float64) { view.followLink(x, y) })
	view.reader.body.AddController(click)
}

func (view *Window) followLink(x, y float64) {
	if _, _, selected := view.reader.body.Buffer().SelectionBounds(); selected {
		return
	}
	column, line := view.reader.body.WindowToBufferCoords(gtk.TextWindowWidget, int(x), int(y))
	iter, found := view.reader.body.IterAtLocation(column, line)
	if !found {
		return
	}
	offset := iter.Offset()
	for _, link := range view.reader.links {
		if offset >= link.Start && offset < link.End {
			gtk.NewURILauncher(link.Href).Launch(context.Background(), &view.window.Window, nil)
			return
		}
	}
}
