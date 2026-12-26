import { type CollectionEntry, getCollection } from "astro:content";
import type { Locale } from "../i18n";

export const firstPage = "installation";

export async function pages(locale: Locale): Promise<CollectionEntry<"docs">[]> {
  const entries = await getCollection("docs", (entry) => entry.id.startsWith(`${locale}/`));
  return entries.sort((left, right) => left.data.order - right.data.order);
}

export function slug(entry: CollectionEntry<"docs">): string {
  return entry.id.slice(entry.id.indexOf("/") + 1);
}

export function docPath(name: string): string {
  return name === firstPage ? "/docs/" : `/docs/${name}/`;
}

export async function docPaths(locale: Locale) {
  return (await pages(locale)).map((entry) => ({
    params: { slug: slug(entry) === firstPage ? undefined : slug(entry) },
    props: { entry },
  }));
}
