package views

import (
	"fmt"
	"slices"

	"github.com/diamondburned/gotk4/pkg/gdk/v4"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/config"
)

const interfaceStyle = `
@define-color accent_bg_color #5e5c64;
@define-color accent_fg_color #ffffff;
@define-color accent_color mix(@window_fg_color, @window_bg_color, 0.2);
.nav-row { font-weight: normal; }
button.nav-active, button.nav-active:hover { background: alpha(@window_fg_color, 0.16); font-weight: bold; }
.reading-progress trough, .reading-progress progress { min-height: 2px; border-radius: 0; border: none; }
.reading-progress trough { background: alpha(@window_fg_color, 0.08); }
.reading-progress progress { background: alpha(@window_fg_color, 0.75); }
.translation-bar { padding: 6px 12px; background: alpha(@window_fg_color, 0.07); }
.summary-card { padding: 14px 16px; margin-bottom: 12px; }
.article-list { background: transparent; }
.article-list > row { border-radius: 10px; border-bottom: 1px solid alpha(@window_fg_color, 0.08); }
.article-list > row:selected { background: alpha(@window_fg_color, 0.14); }
.article-title { font-size: 1.05em; }
.article-title.unread { font-weight: 700; }
.unread-pin { min-width: 9px; min-height: 9px; border-radius: 9px; }
.unread-pin.unread { background: #3584e4; }
.help-button { min-width: 20px; min-height: 20px; }
.help-button > button { min-width: 20px; min-height: 20px; padding: 0; font-weight: bold; opacity: 0.65; }
.thumbnail { border-radius: 8px; }
.article-image { padding: 0; min-height: 0; min-width: 0; background: none; border: none; border-radius: 8px; }
.quote { border-left: 3px solid alpha(@window_fg_color, 0.45); padding-left: 10px; font-style: italic; }
`

var (
	themes   = []string{"system", "light", "gray", "dark", "black"}
	families = []string{"serif", "sans-serif", "monospace"}
	palettes = map[string][2]string{
		"light": {"#ffffff", "#1c1c1c"},
		"gray":  {"#e6e6e6", "#222222"},
		"dark":  {"#1e1e1e", "#dddddd"},
		"black": {"#000000", "#c4c4c4"},
	}
)

type look struct {
	settings config.Reading
	provider *gtk.CSSProvider
}

func newLook() look {
	return look{settings: config.LoadReading(), provider: gtk.NewCSSProvider()}
}

func (view *Window) applyLook() {
	display := gdk.DisplayGetDefault()
	base := gtk.NewCSSProvider()
	base.LoadFromData(interfaceStyle)
	gtk.StyleContextAddProviderForDisplay(display, base, gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
	gtk.StyleContextAddProviderForDisplay(display, view.look.provider, gtk.STYLE_PROVIDER_PRIORITY_APPLICATION+1)
	view.styleReader()
}

func (view *Window) styleReader() {
	settings := view.look.settings
	css := fmt.Sprintf(
		".reader-text { font-family: %s; font-size: %dpt; }\n.reader-title { font-family: %s; font-size: %dpt; font-weight: 700; }\n",
		settings.Family, settings.Size, settings.Family, settings.Size*17/10,
	)
	if palette, custom := palettes[settings.Theme]; custom {
		css += fmt.Sprintf(
			".reader-surface, .reader-surface .reader-text, .reader-surface .reader-text text { background: %s; color: %s; }\n.reader-surface .reader-title { color: %s; }\n",
			palette[0], palette[1], palette[1],
		)
	} else {
		css += ".reader-text, .reader-text text { background: transparent; }\n"
	}
	view.look.provider.LoadFromData(css)
	view.reader.clamp.SetMaximumSize(settings.Width)
	spacing := int(float64(settings.Size) * (settings.Spacing - 1))
	view.reader.body.SetPixelsInsideWrap(spacing)
	view.reader.body.SetPixelsBelowLines(spacing / 2)
}

func (view *Window) changeLook(change func(*config.Reading)) {
	change(&view.look.settings)
	view.styleReader()
	view.renderSelected()
	if err := config.SaveReading(view.look.settings); err != nil {
		view.showError(err)
	}
}

func (view *Window) appearanceButton() *gtk.MenuButton {
	button := gtk.NewMenuButton()
	button.SetIconName("preferences-desktop-font-symbolic")
	button.AddCSSClass("flat")
	view.localize(func() {
		button.SetTooltipText(view.text("appearance"))
		button.SetPopover(view.appearancePopover())
	})
	return button
}

func (view *Window) appearancePopover() *gtk.Popover {
	grid := gtk.NewGrid()
	grid.SetRowSpacing(8)
	grid.SetColumnSpacing(12)
	setMargins(grid, 8, 8)
	settings := view.look.settings

	theme := view.choice("theme_", themes, settings.Theme, func(value string) {
		view.changeLook(func(reading *config.Reading) { reading.Theme = value })
	})
	family := view.choice("font_", families, settings.Family, func(value string) {
		view.changeLook(func(reading *config.Reading) { reading.Family = value })
	})
	size := stepper(9, 28, 1, float64(settings.Size), func(value float64) {
		view.changeLook(func(reading *config.Reading) { reading.Size = int(value) })
	})
	spacing := stepper(1, 2.4, 0.1, settings.Spacing, func(value float64) {
		view.changeLook(func(reading *config.Reading) { reading.Spacing = value })
	})
	spacing.SetDigits(1)
	width := stepper(420, 1200, 60, float64(settings.Width), func(value float64) {
		view.changeLook(func(reading *config.Reading) { reading.Width = int(value) })
	})
	rows := []struct {
		key    string
		widget gtk.Widgetter
	}{{"theme", theme}, {"font", family}, {"font_size", size}, {"line_spacing", spacing}, {"text_width", width}}
	for index, row := range rows {
		grid.Attach(label(view.text(row.key)), 0, index, 1, 1)
		grid.Attach(row.widget, 1, index, 1, 1)
	}
	popover := gtk.NewPopover()
	popover.SetChild(grid)
	return popover
}

func (view *Window) choice(prefix string, values []string, current string, change func(string)) *gtk.DropDown {
	names := make([]string, len(values))
	for index, value := range values {
		names[index] = view.text(prefix + value)
	}
	drop := gtk.NewDropDownFromStrings(names)
	if index := slices.Index(values, current); index >= 0 {
		drop.SetSelected(uint(index))
	}
	drop.Object.NotifyProperty("selected", func() {
		if index := int(drop.Selected()); index < len(values) {
			change(values[index])
		}
	})
	return drop
}

func stepper(minimum, maximum, step, current float64, change func(float64)) *gtk.SpinButton {
	spin := gtk.NewSpinButtonWithRange(minimum, maximum, step)
	spin.SetValue(current)
	spin.ConnectValueChanged(func() { change(spin.Value()) })
	return spin
}
