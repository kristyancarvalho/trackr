package i18n

var messages = map[string]map[string]string{
	"en": {
		"new": "New", "saved": "Saved", "favorites": "Favorites", "annotated": "Annotated",
		"sources": "Sources", "tags": "Tags", "languages": "Languages", "search": "Search articles",
		"collect": "Collect now", "preferences": "Preferences", "save": "Save", "favorite": "Favorite",
		"translate": "Translate", "highlight": "Highlight selection", "note": "Add note",
		"original": "Original", "loading": "Loading articles…", "empty": "Choose an article to read.",
		"backend_error": "Cannot reach the backend. Start it with: make up", "save_error": "Could not save the change.",
		"language": "Target language", "provider": "Provider", "model": "Model", "apply": "Apply",
		"filter_sources": "Followed sources", "all": "All articles", "note_prompt": "Write a note",
		"cancel": "Cancel", "reading": "Reading", "target_language": "Target language",
		"interface_language": "Interface language", "retention_days": "Retention days",
		"minimum_score": "Minimum score", "ai_rerank": "AI re-ranking",
		"ai_rerank_help":      "Use the selected provider on new articles. Daily limit: 100.",
		"preferences_saved":   "Preferences saved",
		"api_key_environment": "API key environment variable", "provider_base_url": "Provider base URL",
		"tag_name": "Tag name", "tag_keywords": "Keywords, separated by commas", "add_tag": "Add tag",
		"remove": "Remove", "tag_saved": "Tag saved",
		"source_name": "Source name", "source_url": "Feed URL", "source_language": "Language",
		"source_category": "Category", "add_source": "Add source", "source_saved": "Source added",
		"reconnecting": "Backend unavailable. Reconnecting…",
		"saved_mark":   "Saved",
		"load_more":    "Load more", "back": "Back", "filters": "Filters",
		"select_text":     "Select text before creating a highlight",
		"integer_fields":  "Retention and minimum score must be integers",
		"key_detected":    "Provider key detected in the environment.",
		"key_missing":     "Set this variable in .env to enable the provider:",
		"choose_provider": "Choose a provider and model.",
	},
	"pt-BR": {
		"new": "Novas", "saved": "Salvas", "favorites": "Favoritas", "annotated": "Anotadas",
		"sources": "Fontes", "tags": "Etiquetas", "languages": "Idiomas", "search": "Buscar artigos",
		"collect": "Coletar agora", "preferences": "Preferências", "save": "Salvar", "favorite": "Favoritar",
		"translate": "Traduzir", "highlight": "Destacar seleção", "note": "Adicionar nota",
		"original": "Original", "loading": "Carregando artigos…", "empty": "Escolha um artigo para ler.",
		"backend_error": "Não foi possível acessar o backend. Inicie com: make up", "save_error": "Não foi possível salvar a alteração.",
		"language": "Idioma de destino", "provider": "Provedor", "model": "Modelo", "apply": "Aplicar",
		"filter_sources": "Fontes seguidas", "all": "Todos os artigos", "note_prompt": "Escreva uma nota",
		"cancel": "Cancelar", "reading": "Leitura", "target_language": "Idioma de destino",
		"interface_language": "Idioma da interface", "retention_days": "Dias de retenção",
		"minimum_score": "Pontuação mínima", "ai_rerank": "Reclassificação por IA",
		"ai_rerank_help":      "Usa o provedor selecionado para novos artigos. Limite diário: 100.",
		"preferences_saved":   "Preferências salvas",
		"api_key_environment": "Variável de ambiente da chave API", "provider_base_url": "URL base do provedor",
		"tag_name": "Nome da etiqueta", "tag_keywords": "Palavras-chave separadas por vírgulas", "add_tag": "Adicionar etiqueta",
		"remove": "Remover", "tag_saved": "Etiqueta salva",
		"source_name": "Nome da fonte", "source_url": "URL do feed", "source_language": "Idioma",
		"source_category": "Categoria", "add_source": "Adicionar fonte", "source_saved": "Fonte adicionada",
		"reconnecting": "Backend indisponível. Reconectando…",
		"saved_mark":   "Salva",
		"load_more":    "Carregar mais", "back": "Voltar", "filters": "Filtros",
		"select_text":     "Selecione um texto antes de destacar",
		"integer_fields":  "Retenção e pontuação mínima devem ser números inteiros",
		"key_detected":    "Chave do provedor detectada no ambiente.",
		"key_missing":     "Defina esta variável no .env para habilitar o provedor:",
		"choose_provider": "Escolha um provedor e um modelo.",
	},
}

func Text(language, key string) string {
	selected := messages[language]
	if selected == nil {
		selected = messages["en"]
	}
	if value, ok := selected[key]; ok {
		return value
	}
	return key
}
