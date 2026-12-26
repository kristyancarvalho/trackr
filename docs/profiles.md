# Profiles

A profile is a subject you follow. It has its own sources and tags, so news about one subject does not mix with another. trackr starts with a Technology profile that follows the default catalog, mostly about Linux and open source. The app shows its name in your language until you rename it.

## In the app

- Switch profiles at the top of the sidebar. Each computer remembers the one it was reading.
- Create, rename and delete them under Preferences, Profiles. The last profile cannot be deleted.
- Under Preferences, Sources, turn feeds on or off for the open profile, add one by address or import an OPML file.
- Under Preferences, Tags, edit the tags of the open profile.

Collection and notifications cover every profile. A source can be in several, and an article you read or save is read or saved in all of them. A source that no profile follows is not collected.

Deleting a profile removes its tags. Saved and annotated articles are kept and show up in every profile.

## OPML

Most readers export their subscriptions as an OPML file. Importing one adds its feeds to the open profile: folders become the source category, and feeds you already have are reused. Files up to 1 MB are accepted, with up to 500 feeds. Document type and entity declarations are refused.

## In the configuration file

```toml
[[profiles]]
id = "technology"
name = "Technology"
catalog = true
sources = ["My blog"]
without = ["Phoronix"]

[[profiles.tags]]
name = "kernel"
keywords = ["linux kernel"]

[[profiles]]
id = "science"
name = "Science"
sources = ["Space feed"]

[[sources]]
name = "My blog"
url = "https://example.org/feed.xml"

[[sources]]
name = "Space feed"
url = "https://space.example/rss"
```

| Key | Effect |
|---|---|
| `id` | Fixed identifier: lowercase letters, digits and hyphens |
| `name` | Name shown in the app |
| `catalog` | Follow the default catalog |
| `sources` | Names of other sources to follow |
| `without` | Catalog sources left out of this profile |
| `tags` | Tags of this profile |

A file written before 0.4.0 is turned into the Technology profile when the server starts, and the original is kept as `trackr.toml.bak`.
