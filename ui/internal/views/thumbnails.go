package views

import (
	"context"

	"github.com/diamondburned/gotk4/pkg/gdk/v4"
	"github.com/diamondburned/gotk4/pkg/glib/v2"
)

const (
	parallelImages = 4
	cachedImages   = 300
)

type thumbnails struct {
	textures map[string]*gdk.Texture
	slots    chan struct{}
}

func newThumbnails() thumbnails {
	return thumbnails{textures: map[string]*gdk.Texture{}, slots: make(chan struct{}, parallelImages)}
}

func (view *Window) loadImage(path string, show func(*gdk.Texture)) {
	if texture, cached := view.thumbnails.textures[path]; cached {
		show(texture)
		return
	}
	go func() {
		view.thumbnails.slots <- struct{}{}
		data, err := view.client.Media(context.Background(), path)
		defer func() { <-view.thumbnails.slots }()
		if err != nil {
			return
		}
		texture, err := gdk.NewTextureFromBytes(glib.NewBytesWithGo(data))
		if err != nil {
			return
		}
		onMain(func() { view.showImage(path, texture, show) })
	}()
}

func (view *Window) showImage(path string, texture *gdk.Texture, show func(*gdk.Texture)) {
	if len(view.thumbnails.textures) >= cachedImages {
		clear(view.thumbnails.textures)
	}
	view.thumbnails.textures[path] = texture
	show(texture)
}
