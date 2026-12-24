package views

import (
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/diamondburned/gotk4/pkg/pango"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

const (
	highlightBackground = "#c9c9c9"
	pendingBackground   = "#a3a3a3"
	highlightForeground = "#111111"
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

var (
	markedStyle  = textStyle{"background": highlightBackground, "foreground": highlightForeground}
	notedStyle   = textStyle{"background": highlightBackground, "foreground": highlightForeground, "underline": pango.UnderlineDouble}
	pendingStyle = textStyle{"background": pendingBackground, "foreground": highlightForeground}
)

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
		applyTag(buffer, tag, span.Start, span.End)
		if span.Kind == "link" {
			view.reader.links = append(view.reader.links, span)
		}
	}
}

func (view *Window) applyHighlights(buffer *gtk.TextBuffer) {
	marked := newTag(buffer, markedStyle)
	noted := newTag(buffer, notedStyle)
	for _, highlight := range view.visibleHighlights() {
		tag := marked
		if len(view.notesFor(highlight.ID)) > 0 {
			tag = noted
		}
		applyTag(buffer, tag, highlight.Start, highlight.End)
	}
	if pending := view.panel.draft.selection; pending != nil {
		applyTag(buffer, newTag(buffer, pendingStyle), pending.start, pending.end)
	}
}

func (view *Window) visibleHighlights() []api.Highlight {
	if view.reader.article == nil {
		return nil
	}
	_, body, translationID := view.shownText()
	length := len([]rune(body))
	var visible []api.Highlight
	for _, highlight := range view.reader.article.Highlights {
		if appliesTo(highlight, translationID, length) {
			visible = append(visible, highlight)
		}
	}
	return visible
}

func appliesTo(highlight api.Highlight, translationID, length int) bool {
	target := 0
	if highlight.TranslationID != nil {
		target = *highlight.TranslationID
	}
	inside := highlight.Start >= 0 && highlight.Start < highlight.End && highlight.End <= length
	return target == translationID && !highlight.Detached && inside
}

func applyTag(buffer *gtk.TextBuffer, tag *gtk.TextTag, start, end int) {
	buffer.ApplyTag(tag, buffer.IterAtOffset(start), buffer.IterAtOffset(end))
}

func newTag(buffer *gtk.TextBuffer, style textStyle) *gtk.TextTag {
	tag := gtk.NewTextTag("")
	for name, value := range style {
		tag.Object.SetObjectProperty(name, value)
	}
	buffer.TagTable().Add(tag)
	return tag
}
