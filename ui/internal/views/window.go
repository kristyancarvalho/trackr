package views

import (
	"context"
	"errors"
	"fmt"
	"html"
	"os"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/diamondburned/gotk4-adwaita/pkg/adw"
	"github.com/diamondburned/gotk4/pkg/gdk/v4"
	"github.com/diamondburned/gotk4/pkg/glib/v2"
	"github.com/diamondburned/gotk4/pkg/gtk/v4"
	"github.com/kristyancarvalho/trackr/ui/internal/api"
	"github.com/kristyancarvalho/trackr/ui/internal/config"
	"github.com/kristyancarvalho/trackr/ui/internal/i18n"
)

type filter struct {
	name      string
	query     string
	tag       string
	language  string
	source    int
	saved     bool
	favorite  bool
	unread    bool
	annotated bool
}

type Window struct {
	application     *adw.Application
	window          *adw.ApplicationWindow
	client          *api.Client
	language        string
	root            *adw.ToastOverlay
	list            *gtk.ListBox
	sourceContainer *gtk.Box
	tagContainer    *gtk.Box
	search          *gtk.SearchEntry
	status          *gtk.Label
	title           *gtk.Label
	metadata        *gtk.Label
	body            *gtk.TextView
	images          *gtk.Box
	notes           *gtk.Box
	saveButton      *gtk.Button
	favoriteButton  *gtk.Button
	translateButton *gtk.Button
	filter          filter
	articles        []api.Article
	selected        *api.Article
	translation     *api.Translation
	showTranslation bool
	loadError       error
	requestID       int
	buttonLabels    map[*gtk.Button]string
	sectionLabels   map[*gtk.Label]string
}

var tagPattern = regexp.MustCompile(`<[^>]*>`)

func NewWindow(application *adw.Application, settings config.Settings, loadError error) *Window {
	window := adw.NewApplicationWindow(&application.Application)
	window.SetTitle("trackr.")
	window.SetDefaultSize(1260, 800)
	view := &Window{
		application:   application,
		window:        window,
		language:      localeLanguage(),
		loadError:     loadError,
		filter:        filter{name: "New", unread: true},
		buttonLabels:  map[*gtk.Button]string{},
		sectionLabels: map[*gtk.Label]string{},
	}
	if loadError == nil {
		view.client = api.New(settings.APIURL, settings.Token)
	}
	view.build()
	if view.client != nil {
		view.refreshLanguage()
		view.reload()
		view.watchEvents()
	}
	return view
}

func (view *Window) Present() {
	view.window.Present()
}

func (view *Window) build() {
	toolbar := adw.NewToolbarView()
	header := adw.NewHeaderBar()
	brand := gtk.NewLabel("")
	brand.SetMarkup(`trackr<span foreground="#E4733A">.</span>`)
	header.SetTitleWidget(brand)
	collect := view.button("collect")
	collect.ConnectClicked(view.collect)
	header.PackEnd(collect)
	preferences := view.button("preferences")
	preferences.ConnectClicked(view.openPreferences)
	header.PackEnd(preferences)
	toolbar.AddTopBar(header)
	view.root = adw.NewToastOverlay()
	view.root.SetChild(view.content())
	toolbar.SetContent(view.root)
	view.window.SetContent(toolbar)
	view.status = gtk.NewLabel("")
	view.status.SetXAlign(0)
	view.status.SetMarginStart(12)
	view.status.SetMarginEnd(12)
	view.status.SetMarginTop(6)
	view.status.SetMarginBottom(6)
	toolbar.AddBottomBar(view.status)
	view.attachShortcuts()
	if view.loadError != nil {
		view.status.SetText(i18n.Text(view.language, "backend_error"))
	}
}

func (view *Window) content() gtk.Widgetter {
	outer := gtk.NewPaned(gtk.OrientationHorizontal)
	outer.SetPosition(220)
	outer.SetStartChild(view.sidebar())
	inner := gtk.NewPaned(gtk.OrientationHorizontal)
	inner.SetPosition(360)
	inner.SetStartChild(view.articlePane())
	inner.SetEndChild(view.readerPane())
	outer.SetEndChild(inner)
	return outer
}

func (view *Window) sidebar() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 8)
	box.SetMarginStart(12)
	box.SetMarginEnd(12)
	box.SetMarginTop(12)
	box.SetMarginBottom(12)
	box.Append(view.filterButton("New", filter{name: "New", unread: true}))
	box.Append(view.filterButton("Saved", filter{name: "Saved", saved: true}))
	box.Append(view.filterButton("Favorites", filter{name: "Favorites", favorite: true}))
	box.Append(view.filterButton("Annotated", filter{name: "Annotated", annotated: true}))
	box.Append(view.sectionLabel("sources"))
	box.Append(view.sourceList())
	box.Append(view.sectionLabel("tags"))
	box.Append(view.tagList())
	box.Append(view.sectionLabel("languages"))
	box.Append(view.languageList())
	scroller := gtk.NewScrolledWindow()
	scroller.SetChild(box)
	scroller.SetMinContentWidth(195)
	return scroller
}

func (view *Window) articlePane() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 8)
	box.SetMarginStart(12)
	box.SetMarginEnd(12)
	box.SetMarginTop(12)
	view.search = gtk.NewSearchEntry()
	view.search.SetPlaceholderText(i18n.Text(view.language, "search"))
	view.search.ConnectSearchChanged(func() {
		view.filter.query = view.search.Text()
	})
	view.search.ConnectActivate(view.reload)
	box.Append(view.search)
	view.list = gtk.NewListBox()
	view.list.SetSelectionMode(gtk.SelectionSingle)
	view.list.ConnectRowActivated(func(row *gtk.ListBoxRow) {
		index := row.Index()
		if index >= 0 && index < len(view.articles) {
			view.openArticle(view.articles[index].ID)
		}
	})
	scroller := gtk.NewScrolledWindow()
	scroller.SetChild(view.list)
	box.Append(scroller)
	return box
}

func (view *Window) readerPane() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 12)
	box.SetMarginStart(20)
	box.SetMarginEnd(20)
	box.SetMarginTop(18)
	box.SetMarginBottom(18)
	view.title = gtk.NewLabel(i18n.Text(view.language, "empty"))
	view.title.SetXAlign(0)
	view.title.SetWrap(true)
	box.Append(view.title)
	view.metadata = gtk.NewLabel("")
	view.metadata.SetXAlign(0)
	box.Append(view.metadata)
	actions := gtk.NewBox(gtk.OrientationHorizontal, 8)
	view.saveButton = view.button("save")
	view.saveButton.ConnectClicked(view.toggleSaved)
	actions.Append(view.saveButton)
	view.favoriteButton = view.button("favorite")
	view.favoriteButton.ConnectClicked(view.toggleFavorite)
	actions.Append(view.favoriteButton)
	view.translateButton = view.button("translate")
	view.translateButton.ConnectClicked(view.translate)
	actions.Append(view.translateButton)
	highlight := view.button("highlight")
	highlight.ConnectClicked(view.highlightSelection)
	actions.Append(highlight)
	note := view.button("note")
	note.ConnectClicked(view.addNote)
	actions.Append(note)
	box.Append(actions)
	view.images = gtk.NewBox(gtk.OrientationVertical, 8)
	box.Append(view.images)
	view.body = gtk.NewTextView()
	view.body.SetEditable(false)
	view.body.SetCursorVisible(true)
	view.body.SetWrapMode(gtk.WrapWordChar)
	view.body.SetLeftMargin(8)
	view.body.SetRightMargin(8)
	bodyScroll := gtk.NewScrolledWindow()
	bodyScroll.SetChild(view.body)
	bodyScroll.SetVExpand(true)
	box.Append(bodyScroll)
	view.notes = gtk.NewBox(gtk.OrientationVertical, 6)
	box.Append(view.notes)
	return box
}

func (view *Window) filterButton(label string, selected filter) *gtk.Button {
	button := view.button(strings.ToLower(label))
	button.ConnectClicked(func() {
		view.filter = selected
		view.search.SetText("")
		view.reload()
	})
	return button
}

func (view *Window) sourceList() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 2)
	view.sourceContainer = box
	if view.client == nil {
		return box
	}
	view.refreshSources()
	return box
}

func (view *Window) refreshSources() {
	if view.client == nil || view.sourceContainer == nil {
		return
	}
	go func() {
		sources, err := view.client.Sources(context.Background())
		glib.IdleAdd(func() bool {
			if err != nil {
				return false
			}
			clearBox(view.sourceContainer)
			for _, source := range sources {
				if !source.Enabled {
					continue
				}
				current := source
				label := current.Name
				if current.LastError != "" {
					label += " · " + current.LastError
				}
				button := gtk.NewButtonWithLabel(label)
				button.ConnectClicked(func() {
					view.filter = filter{name: current.Name, source: current.ID}
					view.reload()
				})
				view.sourceContainer.Append(button)
			}
			return false
		})
	}()
}

func (view *Window) tagList() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 2)
	view.tagContainer = box
	if view.client == nil {
		return box
	}
	view.refreshTags()
	return box
}

func (view *Window) refreshTags() {
	if view.client == nil || view.tagContainer == nil {
		return
	}
	go func() {
		tags, err := view.client.Tags(context.Background())
		glib.IdleAdd(func() bool {
			if err != nil {
				return false
			}
			clearBox(view.tagContainer)
			for _, tag := range tags {
				current := tag.Name
				button := gtk.NewButtonWithLabel(current)
				button.ConnectClicked(func() {
					view.filter = filter{name: current, tag: current}
					view.reload()
				})
				view.tagContainer.Append(button)
			}
			return false
		})
	}()
}

func (view *Window) languageList() gtk.Widgetter {
	box := gtk.NewBox(gtk.OrientationVertical, 2)
	if view.client == nil {
		return box
	}
	go func() {
		sources, err := view.client.Sources(context.Background())
		languages := map[string]bool{}
		if err == nil {
			for _, source := range sources {
				if source.Enabled {
					languages[source.Language] = true
				}
			}
		}
		glib.IdleAdd(func() bool {
			values := make([]string, 0, len(languages))
			for language := range languages {
				values = append(values, language)
			}
			sort.Strings(values)
			for _, language := range values {
				current := language
				button := gtk.NewButtonWithLabel(current)
				button.ConnectClicked(func() {
					view.filter = filter{name: current, language: current}
					view.reload()
				})
				box.Append(button)
			}
			return false
		})
	}()
	return box
}

func (view *Window) reload() {
	if view.client == nil {
		return
	}
	filterValue := view.filter
	if view.search != nil && view.search.Text() != "" {
		filterValue.query = view.search.Text()
	}
	view.status.SetText(i18n.Text(view.language, "loading"))
	go func() {
		articles, err := view.client.Articles(
			context.Background(), filterValue.query, filterValue.tag, filterValue.language,
			filterValue.source, filterValue.saved, filterValue.favorite, filterValue.unread, filterValue.annotated,
		)
		glib.IdleAdd(func() bool {
			if err != nil {
				view.showError(err)
				return false
			}
			view.articles = articles.Items
			view.list.RemoveAll()
			for _, article := range view.articles {
				row := gtk.NewListBoxRow()
				content := gtk.NewBox(gtk.OrientationVertical, 4)
				content.SetMarginStart(10)
				content.SetMarginEnd(10)
				content.SetMarginTop(8)
				content.SetMarginBottom(8)
				label := gtk.NewLabel(article.Title)
				label.SetXAlign(0)
				label.SetWrap(true)
				content.Append(label)
				details := gtk.NewLabel(fmt.Sprintf("%s · %d", article.Language, article.Score))
				details.SetXAlign(0)
				content.Append(details)
				row.SetChild(content)
				view.list.Append(row)
			}
			view.status.SetText(fmt.Sprintf("%d · %s", len(view.articles), view.filterLabel(filterValue.name)))
			return false
		})
	}()
}

func (view *Window) openArticle(id int) {
	if view.client == nil {
		return
	}
	view.requestID = id
	go func() {
		article, err := view.client.Article(context.Background(), id)
		if err == nil && !article.Read {
			_, err = view.client.PatchArticle(context.Background(), id, map[string]bool{"read": true})
			article.Read = true
		}
		glib.IdleAdd(func() bool {
			if err != nil {
				view.showError(err)
				return false
			}
			view.selected = &article
			view.translation = nil
			view.showTranslation = false
			view.renderArticle(article)
			return false
		})
	}()
}

func (view *Window) renderArticle(article api.Article) {
	view.title.SetText(article.Title)
	view.metadata.SetText(fmt.Sprintf("%s · %d · %s", article.Language, article.Score, article.URL))
	if article.Saved {
		view.saveButton.SetLabel(i18n.Text(view.language, "saved"))
	} else {
		view.saveButton.SetLabel(i18n.Text(view.language, "save"))
	}
	if article.Favorite {
		view.favoriteButton.SetLabel("♥")
	} else {
		view.favoriteButton.SetLabel(i18n.Text(view.language, "favorite"))
	}
	view.translateButton.SetLabel(i18n.Text(view.language, "translate"))
	view.body.Buffer().SetText(article.Text)
	view.applyHighlights(article)
	clearBox(view.images)
	clearBox(view.notes)
	for _, highlight := range article.Highlights {
		if highlight.TranslationID == nil {
			current := highlight
			view.addAnnotationLabel(current.QuotedText, func() { view.deleteHighlight(current.ID) })
		}
	}
	for _, note := range article.Notes {
		current := note
		view.addAnnotationLabel(current.Markdown, func() { view.deleteNote(current.ID) })
	}
	for _, image := range article.Images {
		current := image
		go func() {
			data, err := view.client.Media(context.Background(), current.URL)
			if err != nil {
				return
			}
			glib.IdleAdd(func() bool {
				if view.selected == nil || view.selected.ID != article.ID {
					return false
				}
				texture, textureError := gdk.NewTextureFromBytes(glib.NewBytes(data))
				if textureError != nil {
					return false
				}
				picture := gtk.NewPictureForPaintable(texture)
				picture.SetContentFit(gtk.ContentFitContain)
				picture.SetCanShrink(true)
				picture.SetSizeRequest(-1, 220)
				view.images.Append(picture)
				return false
			})
		}()
	}
}

func (view *Window) applyHighlights(article api.Article) {
	buffer := view.body.Buffer()
	for index, highlight := range article.Highlights {
		if highlight.TranslationID != nil {
			continue
		}
		if highlight.Detached || highlight.Start < 0 || highlight.End > utf8.RuneCountInString(article.Text) || highlight.End <= highlight.Start {
			continue
		}
		tag := gtk.NewTextTag(fmt.Sprintf("highlight-%d-%d", article.ID, index))
		tag.Object.SetObjectProperty("background", colorFor(highlight.Color))
		buffer.TagTable().Add(tag)
		buffer.ApplyTag(tag, buffer.IterAtOffset(highlight.Start), buffer.IterAtOffset(highlight.End))
	}
}

func (view *Window) applyTranslationHighlights(article api.Article, translationID int, text string) {
	buffer := view.body.Buffer()
	for index, highlight := range article.Highlights {
		if highlight.TranslationID == nil || *highlight.TranslationID != translationID || highlight.Detached || highlight.Start < 0 || highlight.End > utf8.RuneCountInString(text) || highlight.End <= highlight.Start {
			continue
		}
		tag := gtk.NewTextTag(fmt.Sprintf("translation-highlight-%d-%d", article.ID, index))
		tag.Object.SetObjectProperty("background", colorFor(highlight.Color))
		buffer.TagTable().Add(tag)
		buffer.ApplyTag(tag, buffer.IterAtOffset(highlight.Start), buffer.IterAtOffset(highlight.End))
	}
}

func (view *Window) addAnnotationLabel(text string, remove func()) {
	row := gtk.NewBox(gtk.OrientationHorizontal, 8)
	label := gtk.NewLabel(text)
	label.SetXAlign(0)
	label.SetWrap(true)
	row.Append(label)
	button := gtk.NewButtonWithLabel("×")
	button.ConnectClicked(remove)
	row.Append(button)
	view.notes.Append(row)
}

func clearBox(box *gtk.Box) {
	for child := box.FirstChild(); child != nil; child = box.FirstChild() {
		box.Remove(child)
	}
}

func (view *Window) deleteHighlight(id int) {
	if view.selected == nil || view.client == nil {
		return
	}
	articleID := view.selected.ID
	go func() {
		err := view.client.DeleteHighlight(context.Background(), id)
		if err != nil {
			glib.IdleAdd(func() bool { view.showError(err); return false })
			return
		}
		glib.IdleAdd(func() bool { view.openArticle(articleID); return false })
	}()
}

func (view *Window) deleteNote(id int) {
	if view.selected == nil || view.client == nil {
		return
	}
	articleID := view.selected.ID
	go func() {
		err := view.client.DeleteNote(context.Background(), id)
		if err != nil {
			glib.IdleAdd(func() bool { view.showError(err); return false })
			return
		}
		glib.IdleAdd(func() bool { view.openArticle(articleID); return false })
	}()
}

func (view *Window) addTagEditor(group *adw.PreferencesGroup, tag api.Tag) {
	row := gtk.NewBox(gtk.OrientationHorizontal, 8)
	name := preferenceEntry(i18n.Text(view.language, "tag_name"), tag.Name)
	keywords := preferenceEntry(i18n.Text(view.language, "tag_keywords"), strings.Join(tag.Keywords, ", "))
	save := view.button("save")
	save.ConnectClicked(func() {
		go func() {
			_, err := view.client.PatchTag(context.Background(), tag.ID, strings.TrimSpace(name.Text()), splitKeywords(keywords.Text()))
			if err != nil {
				glib.IdleAdd(func() bool { view.showError(err); return false })
				return
			}
			glib.IdleAdd(func() bool { view.refreshTags(); view.notify(i18n.Text(view.language, "tag_saved")); return false })
		}()
	})
	remove := view.button("remove")
	remove.ConnectClicked(func() {
		go func() {
			err := view.client.DeleteTag(context.Background(), tag.ID)
			if err != nil {
				glib.IdleAdd(func() bool { view.showError(err); return false })
				return
			}
			glib.IdleAdd(func() bool {
				group.Remove(row)
				view.refreshTags()
				return false
			})
		}()
	})
	row.Append(name)
	row.Append(keywords)
	row.Append(save)
	row.Append(remove)
	group.Add(row)
}

func splitKeywords(value string) []string {
	parts := strings.Split(value, ",")
	keywords := make([]string, 0, len(parts))
	for _, part := range parts {
		if keyword := strings.TrimSpace(part); keyword != "" {
			keywords = append(keywords, keyword)
		}
	}
	return keywords
}

func (view *Window) toggleSaved() {
	if view.selected == nil {
		return
	}
	view.updateMark("saved", !view.selected.Saved)
}

func (view *Window) toggleFavorite() {
	if view.selected == nil {
		return
	}
	view.updateMark("favorite", !view.selected.Favorite)
}

func (view *Window) updateMark(key string, value bool) {
	if view.selected == nil || view.client == nil {
		return
	}
	id := view.selected.ID
	go func() {
		article, err := view.client.PatchArticle(context.Background(), id, map[string]bool{key: value})
		glib.IdleAdd(func() bool {
			if err != nil {
				view.showError(err)
				return false
			}
			view.selected = &article
			view.renderArticle(article)
			return false
		})
	}()
}

func (view *Window) translate() {
	if view.selected == nil || view.client == nil {
		return
	}
	if view.showTranslation {
		view.showTranslation = false
		view.translation = nil
		view.renderArticle(*view.selected)
		return
	}
	id := view.selected.ID
	go func() {
		settings, err := view.client.Config(context.Background())
		language := nestedString(settings, "translation", "target_language")
		if err == nil {
			var translation api.Translation
			translation, err = view.client.Translate(context.Background(), id, language)
			if err == nil {
				glib.IdleAdd(func() bool {
					if view.selected == nil || view.selected.ID != id {
						return false
					}
					view.showTranslation = true
					view.translation = &translation
					view.title.SetText(translation.Title)
					translatedText := htmlText(translation.HTML)
					view.body.Buffer().SetText(translatedText)
					view.applyTranslationHighlights(*view.selected, translation.ID, translatedText)
					view.translateButton.SetLabel(i18n.Text(view.language, "original"))
					return false
				})
			}
		}
		if err != nil {
			glib.IdleAdd(func() bool { view.showError(err); return false })
		}
	}()
}

func (view *Window) highlightSelection() {
	if view.selected == nil || view.client == nil {
		return
	}
	buffer := view.body.Buffer()
	start, end, ok := buffer.SelectionBounds()
	if !ok {
		view.showError(errors.New("select text before creating a highlight"))
		return
	}
	quoted := buffer.Text(start, end, true)
	startOffset, endOffset := start.Offset(), end.Offset()
	id := view.selected.ID
	var translationID *int
	if view.showTranslation && view.translation != nil {
		value := view.translation.ID
		translationID = &value
	}
	go func() {
		_, err := view.client.CreateHighlight(context.Background(), id, startOffset, endOffset, quoted, translationID)
		if err == nil {
			glib.IdleAdd(func() bool { view.openArticle(id); return false })
			return
		}
		glib.IdleAdd(func() bool { view.showError(err); return false })
	}()
}

func (view *Window) addNote() {
	if view.selected == nil || view.client == nil {
		return
	}
	dialog := gtk.NewDialog()
	dialog.SetTitle(i18n.Text(view.language, "note_prompt"))
	dialog.SetTransientFor(&view.window.Window)
	dialog.SetModal(true)
	entry := gtk.NewEntry()
	entry.SetPlaceholderText(i18n.Text(view.language, "note_prompt"))
	dialog.ContentArea().Append(entry)
	dialog.AddButton(i18n.Text(view.language, "cancel"), int(gtk.ResponseCancel))
	dialog.AddButton(i18n.Text(view.language, "apply"), int(gtk.ResponseAccept))
	id := view.selected.ID
	dialog.ConnectResponse(func(response int) {
		value := strings.TrimSpace(entry.Text())
		dialog.Close()
		if response != int(gtk.ResponseAccept) || value == "" {
			return
		}
		go func() {
			_, err := view.client.CreateNote(context.Background(), id, value)
			if err == nil {
				glib.IdleAdd(func() bool { view.openArticle(id); return false })
				return
			}
			glib.IdleAdd(func() bool { view.showError(err); return false })
		}()
	})
	dialog.Present()
}

func (view *Window) collect() {
	if view.client == nil {
		return
	}
	view.status.SetText(i18n.Text(view.language, "loading"))
	go func() {
		err := view.client.Collect(context.Background())
		glib.IdleAdd(func() bool {
			if err != nil {
				view.showError(err)
				return false
			}
			view.reload()
			return false
		})
	}()
}

func (view *Window) openPreferences() {
	if view.client == nil {
		return
	}
	go func() {
		settings, err := view.client.Config(context.Background())
		sources, sourceError := view.client.Sources(context.Background())
		providers, providerError := view.client.Providers(context.Background())
		tags, tagError := view.client.Tags(context.Background())
		if err == nil {
			err = sourceError
		}
		if err == nil {
			err = providerError
		}
		if err == nil {
			err = tagError
		}
		glib.IdleAdd(func() bool {
			if err != nil {
				view.showError(err)
				return false
			}
			view.showPreferences(settings, sources, providers, tags)
			return false
		})
	}()
}

func (view *Window) showPreferences(settings map[string]any, sources []api.Source, providers []api.Provider, tags []api.Tag) {
	dialog := adw.NewPreferencesDialog()
	dialog.SetTitle(i18n.Text(view.language, "preferences"))
	page := adw.NewPreferencesPage()
	page.SetTitle(i18n.Text(view.language, "preferences"))
	group := adw.NewPreferencesGroup()
	group.SetTitle(i18n.Text(view.language, "reading"))
	translation := nestedMap(settings, "translation")
	ranking := nestedMap(settings, "ranking")
	retention := nestedMap(settings, "retention")
	uiConfig := nestedMap(settings, "ui")
	providerConfigs := nestedMap(settings, "providers")
	providerName := stringValue(translation["provider"])
	providerSettings := nestedMap(providerConfigs, providerName)
	language := preferenceEntry(i18n.Text(view.language, "target_language"), stringValue(translation["target_language"]))
	provider := preferenceEntry(i18n.Text(view.language, "provider"), providerName)
	model := preferenceEntry(i18n.Text(view.language, "model"), stringValue(translation["model"]))
	apiKeyEnvironment := preferenceEntry(i18n.Text(view.language, "api_key_environment"), providerKeyEnvironment(providerName, stringValue(providerSettings["api_key_env"])))
	baseURL := preferenceEntry(i18n.Text(view.language, "provider_base_url"), stringValue(providerSettings["base_url"]))
	provider.ConnectChanged(func() {
		if environment := providerKeyEnvironment(strings.TrimSpace(provider.Text()), ""); environment != "" {
			apiKeyEnvironment.SetText(environment)
		}
	})
	uiLanguage := preferenceEntry(i18n.Text(view.language, "interface_language"), stringValue(uiConfig["language"]))
	retentionDays := preferenceEntry(i18n.Text(view.language, "retention_days"), stringValue(retention["days"]))
	minScore := preferenceEntry(i18n.Text(view.language, "minimum_score"), stringValue(ranking["min_score"]))
	group.Add(language)
	group.Add(provider)
	group.Add(model)
	group.Add(apiKeyEnvironment)
	group.Add(baseURL)
	group.Add(uiLanguage)
	group.Add(retentionDays)
	group.Add(minScore)
	providerStatus := gtk.NewLabel(providerStatusText(providerName, providers))
	providerStatus.SetXAlign(0)
	providerStatus.SetWrap(true)
	group.Add(providerStatus)
	rerank := adw.NewSwitchRow()
	rerank.SetTitle(i18n.Text(view.language, "ai_rerank"))
	rerank.SetSubtitle(i18n.Text(view.language, "ai_rerank_help"))
	rerank.SetActive(boolValue(ranking["ai_rerank"]))
	group.Add(rerank)
	page.Add(group)
	sourceGroup := adw.NewPreferencesGroup()
	sourceGroup.SetTitle(i18n.Text(view.language, "filter_sources"))
	for _, source := range sources {
		current := source
		row := adw.NewSwitchRow()
		row.SetTitle(current.Name)
		row.SetSubtitle(current.Language)
		row.SetActive(current.Enabled)
		row.Object.NotifyProperty("active", func() {
			if row.Active() == current.Enabled {
				return
			}
			enabled := row.Active()
			current.Enabled = enabled
			go func() {
				_, err := view.client.PatchSource(context.Background(), current.ID, enabled)
				glib.IdleAdd(func() bool {
					if err != nil {
						view.showError(err)
					} else {
						view.refreshSources()
						view.reload()
					}
					return false
				})
			}()
		})
		sourceGroup.Add(row)
	}
	newSourceName := preferenceEntry(i18n.Text(view.language, "source_name"), "")
	newSourceURL := preferenceEntry(i18n.Text(view.language, "source_url"), "")
	newSourceLanguage := preferenceEntry(i18n.Text(view.language, "source_language"), "en")
	newSourceCategory := preferenceEntry(i18n.Text(view.language, "source_category"), "news")
	addSource := view.button("add_source")
	addSource.ConnectClicked(func() {
		name := strings.TrimSpace(newSourceName.Text())
		address := strings.TrimSpace(newSourceURL.Text())
		language := strings.TrimSpace(newSourceLanguage.Text())
		category := strings.TrimSpace(newSourceCategory.Text())
		go func() {
			_, err := view.client.CreateSource(context.Background(), name, address, language, category)
			glib.IdleAdd(func() bool {
				if err != nil {
					view.showError(err)
					return false
				}
				dialog.Close()
				view.refreshSources()
				view.reload()
				view.notify(i18n.Text(view.language, "source_saved"))
				return false
			})
		}()
	})
	sourceGroup.Add(newSourceName)
	sourceGroup.Add(newSourceURL)
	sourceGroup.Add(newSourceLanguage)
	sourceGroup.Add(newSourceCategory)
	sourceGroup.Add(addSource)
	page.Add(sourceGroup)
	tagGroup := adw.NewPreferencesGroup()
	tagGroup.SetTitle(i18n.Text(view.language, "tags"))
	for _, tag := range tags {
		view.addTagEditor(tagGroup, tag)
	}
	newTagName := preferenceEntry(i18n.Text(view.language, "tag_name"), "")
	newTagKeywords := preferenceEntry(i18n.Text(view.language, "tag_keywords"), "")
	addTag := view.button("add_tag")
	addTag.ConnectClicked(func() {
		name := strings.TrimSpace(newTagName.Text())
		keywords := splitKeywords(newTagKeywords.Text())
		go func() {
			_, err := view.client.CreateTag(context.Background(), name, keywords)
			if err != nil {
				glib.IdleAdd(func() bool { view.showError(err); return false })
				return
			}
			glib.IdleAdd(func() bool {
				dialog.Close()
				view.refreshTags()
				view.notify(i18n.Text(view.language, "tag_saved"))
				return false
			})
		}()
	})
	tagGroup.Add(newTagName)
	tagGroup.Add(newTagKeywords)
	tagGroup.Add(addTag)
	page.Add(tagGroup)
	dialog.Add(page)
	apply := gtk.NewButtonWithLabel(i18n.Text(view.language, "apply"))
	apply.ConnectClicked(func() {
		days, dayError := strconvValue(retentionDays.Text())
		threshold, thresholdError := strconvValue(minScore.Text())
		if dayError != nil || thresholdError != nil {
			view.showError(errors.New("retention and minimum score must be integers"))
			return
		}
		changes := map[string]any{
			"translation": map[string]any{
				"target_language": strings.TrimSpace(language.Text()),
				"provider":        strings.TrimSpace(provider.Text()),
				"model":           strings.TrimSpace(model.Text()),
			},
			"retention": map[string]any{"days": days},
			"ranking":   map[string]any{"min_score": threshold, "ai_rerank": rerank.Active()},
			"ui":        map[string]any{"language": strings.TrimSpace(uiLanguage.Text())},
		}
		providerConfig := map[string]any{"api_key_env": strings.TrimSpace(apiKeyEnvironment.Text())}
		if strings.TrimSpace(baseURL.Text()) != "" {
			providerConfig["base_url"] = strings.TrimSpace(baseURL.Text())
		}
		if strings.TrimSpace(provider.Text()) != "" {
			changes["providers"] = map[string]any{strings.TrimSpace(provider.Text()): providerConfig}
		}
		go func() {
			err := view.client.PatchConfig(context.Background(), changes)
			if err != nil {
				glib.IdleAdd(func() bool { view.showError(err); return false })
				return
			}
			glib.IdleAdd(func() bool {
				dialog.Close()
				view.language = normalizeLanguage(uiLanguage.Text())
				view.refreshLanguageLabels()
				view.notify(i18n.Text(view.language, "preferences_saved"))
				return false
			})
		}()
	})
	group.Add(apply)
	dialog.Present(&view.window.Window)
}

func (view *Window) watchEvents() {
	if view.client == nil {
		return
	}
	go func() {
		for {
			ctx, cancel := context.WithTimeout(context.Background(), 30*time.Minute)
			events := make(chan string, 4)
			finished := make(chan error, 1)
			go func() { finished <- view.client.Events(ctx, events) }()
			connected := false
		waitForEvents:
			for {
				select {
				case event := <-events:
					if event == "" {
						if !connected {
							connected = true
							glib.IdleAdd(func() bool {
								view.refreshSources()
								view.reload()
								return false
							})
						}
						continue
					}
					if event == "collection.finished" {
						glib.IdleAdd(func() bool {
							view.refreshSources()
							view.reload()
							return false
						})
					}
				case err := <-finished:
					cancel()
					if err != nil {
						glib.IdleAdd(func() bool {
							view.status.SetText(i18n.Text(view.language, "reconnecting"))
							return false
						})
					}
					break waitForEvents
				case <-ctx.Done():
					cancel()
					break waitForEvents
				}
			}
			time.Sleep(time.Second)
		}
	}()
}

func (view *Window) attachShortcuts() {
	controller := gtk.NewShortcutController()
	controller.SetScope(gtk.ShortcutScopeGlobal)
	shortcuts := []struct {
		key uint
		fn  func()
	}{
		{gdk.KEY_j, func() { view.moveSelection(1) }},
		{gdk.KEY_k, func() { view.moveSelection(-1) }},
		{gdk.KEY_s, view.toggleSaved},
		{gdk.KEY_f, view.toggleFavorite},
		{gdk.KEY_h, view.highlightSelection},
		{gdk.KEY_n, view.addNote},
		{gdk.KEY_t, view.translate},
	}
	for _, item := range shortcuts {
		callback := item.fn
		trigger := gtk.NewKeyvalTrigger(item.key, gdk.ModifierType(0))
		action := gtk.NewCallbackAction(func(widget gtk.Widgetter, args *glib.Variant) bool {
			callback()
			return true
		})
		controller.AddShortcut(gtk.NewShortcut(trigger, action))
	}
	view.window.AddController(controller)
}

func (view *Window) moveSelection(delta int) {
	if len(view.articles) == 0 {
		return
	}
	current := -1
	if view.selected != nil {
		for index, article := range view.articles {
			if article.ID == view.selected.ID {
				current = index
				break
			}
		}
	}
	next := current + delta
	if next < 0 {
		next = 0
	}
	if next >= len(view.articles) {
		next = len(view.articles) - 1
	}
	view.openArticle(view.articles[next].ID)
}

func (view *Window) showError(err error) {
	view.status.SetText(err.Error())
	view.notify(err.Error())
}

func (view *Window) button(key string) *gtk.Button {
	button := gtk.NewButtonWithLabel(i18n.Text(view.language, key))
	view.buttonLabels[button] = key
	return button
}

func (view *Window) refreshLanguage() {
	go func() {
		settings, err := view.client.Config(context.Background())
		if err != nil {
			return
		}
		language := normalizeLanguage(nestedString(settings, "ui", "language"))
		glib.IdleAdd(func() bool {
			view.language = language
			view.refreshLanguageLabels()
			return false
		})
	}()
}

func (view *Window) refreshLanguageLabels() {
	for button, key := range view.buttonLabels {
		button.SetLabel(i18n.Text(view.language, key))
	}
	view.search.SetPlaceholderText(i18n.Text(view.language, "search"))
	for label, key := range view.sectionLabels {
		label.SetText(i18n.Text(view.language, key))
	}
	if view.selected == nil {
		view.title.SetText(i18n.Text(view.language, "empty"))
	}
	if view.selected != nil {
		if view.selected.Saved {
			view.saveButton.SetLabel(i18n.Text(view.language, "saved"))
		}
		if view.selected.Favorite {
			view.favoriteButton.SetLabel("♥")
		}
		if view.showTranslation {
			view.translateButton.SetLabel(i18n.Text(view.language, "original"))
		}
	}
}

func (view *Window) sectionLabel(key string) *gtk.Label {
	label := gtk.NewLabel(i18n.Text(view.language, key))
	label.SetXAlign(0)
	label.SetMarginTop(10)
	view.sectionLabels[label] = key
	return label
}

func (view *Window) filterLabel(name string) string {
	key := strings.ToLower(name)
	translated := i18n.Text(view.language, key)
	if translated != key {
		return translated
	}
	return name
}

func normalizeLanguage(language string) string {
	if strings.EqualFold(language, "pt-br") || strings.HasPrefix(strings.ToLower(language), "pt_br") || language == "system" {
		return localeLanguage()
	}
	return "en"
}

func providerKeyEnvironment(provider, configured string) string {
	if configured != "" {
		return configured
	}
	environments := map[string]string{
		"openrouter":  "OPENROUTER_API_KEY",
		"huggingface": "HF_TOKEN",
		"openai":      "OPENAI_API_KEY",
		"anthropic":   "ANTHROPIC_API_KEY",
		"google":      "GEMINI_API_KEY",
	}
	return environments[strings.ToLower(provider)]
}

func providerStatusText(name string, providers []api.Provider) string {
	for _, provider := range providers {
		if provider.Name != name {
			continue
		}
		if provider.KeyPresent {
			return "Provider key detected in the environment."
		}
		if provider.APIKeyEnv != "" {
			return "Set " + provider.APIKeyEnv + " in .env to enable this provider."
		}
		return "Set an API key environment variable for this provider."
	}
	return "Choose a provider and model."
}

func localeLanguage() string {
	if strings.HasPrefix(strings.ToLower(os.Getenv("LANG")), "pt_br") {
		return "pt-BR"
	}
	return "en"
}

func (view *Window) notify(message string) {
	view.root.AddToast(adw.NewToast(message))
}

func sectionLabel(text string) *gtk.Label {
	label := gtk.NewLabel(text)
	label.SetXAlign(0)
	label.SetMarginTop(10)
	return label
}

func preferenceEntry(title, value string) *adw.EntryRow {
	row := adw.NewEntryRow()
	row.SetTitle(title)
	row.SetText(value)
	return row
}

func nestedMap(values map[string]any, key string) map[string]any {
	result, _ := values[key].(map[string]any)
	if result == nil {
		return map[string]any{}
	}
	return result
}

func nestedString(values map[string]any, keys ...string) string {
	current := any(values)
	for _, key := range keys {
		mapping, ok := current.(map[string]any)
		if !ok {
			return ""
		}
		current = mapping[key]
	}
	return stringValue(current)
}

func stringValue(value any) string {
	if value == nil {
		return ""
	}
	return fmt.Sprint(value)
}

func boolValue(value any) bool {
	result, _ := value.(bool)
	return result
}

func strconvValue(value string) (int, error) {
	return strconv.Atoi(strings.TrimSpace(value))
}

func htmlText(value string) string {
	text := tagPattern.ReplaceAllString(value, "\n\n")
	return html.UnescapeString(strings.TrimSpace(text))
}

func colorFor(value string) string {
	colors := map[string]string{
		"yellow": "#f6e5a8", "green": "#cde8c8", "blue": "#c8e2f4",
		"red": "#f0c9c9", "purple": "#dfd0ed", "gray": "#d8d8d8",
	}
	if color, ok := colors[value]; ok {
		return color
	}
	return colors["yellow"]
}
