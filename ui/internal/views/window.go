package views

import (
	"context"
	"html"
	"os"
	"strings"

	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
	"github.com/diamondburned/gotk4/pkg/core/glib"
	"github.com/diamondburned/gotk4/pkg/gdk/v4"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
	"github.com/kristyancarvalho/trackr/ui/internal/config"
	"github.com/kristyancarvalho/trackr/ui/internal/i18n"
)

const (
	appTitle        = "trackr."
	narrowCondition = "max-width: 1000sp"
	phoneCondition  = "max-width: 680sp"
	monochromeStyle = `
@define-color accent_bg_color #5e5c64;
@define-color accent_fg_color #ffffff;
@define-color accent_color mix(@window_fg_color, @window_bg_color, 0.2);
`
)

type Window struct {
	application *adw.Application
	window      *adw.ApplicationWindow
	client      *api.Client
	language    string
	root        *adw.ToastOverlay
	sidebarView *adw.OverlaySplitView
	contentView *adw.NavigationSplitView
	status      *gtk.Label
	sidebar     sidebar
	articleList articleList
	reader      reader
	labels      map[*gtk.Button]string
	headings    map[*gtk.Label]string
}

func NewWindow(application *adw.Application, settings config.Settings, loadError error) *Window {
	window := adw.NewApplicationWindow(&application.Application)
	window.SetTitle(appTitle)
	window.SetDefaultSize(1260, 800)
	window.SetSizeRequest(360, 400)
	view := &Window{
		application: application,
		window:      window,
		language:    localeLanguage(),
		articleList: articleList{filter: newFilter()},
		labels:      map[*gtk.Button]string{},
		headings:    map[*gtk.Label]string{},
	}
	if loadError == nil {
		view.client = api.New(settings.APIURL, settings.Token)
	}
	applyStyle()
	view.build()
	view.start()
	return view
}

func (view *Window) Present() {
	view.window.Present()
}

func (view *Window) start() {
	if view.client == nil {
		view.status.SetText(view.text("backend_error"))
		return
	}
	view.refreshLanguage()
	view.refreshSidebar()
	view.reload()
	view.watchEvents()
}

func (view *Window) build() {
	toolbar := adw.NewToolbarView()
	header := adw.NewHeaderBar()
	brand := gtk.NewLabel("")
	brand.SetMarkup(`<b>trackr<span foreground="#E4733A">.</span></b>`)
	header.SetTitleWidget(brand)

	filters := view.button("filters")
	filters.ConnectClicked(func() { view.sidebarView.SetShowSidebar(!view.sidebarView.ShowSidebar()) })
	filters.SetVisible(false)
	header.PackStart(filters)
	back := view.button("back")
	back.ConnectClicked(func() { view.contentView.SetShowContent(false) })
	back.SetVisible(false)
	header.PackStart(back)
	collect := view.button("collect")
	collect.ConnectClicked(view.collect)
	header.PackEnd(collect)
	preferences := view.button("preferences")
	preferences.ConnectClicked(view.openPreferences)
	header.PackEnd(preferences)
	toolbar.AddTopBar(header)

	view.root = adw.NewToastOverlay()
	view.root.SetChild(view.layout())
	toolbar.SetContent(view.root)
	view.status = gtk.NewLabel("")
	view.status.SetXAlign(0)
	view.status.SetWrap(true)
	setMargins(view.status, 6, 12)
	toolbar.AddBottomBar(view.status)
	view.window.SetContent(toolbar)
	view.addBreakpoints(filters, back)
	view.attachShortcuts()
}

func (view *Window) layout() gtk.Widgetter {
	view.contentView = adw.NewNavigationSplitView()
	view.contentView.SetSidebar(adw.NewNavigationPage(view.buildArticleList(), appTitle))
	view.contentView.SetContent(adw.NewNavigationPage(view.buildReader(), appTitle))
	view.sidebarView = adw.NewOverlaySplitView()
	view.sidebarView.SetSidebar(view.buildSidebar())
	view.sidebarView.SetContent(view.contentView)
	return view.sidebarView
}

func (view *Window) addBreakpoints(filters, back *gtk.Button) {
	narrow := adw.NewBreakpoint(adw.BreakpointConditionParse(narrowCondition))
	narrow.AddSetter(view.sidebarView, "collapsed", true)
	narrow.AddSetter(filters, "visible", true)
	view.window.AddBreakpoint(narrow)
	phone := adw.NewBreakpoint(adw.BreakpointConditionParse(phoneCondition))
	phone.AddSetter(view.sidebarView, "collapsed", true)
	phone.AddSetter(view.contentView, "collapsed", true)
	phone.AddSetter(filters, "visible", true)
	phone.AddSetter(back, "visible", true)
	view.window.AddBreakpoint(phone)
}

func applyStyle() {
	provider := gtk.NewCSSProvider()
	provider.LoadFromData(monochromeStyle)
	gtk.StyleContextAddProviderForDisplay(gdk.DisplayGetDefault(), provider, gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
}

func onMain(callback func()) {
	glib.IdleAdd(callback)
}

func request[T any](view *Window, work func(context.Context) (T, error), done func(T)) {
	go func() {
		value, err := work(context.Background())
		onMain(func() {
			if err != nil {
				view.showError(err)
				return
			}
			done(value)
		})
	}()
}

func (view *Window) perform(work func(context.Context) error, done func()) {
	request(view, func(ctx context.Context) (struct{}, error) {
		return struct{}{}, work(ctx)
	}, func(struct{}) { done() })
}

func (view *Window) text(key string) string {
	return i18n.Text(view.language, key)
}

func (view *Window) showError(err error) {
	view.status.SetText(err.Error())
	view.notify(err.Error())
}

func (view *Window) notify(message string) {
	view.root.AddToast(adw.NewToast(html.EscapeString(message)))
}

func (view *Window) button(key string) *gtk.Button {
	button := gtk.NewButtonWithLabel(view.text(key))
	view.labels[button] = key
	return button
}

func (view *Window) heading(key string) *gtk.Label {
	label := gtk.NewLabel(view.text(key))
	label.SetXAlign(0)
	label.SetMarginTop(10)
	view.headings[label] = key
	return label
}

func (view *Window) refreshLanguage() {
	request(view, view.client.Config, func(settings map[string]any) {
		view.setLanguage(nestedString(settings, "ui", "language"))
	})
}

func (view *Window) setLanguage(language string) {
	view.language = normalizeLanguage(language)
	for button, key := range view.labels {
		button.SetLabel(view.text(key))
	}
	for label, key := range view.headings {
		label.SetText(view.text(key))
	}
	view.articleList.search.SetPlaceholderText(view.text("search"))
	view.renderSelected()
}

func normalizeLanguage(language string) string {
	value := strings.ToLower(language)
	if value == "" || value == "system" {
		return localeLanguage()
	}
	if strings.HasPrefix(value, "pt") {
		return "pt-BR"
	}
	return "en"
}

func localeLanguage() string {
	if strings.HasPrefix(strings.ToLower(os.Getenv("LANG")), "pt_br") {
		return "pt-BR"
	}
	return "en"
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
