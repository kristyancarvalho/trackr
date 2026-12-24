package views

import (
	"context"
	"html"
	"os"
	"strings"

	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
	"github.com/diamondburned/gotk4/pkg/core/glib"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
	"github.com/kristyancarvalho/trackr/ui/internal/config"
	"github.com/kristyancarvalho/trackr/ui/internal/i18n"
)

const (
	appTitle        = "trackr."
	narrowCondition = "max-width: 1200sp"
	phoneCondition  = "max-width: 720sp"
)

type Window struct {
	application *adw.Application
	window      *adw.ApplicationWindow
	client      *api.Client
	language    string
	notify      bool

	targetLanguage string
	hiddenSidebar  map[string]bool
	root           *adw.ToastOverlay
	sidebarView    *adw.OverlaySplitView
	listView       *adw.OverlaySplitView
	panelView      *adw.OverlaySplitView
	status         *gtk.Label
	sidebar        sidebar
	articleList    articleList
	reader         reader
	panel          panel
	look           look
	thumbnails     thumbnails
	localized      []func()
}

func NewWindow(application *adw.Application, settings config.Settings, loadError error) *Window {
	window := adw.NewApplicationWindow(&application.Application)
	window.SetTitle(appTitle)
	window.SetDefaultSize(1320, 840)
	window.SetSizeRequest(360, 400)
	view := &Window{
		application:   application,
		window:        window,
		language:      localeLanguage(),
		notify:        true,
		hiddenSidebar: map[string]bool{},
		articleList:   articleList{filter: newFilter()},
		look:          newLook(),
		thumbnails:    newThumbnails(),
	}
	if loadError == nil {
		view.client = api.New(settings.APIURL, settings.Token)
	}
	view.build()
	view.addActions()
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
	view.refreshSettings()
	view.refreshSidebar()
	view.reload()
	view.watchEvents()
}

func (view *Window) build() {
	toolbar := adw.NewToolbarView()
	header := adw.NewHeaderBar()
	brand := gtk.NewLabel("")
	brand.SetMarkup(`<span size="large" weight="bold">trackr<span foreground="#E4733A">.</span></span>`)
	header.SetTitleWidget(brand)

	filters := view.iconButton("sidebar-show-symbolic", "filters")
	filters.ConnectClicked(func() { toggle(view.sidebarView) })
	header.PackStart(filters)
	list := view.iconButton("view-dual-symbolic", "toggle_list")
	list.ConnectClicked(func() { toggle(view.listView) })
	header.PackStart(list)
	preferences := view.iconButton("preferences-system-symbolic", "preferences")
	preferences.ConnectClicked(func() { view.openPreferences("") })
	header.PackEnd(preferences)
	collect := view.iconButton("view-refresh-symbolic", "collect")
	collect.ConnectClicked(view.collect)
	header.PackEnd(collect)
	toolbar.AddTopBar(header)

	view.root = adw.NewToastOverlay()
	view.root.SetChild(view.layout())
	toolbar.SetContent(view.root)
	view.status = gtk.NewLabel("")
	view.status.SetXAlign(0)
	view.status.SetWrap(true)
	view.status.AddCSSClass("caption")
	view.status.AddCSSClass(dimClass)
	setMargins(view.status, 4, 12)
	toolbar.AddBottomBar(view.status)
	view.window.SetContent(toolbar)
	view.addBreakpoints()
	view.attachShortcuts()
	view.applyLook()
}

func (view *Window) layout() gtk.Widgetter {
	view.panelView = splitView(view.buildPanel(), view.buildReader(), 280, 360)
	view.panelView.SetSidebarPosition(gtk.PackEnd)
	view.panelView.SetPINSidebar(true)
	view.panelView.SetShowSidebar(false)
	view.listView = splitView(view.buildArticleList(), view.panelView, 340, 420)
	view.sidebarView = splitView(view.buildSidebar(), view.listView, 220, 250)
	return view.sidebarView
}

func splitView(side, content gtk.Widgetter, minimum, maximum float64) *adw.OverlaySplitView {
	split := adw.NewOverlaySplitView()
	split.SetSidebar(side)
	split.SetContent(content)
	split.SetMinSidebarWidth(minimum)
	split.SetMaxSidebarWidth(maximum)
	return split
}

func toggle(split *adw.OverlaySplitView) {
	split.SetShowSidebar(!split.ShowSidebar())
}

func (view *Window) addBreakpoints() {
	narrow := adw.NewBreakpoint(adw.BreakpointConditionParse(narrowCondition))
	narrow.AddSetter(view.sidebarView, "collapsed", true)
	narrow.AddSetter(view.panelView, "collapsed", true)
	view.window.AddBreakpoint(narrow)
	phone := adw.NewBreakpoint(adw.BreakpointConditionParse(phoneCondition))
	phone.AddSetter(view.sidebarView, "collapsed", true)
	phone.AddSetter(view.panelView, "collapsed", true)
	phone.AddSetter(view.listView, "collapsed", true)
	view.window.AddBreakpoint(phone)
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

func (view *Window) localize(update func()) {
	view.localized = append(view.localized, update)
	update()
}

func (view *Window) showError(err error) {
	view.status.SetText(err.Error())
	view.toast(err.Error())
}

func (view *Window) toast(message string) {
	view.root.AddToast(adw.NewToast(html.EscapeString(message)))
}

func (view *Window) refreshSettings() {
	request(view, view.client.Config, view.applySettings)
}

func (view *Window) applySettings(settings map[string]any) {
	interfaceSettings := nestedMap(settings, "ui")
	view.notify = boolValue(interfaceSettings["notifications"])
	view.window.SetHideOnClose(boolValue(interfaceSettings["background"]))
	view.setLanguage(stringValue(interfaceSettings["language"]))
	view.applyHiddenSidebar(interfaceSettings["hidden_sidebar"])
	if language := nestedString(settings, "translation", "target_language"); language != view.targetLanguage {
		view.targetLanguage = language
		view.showTranslationState()
		view.showSummaryState()
	}
}

func (view *Window) setLanguage(language string) {
	selected := normalizeLanguage(language)
	if selected == view.language {
		return
	}
	view.language = selected
	for _, update := range view.localized {
		update()
	}
	view.refreshSidebar()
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
