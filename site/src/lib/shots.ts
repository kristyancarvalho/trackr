import type { ImageMetadata } from "astro";
import code from "../assets/shots/code.png";
import notes from "../assets/shots/notes.png";
import preferences from "../assets/shots/preferences.png";
import profiles from "../assets/shots/profiles.png";
import reader from "../assets/shots/reader.png";
import server from "../assets/shots/server.png";
import summary from "../assets/shots/summary.png";
import translation from "../assets/shots/translation.png";
import type { Locale } from "../i18n";

export interface Shot {
  image: ImageMetadata;
  caption: Record<Locale, string>;
}

export const shots: Shot[] = [
  {
    image: reader,
    caption: {
      en: "Sources, article list and reader, with images where the page had them.",
      pt: "Fontes, lista de artigos e leitor, com as imagens onde a página as colocou.",
    },
  },
  {
    image: profiles,
    caption: {
      en: "One profile for each subject, with its own sources and tags.",
      pt: "Um perfil para cada assunto, com suas próprias fontes e etiquetas.",
    },
  },
  {
    image: notes,
    caption: {
      en: "Highlights and notes in the side panel, next to the text they belong to.",
      pt: "Destaques e notas no painel lateral, ao lado do texto a que pertencem.",
    },
  },
  {
    image: code,
    caption: {
      en: "Code blocks keep their lines and are highlighted by language.",
      pt: "Blocos de código mantêm as linhas e são coloridos por linguagem.",
    },
  },
  {
    image: summary,
    caption: { en: "A TL;DR above the article, on demand.", pt: "Um TL;DR acima do artigo, quando você pedir." },
  },
  {
    image: translation,
    caption: {
      en: "Translated articles are saved, and the original is one click away.",
      pt: "Traduções ficam salvas, e o original está a um clique.",
    },
  },
  {
    image: preferences,
    caption: { en: "Bring your own AI provider and key.", pt: "Use seu próprio provedor e chave de IA." },
  },
  {
    image: server,
    caption: { en: "A local or a remote server, your choice.", pt: "Servidor local ou remoto, você escolhe." },
  },
];
