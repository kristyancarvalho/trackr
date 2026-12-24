package main

import (
	"os"

	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
	"github.com/diamondburned/gotk4/pkg/gio/v2"
	"github.com/kristyancarvalho/trackr/ui/internal/config"
	"github.com/kristyancarvalho/trackr/ui/internal/views"
)

func main() {
	settings, loadError := config.Load()
	application := adw.NewApplication("io.github.kristyancarvalho.trackr", gio.ApplicationDefaultFlags)
	var shell *views.Window
	application.ConnectActivate(func() {
		if shell != nil {
			shell.Present()
			return
		}
		shell = views.NewWindow(application, settings, loadError)
		shell.Present()
	})
	if code := application.Run(os.Args); code > 0 {
		os.Exit(code)
	}
}
