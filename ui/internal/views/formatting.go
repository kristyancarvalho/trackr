package views

import (
	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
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
	"caption": {"scale": 0.9, "style": pango.StyleItalic, "justification": gtk.JustifyCenter},
	"link":    {"underline": pango.UnderlineSingle},
}

var (
	markedStyle  = textStyle{"background": highlightBackground, "foreground": highlightForeground}
	notedStyle   = textStyle{"background": highlightBackground, "foreground": highlightForeground, "underline": pango.UnderlineDouble}
	pendingStyle = textStyle{"background": pendingBackground, "foreground": highlightForeground}
)

func (view *Window) applyFormatting(buffer *gtk.TextBuffer, spans []api.Span, length int) {
	tags := map[string]*gtk.TextTag{}
	colors := view.codeStyles()
	for _, span := range spans {
		style, known := textStyles[span.Kind]
		if !known {
			style, known = colors[span.Kind]
		}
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

type codePalette struct {
	block, keyword, text, comment, number, name string
}

var (
	lightCode = codePalette{"#f0f0f0", "#8b1f86", "#2e6b2a", "#6a6a6a", "#8a5a00", "#1f55b5"}
	grayCode  = codePalette{"#d8d8d8", "#7a1776", "#245a21", "#555555", "#714a00", "#17448f"}
	darkCode  = codePalette{"#2b2b2b", "#d29ae8", "#a5d67a", "#909090", "#e5b567", "#8ab4ff"}
	blackCode = codePalette{"#141414", "#c792ea", "#9ccc70", "#858585", "#d9a95c", "#82aaff"}
)

func codePaletteFor(theme string, dark bool) codePalette {
	switch {
	case theme == "black":
		return blackCode
	case theme == "gray":
		return grayCode
	case theme == "dark" || theme == "system" && dark:
		return darkCode
	}
	return lightCode
}

func (view *Window) codeStyles() map[string]textStyle {
	palette := codePaletteFor(view.look.settings.Theme, adw.StyleManagerGetDefault().Dark())
	return map[string]textStyle{
		"pre":     {"family": "monospace", "left-margin": 16, "right-margin": 16, "paragraph-background": palette.block, "wrap-mode": gtk.WrapWordChar},
		"keyword": {"foreground": palette.keyword},
		"string":  {"foreground": palette.text},
		"comment": {"foreground": palette.comment, "style": pango.StyleItalic},
		"number":  {"foreground": palette.number},
		"name":    {"foreground": palette.name},
	}
}
