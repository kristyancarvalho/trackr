# Data and retention

> Status: planned. Nothing described here is implemented yet.

## Retention

| Article | Kept |
|---|---|
| Regular | 7 days from the day it was collected |
| Saved or favorite | Until you remove the mark |
| With highlights or notes | Until you delete them |

New articles accumulate with the ones still inside the window. When an article expires, its text, translations and images are deleted. A hash of its address remains, so the same article is not collected again.

## Highlights and notes

A highlight stores its position and the quoted text, separately for the original and each translation. A note can be attached to an article or to a highlight.

## Images

Images are downloaded by the backend and served locally, so reading an article does not contact the source.

## Backup

Everything lives in the database, the image directory and your two configuration files.
