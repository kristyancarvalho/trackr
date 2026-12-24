package views

import (
	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
)

const (
	helpWidth = 42
	dimClass  = "dim-label"
)

func (view *Window) iconButton(icon, tooltip string) *gtk.Button {
	button := gtk.NewButtonFromIconName(icon)
	button.AddCSSClass("flat")
	view.localize(func() { button.SetTooltipText(view.text(tooltip)) })
	return button
}

func (view *Window) labelButton(icon, key string) *gtk.Button {
	button := gtk.NewButton()
	content := adw.NewButtonContent()
	content.SetIconName(icon)
	button.SetChild(content)
	view.localize(func() { content.SetLabel(view.text(key)) })
	return button
}

func (view *Window) newHelp() *gtk.MenuButton {
	button := gtk.NewMenuButton()
	button.SetChild(gtk.NewLabel("?"))
	button.AddCSSClass("flat")
	button.AddCSSClass("circular")
	button.AddCSSClass("help-button")
	button.SetVAlign(gtk.AlignCenter)
	return button
}

func helpPopover(text string) *gtk.Popover {
	label := gtk.NewLabel(text)
	label.SetWrap(true)
	label.SetMaxWidthChars(helpWidth)
	label.SetXAlign(0)
	setMargins(label, 8, 10)
	popover := gtk.NewPopover()
	popover.SetChild(label)
	return popover
}

func (view *Window) helpButton(key string) *gtk.MenuButton {
	button := view.newHelp()
	view.localize(func() { button.SetPopover(helpPopover(view.text(key))) })
	return button
}

func (view *Window) dialogHelp(key string) *gtk.MenuButton {
	button := view.newHelp()
	button.SetPopover(helpPopover(view.text(key)))
	return button
}

func label(text string, classes ...string) *gtk.Label {
	result := gtk.NewLabel(text)
	result.SetXAlign(0)
	result.SetWrap(true)
	for _, class := range classes {
		result.AddCSSClass(class)
	}
	return result
}

func setMargins(widget interface {
	SetMarginStart(int)
	SetMarginEnd(int)
	SetMarginTop(int)
	SetMarginBottom(int)
}, vertical, horizontal int) {
	widget.SetMarginTop(vertical)
	widget.SetMarginBottom(vertical)
	widget.SetMarginStart(horizontal)
	widget.SetMarginEnd(horizontal)
}

func clearBox(box *gtk.Box) {
	for child := box.FirstChild(); child != nil; child = box.FirstChild() {
		box.Remove(child)
	}
}

func scrolled(child gtk.Widgetter) *gtk.ScrolledWindow {
	scroller := gtk.NewScrolledWindow()
	scroller.SetPolicy(gtk.PolicyNever, gtk.PolicyAutomatic)
	scroller.SetChild(child)
	scroller.SetVExpand(true)
	return scroller
}
