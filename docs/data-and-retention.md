# Data and retention

## Retention

| Article | Kept |
|---|---|
| Regular | 7 days from the day it was collected |
| Saved | Until you remove the mark |
| With highlights or notes | Until you delete them |

Purged URL hashes are kept for 90 days.

New articles accumulate with the ones still inside the window. When an article expires, its text, translations and images are deleted. A hash of its address remains, so the same article is not collected again.

On the first collection from a source, items published more than 7 days ago are skipped. Later collections skip items older than 90 days, so a feed that republishes its archive does not bring expired articles back.

When a feed carries only a short excerpt, trackr downloads the article page to extract the full text. If the extracted text does not match the excerpt, for example because the extractor picked up reader comments, the excerpt is kept.

## History

Opening an article adds it to History, newest first. History only lists articles still on the computer, so retention applies to it too: save an article to keep it.

## Profiles

Saved, annotated and history entries appear in the profiles that follow their source. If no profile follows it any more, because the source or the profile was deleted, they appear in every profile.

## Highlights and notes

A highlight stores its position and the quoted text, separately for the original and each translation. A note can be attached to an article or to a highlight.

## Images

Images are downloaded by the backend and served locally, so reading an article does not contact the source. The reader places them inside the text, where the page had them.

## Rebuilding article content

Articles keep the content they were collected with. After an upgrade that reads pages better, `trackr-server reprocess` (or `make reprocess` with Docker) downloads each page again and replaces the text, images and code. Articles with highlights or translations are left alone, and so is any article whose page fails or comes back much shorter. It takes a while on a large library and can run while the server is up.

## Backup

`make backup` writes a compressed archive to `backups/` with a consistent copy of the database and the image cache. It does not include `config/trackr.toml` or `.env`; copy those yourself. The archive is written by the container user, readable by you through your group.
