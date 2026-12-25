package views

import (
	"context"
	"strconv"
	"strings"

	"github.com/diamondburned/gotk4/pkg/core/glib"
	"github.com/diamondburned/gotk4/pkg/gdk/v4"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
)

type selectionPointer struct {
	x       float64
	y       float64
	popover *gtk.Popover
	pending bool
}

const releaseDelay = 120

type selection struct {
	start         int
	end           int
	quoted        string
	translationID *int
}

func itoa(value int) string {
	return strconv.Itoa(value)
}

func (view *Window) attachSelection() {
	controllers := view.reader.body.ObserveControllers()
	for position := range controllers.NItems() {
		switch gesture := controllers.Item(position).Cast().(type) {
		case *gtk.GestureDrag:
			gesture.ConnectDragBegin(view.trackPointer)
			gesture.ConnectDragEnd(func(_, _ float64) { view.scheduleRelease() })
		case *gtk.GestureClick:
			gesture.ConnectReleased(func(_ int, x, y float64) {
				view.trackPointer(x, y)
				view.scheduleRelease()
			})
		}
	}
}

func (view *Window) trackPointer(x, y float64) {
	view.reader.pointer.x, view.reader.pointer.y = x, y
}

func (view *Window) pointAtSelection() {
	_, end, selected := view.reader.body.Buffer().SelectionBounds()
	if !selected {
		return
	}
	location := view.reader.body.IterLocation(end)
	x, y := view.reader.body.BufferToWindowCoords(gtk.TextWindowWidget, location.X(), location.Y()+location.Height())
	view.trackPointer(float64(x), float64(y))
}

func (view *Window) scheduleRelease() {
	if view.reader.pointer.pending {
		return
	}
	view.reader.pointer.pending = true
	glib.TimeoutAdd(releaseDelay, func() {
		view.reader.pointer.pending = false
		view.pointerReleased()
	})
}

func (view *Window) pointerReleased() {
	if view.reader.article == nil {
		return
	}
	if selected, ok := view.currentSelection(); ok {
		if view.composing() {
			view.quoteSelection(selected)
			return
		}
		view.showSelectionMenu()
		return
	}
	view.followClick()
}

func (view *Window) offsetAt(x, y float64) (int, bool) {
	column, line := view.reader.body.WindowToBufferCoords(gtk.TextWindowWidget, int(x), int(y))
	iter, found := view.reader.body.IterAtLocation(column, line)
	if !found {
		return 0, false
	}
	return iter.Offset(), true
}

func (view *Window) followClick() {
	offset, found := view.offsetAt(view.reader.pointer.x, view.reader.pointer.y)
	if !found {
		return
	}
	for _, highlight := range view.visibleHighlights() {
		if offset >= highlight.Start && offset < highlight.End {
			view.showHighlight(highlight)
			return
		}
	}
	for _, link := range view.reader.links {
		if offset >= link.Start && offset < link.End {
			view.openLink(link.Href)
			return
		}
	}
}

func (view *Window) openLink(address string) {
	gtk.NewURILauncher(address).Launch(context.Background(), &view.window.Window, nil)
}

func (view *Window) popup(child gtk.Widgetter) {
	view.dismissPopup()
	popover := gtk.NewPopover()
	popover.SetChild(child)
	popover.SetParent(view.reader.body)
	area := gdk.NewRectangle(int(view.reader.pointer.x), int(view.reader.pointer.y), 1, 1)
	popover.SetPointingTo(&area)
	view.reader.pointer.popover = popover
	popover.Popup()
}

func (view *Window) dismissPopup() {
	if popover := view.reader.pointer.popover; popover != nil {
		view.reader.pointer.popover = nil
		popover.Popdown()
		popover.Unparent()
	}
}

func (view *Window) menuButton(icon, key string, action func()) *gtk.Button {
	button := gtk.NewButtonFromIconName(icon)
	button.AddCSSClass("flat")
	button.SetTooltipText(view.text(key))
	button.ConnectClicked(func() {
		view.dismissPopup()
		action()
	})
	return button
}

func (view *Window) showSelectionMenu() {
	view.pointAtSelection()
	row := gtk.NewBox(gtk.OrientationHorizontal, 4)
	row.Append(view.menuButton("format-text-underline-symbolic", "highlight", view.highlightSelection))
	row.Append(view.menuButton("document-edit-symbolic", "note", view.addNote))
	row.Append(view.menuButton("edit-copy-symbolic", "copy", view.copySelection))
	view.popup(row)
}

func (view *Window) showHighlight(highlight api.Highlight) {
	box := gtk.NewBox(gtk.OrientationVertical, 8)
	setMargins(box, 6, 6)
	for _, note := range view.notesFor(highlight.ID) {
		text := label(note.Markdown)
		text.SetMaxWidthChars(helpWidth)
		box.Append(text)
	}
	row := gtk.NewBox(gtk.OrientationHorizontal, 4)
	row.Append(view.menuButton("document-edit-symbolic", "note", func() { view.noteOnHighlight(highlight) }))
	row.Append(view.menuButton("view-list-symbolic", "annotations", func() { view.panelView.SetShowSidebar(true) }))
	row.Append(view.menuButton("edit-delete-symbolic", "remove_highlight", func() { view.deleteHighlight(highlight.ID) }))
	box.Append(row)
	view.popup(box)
}

func (view *Window) currentSelection() (selection, bool) {
	if article := view.reader.article; article != nil {
		partial := view.reader.translationBar.pending[article.ID]
		if partial != nil && partial.paragraphs != nil && view.reader.translation == nil {
			return selection{}, false
		}
	}
	buffer := view.reader.body.Buffer()
	start, end, selected := buffer.SelectionBounds()
	if !selected || strings.TrimSpace(withoutImageMarks(buffer.Slice(start, end, true))) == "" {
		return selection{}, false
	}
	result := selection{start: start.Offset(), end: end.Offset(), quoted: buffer.Slice(start, end, true)}
	if view.reader.translation != nil {
		id := view.reader.translation.ID
		result.translationID = &id
	}
	return result, true
}

func (view *Window) copySelection() {
	if selected, ok := view.currentSelection(); ok {
		view.reader.body.Clipboard().SetText(withoutImageMarks(selected.quoted))
	}
}
