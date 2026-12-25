package views

import (
	"context"
	"errors"
	"net/url"
	"os/exec"
	"time"

	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
	"github.com/kristyancarvalho/trackr/ui/internal/config"
)

const (
	serverCommand  = "trackr-server"
	serverAttempts = 40
	serverWait     = 500 * time.Millisecond
	probeTimeout   = 5 * time.Second
)

func (view *Window) connect() {
	view.status.SetText(view.text("connecting"))
	address := view.client.BaseURL()
	go func() {
		err := probe(view.client)
		if err != nil && startable(address, err) {
			err = view.startLocalServer()
		}
		onMain(func() {
			if err != nil {
				view.status.SetText(view.text("backend_error"))
				view.showServerDialog()
				return
			}
			view.refreshAll()
		})
	}()
}

func probe(client *api.Client) error {
	ctx, cancel := context.WithTimeout(context.Background(), probeTimeout)
	defer cancel()
	_, err := client.Config(ctx)
	return err
}

func startable(address string, err error) bool {
	var unreachable *url.Error
	if address != "" && (!config.IsLocal(address) || !errors.As(err, &unreachable)) {
		return false
	}
	_, missing := exec.LookPath(serverCommand)
	return missing == nil
}

func (view *Window) startLocalServer() error {
	if err := exec.Command(serverCommand, "start").Run(); err != nil {
		return err
	}
	settings, err := config.Load()
	if err != nil {
		return err
	}
	view.client.Configure(settings.APIURL, settings.Token)
	for range serverAttempts {
		if err = probe(view.client); err == nil {
			return nil
		}
		time.Sleep(serverWait)
	}
	return err
}

func (view *Window) refreshAll() {
	view.refreshSettings()
	view.refreshSidebar()
	view.reload()
}

func (view *Window) resetSession() {
	clear(view.thumbnails.textures)
	view.articleList.filter = newFilter()
	view.reader.requested = 0
	view.reader.article = nil
	view.reader.translation = nil
	clear(view.reader.translationBar.pending)
	clear(view.reader.summaryCard.pending)
	clear(view.reader.summaryCard.open)
	view.closeComposer()
	view.renderSelected()
	clearBox(view.panel.cards)
	view.refreshAll()
}

func (view *Window) serverGroup(dialog *adw.PreferencesDialog) *adw.PreferencesGroup {
	group := view.preferencesGroup("server")
	group.SetDescription(view.text("server_help"))
	address := adw.NewEntryRow()
	address.SetTitle(view.text("server_address"))
	address.SetText(view.client.BaseURL())
	token := adw.NewPasswordEntryRow()
	token.SetTitle(view.text("server_token"))
	token.SetText(view.client.Token())
	group.Add(address)
	group.Add(token)

	result := label("", "caption")
	setMargins(result, 8, 4)
	warn := func() {
		result.SetText("")
		if config.IsExposed(address.Text()) {
			result.SetText(view.text("server_insecure"))
		}
	}
	warn()
	address.ConnectChanged(warn)

	save := gtk.NewButtonWithLabel(view.text("server_connect"))
	save.AddCSSClass("suggested-action")
	save.SetHAlign(gtk.AlignEnd)
	save.ConnectClicked(func() {
		settings := config.Settings{APIURL: address.Text(), Token: token.Text()}
		save.SetSensitive(false)
		result.SetText(view.text("connecting"))
		go func() {
			err := probe(api.New(settings.APIURL, settings.Token))
			if err == nil {
				err = config.Save(settings)
			}
			onMain(func() {
				save.SetSensitive(true)
				if err != nil {
					result.SetText(err.Error())
					return
				}
				view.client.Configure(settings.APIURL, settings.Token)
				dialog.Close()
				view.resetSession()
				view.toast(view.text("server_connected"))
			})
		}()
	})
	group.Add(result)
	group.Add(save)
	return group
}

func (view *Window) serverPage(dialog *adw.PreferencesDialog) *adw.PreferencesPage {
	page := view.preferencesPage("server", "network-transmit-receive-symbolic")
	page.Add(view.serverGroup(dialog))
	return page
}

func (view *Window) showServerDialog() {
	dialog := adw.NewPreferencesDialog()
	dialog.SetTitle(view.text("preferences"))
	dialog.SetContentWidth(560)
	dialog.Add(view.serverPage(dialog))
	dialog.Present(&view.window.Window)
}
