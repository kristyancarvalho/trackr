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
		<-view.thumbnails.slots
		if err != nil {
			return
		}
		onMain(func() { view.showImage(path, data, show) })
	}()
}

func (view *Window) showImage(path string, data []byte, show func(*gdk.Texture)) {
	texture, err := gdk.NewTextureFromBytes(glib.NewBytesWithGo(data))
	if err != nil {
		return
	}
	if len(view.thumbnails.textures) >= cachedImages {
		clear(view.thumbnails.textures)
	}
	view.thumbnails.textures[path] = texture
	show(texture)
}
