# Sources

The default catalog is versioned in `config/default-sources.toml` and seeded into SQLite at startup. It is followed by the Technology [profile](profiles.md), and its feeds can be added to any other. Add your own feeds in `config/trackr.toml` or through the desktop source preferences.

## Relevance

News in any language is accepted when it is relevant. The score combines the weight of the source, matching tags and keywords, how many sources report the same story and how recent it is. If you configure an AI provider, it can refine the score.

## Default catalog

67 feeds in 12 languages, all responding with valid entries on 2026-12-24. You can disable any of them and add your own RSS or Atom feeds.

### News

| Source | Language | Feed |
|---|---|---|
| AbcLinuxu | cs | <https://www.abclinuxu.cz/auto/abc.rss> |
| GNU/Linux.ch | de | <https://gnulinux.ch/rss.xml> |
| Golem | de | <https://rss.golem.de/rss.php?ms=open-source&feed=RSS2.0> |
| LinuxNews.de | de | <https://linuxnews.de/feed/> |
| 9to5Linux | en | <https://9to5linux.com/feed/atom> |
| DistroWatch | en | <https://distrowatch.com/news/dww.xml> |
| FOSS Force | en | <https://fossforce.com/feed/> |
| GamingOnLinux | en | <https://www.gamingonlinux.com/article_rss.php> |
| Hackaday Linux | en | <https://hackaday.com/category/linux-hacks/feed/> |
| It's FOSS News | en | <https://news.itsfoss.com/feed/> |
| LWN.net | en | <https://lwn.net/headlines/rss> |
| Linux Today | en | <https://www.linuxtoday.com/feed/> |
| Linuxiac | en | <https://linuxiac.com/feed/> |
| OMG! Ubuntu | en | <https://www.omgubuntu.co.uk/feed> |
| Phoronix | en | <https://www.phoronix.com/rss.php> |
| The New Stack | en | <https://thenewstack.io/feed/> |
| The Register Software | en | <https://www.theregister.com/software/headlines.atom> |
| Linux Adictos | es | <https://www.linuxadictos.com/feed> |
| desdelinux | es | <https://blog.desdelinux.net/feed/> |
| Framablog | fr | <https://framablog.org/feed/> |
| LinuxFr | fr | <https://linuxfr.org/news.atom> |
| MiamammausaLinux | it | <https://www.miamammausalinux.org/feed/> |
| gihyo | ja | <https://gihyo.jp/feed/atom> |
| GeekNews | ko | <https://news.hada.io/rss/news> |
| OSWorld | pl | <https://osworld.pl/feed/> |
| Blog do Edivaldo | pt | <https://www.edivaldobrito.com.br/feed/> |
| Diolinux | pt | <https://diolinux.com.br/feed> |
| Pplware | pt | <https://pplware.sapo.pt/feed/> |
| SempreUpdate | pt | <https://sempreupdate.com.br/feed/> |
| Linux.org.ru | ru | <https://www.linux.org.ru/section-rss.jsp?section=1> |
| OpenNET | ru | <https://www.opennet.ru/opennews/opennews_all_utf.rss> |
| Solidot | zh | <https://www.solidot.org/index.rss> |

### Kernel

| Source | Language | Feed |
|---|---|---|
| Collabora | en | <https://www.collabora.com/feed> |
| Kernel Planet | en | <https://planet.kernel.org/rss20.xml> |
| Kernel.org releases | en | <https://www.kernel.org/feeds/kdist.xml> |

### Distributions

| Source | Language | Feed |
|---|---|---|
| Arch Linux | en | <https://archlinux.org/feeds/news/> |
| Bits from Debian | en | <https://bits.debian.org/feeds/atom.xml> |
| Debian Micronews | en | <https://micronews.debian.org/feeds/atom.xml> |
| Debian News | en | <https://www.debian.org/News/news> |
| Fedora Magazine | en | <https://fedoramagazine.org/feed/> |
| FreeBSD | en | <https://www.freebsd.org/news/feed.xml> |
| Gentoo | en | <https://www.gentoo.org/feeds/news.xml> |
| Linux Mint | en | <https://blog.linuxmint.com/?feed=rss2> |
| NixOS | en | <https://nixos.org/blog/announcements-rss.xml> |
| OpenBSD Journal | en | <https://undeadly.org/cgi?action=rss> |
| Red Hat Blog | en | <https://www.redhat.com/en/rss/blog> |
| Ubuntu Blog | en | <https://ubuntu.com/blog/feed> |
| openSUSE | en | <https://news.opensuse.org/feed.xml> |

### Desktop

| Source | Language | Feed |
|---|---|---|
| KDE Blogs | en | <https://blogs.kde.org/index.xml> |
| Planet GNOME | en | <https://planet.gnome.org/rss20.xml> |
| Planet KDE | en | <https://planet.kde.org/global/atom.xml> |
| This Week in GNOME | en | <https://thisweek.gnome.org/index.xml> |

### Foundations

| Source | Language | Feed |
|---|---|---|
| Apache | en | <https://news.apache.org/feed> |
| CNCF | en | <https://www.cncf.io/feed/> |
| FSF | en | <https://www.fsf.org/static/fsforg/rss/news.xml> |
| Linux Foundation | en | <https://www.linuxfoundation.org/blog/rss.xml> |
| Mozilla Hacks | en | <https://hacks.mozilla.org/feed/> |
| OSI | en | <https://opensource.org/blog/feed> |
| SFC | en | <https://sfconservancy.org/feeds/news/> |

### Projects

| Source | Language | Feed |
|---|---|---|
| Docker | en | <https://www.docker.com/blog/feed/> |
| GitHub Open Source | en | <https://github.blog/open-source/feed/> |
| Go Blog | en | <https://go.dev/blog/feed.atom> |
| Kubernetes | en | <https://kubernetes.io/feed.xml> |
| Python Insider | en | <https://blog.python.org/rss.xml> |
| Rust Blog | en | <https://blog.rust-lang.org/feed.xml> |

### Security

| Source | Language | Feed |
|---|---|---|
| Debian Security | en | <https://www.debian.org/security/dsa> |
| Ubuntu Security Notices | en | <https://ubuntu.com/security/notices/rss.xml> |
