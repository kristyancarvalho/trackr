from __future__ import annotations

import html
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
)
SKIPPED_TAGS = frozenset({"script", "style", "noscript", "template"})
INLINE_PARENTS = frozenset({"p", "li", "a", "em", "i", "strong", "b", "h1", "h2", "h3", "h4"})
LAZY_SOURCES = ("data-src", "data-lazy-src", "data-original")
LANGUAGE_PATTERN = re.compile(
    r"(?:^|\s)(?:language-|lang-|highlight-source-|highlight-text-|brush:\s*)([A-Za-z0-9+#-]+)"
)
LANGUAGE_NAME = re.compile(r"[A-Za-z0-9+#-]{1,24}")
SENTENCE_CONTINUATION = re.compile(r"^\s*(?:[a-zà-ÿ,.;:)\]]|[-–—]\s)")
SENTENCE_END = (".", "!", "?", ":", "…")
LARGEST_USEFUL_WIDTH = 1600
TRACKER_SIZE = 32


@dataclass
class Node:
    tag: str
    attributes: dict[str, str] = field(default_factory=dict)
    children: list[Node | str] = field(default_factory=list)

    def elements(self) -> Iterator[Node]:
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.elements()

    def text(self) -> str:
        if self.tag == "br":
            return "\n"
        return "".join(child if isinstance(child, str) else child.text() for child in self.children)


class TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("")
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, {name: value or "" for name, value in attrs})
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, {name: value or "" for name, value in attrs})
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def parse_tree(markup: str) -> Node:
    builder = TreeBuilder()
    builder.feed(markup)
    builder.close()
    return builder.root


def normalize_content(
    markup: str, base_url: str = "", languages: Mapping[str, str] | None = None
) -> str:
    root = parse_tree(markup)
    return "".join(render_children(root, base_url, languages or {}, ()))


def code_languages(page: str) -> dict[str, str]:
    found: dict[str, str] = {}

    def visit(node: Node, inherited: str) -> None:
        language = node_language(node) or inherited
        if node.tag == "pre":
            language = block_language(node) or language
            if language:
                found[code_key(node.text())] = language
            return
        for child in node.children:
            if isinstance(child, Node):
                visit(child, language)

    visit(parse_tree(page), "")
    return found


def code_key(code: str) -> str:
    return "".join(code.split())


def node_language(node: Node) -> str:
    match = LANGUAGE_PATTERN.search(node.attributes.get("class", ""))
    if match:
        return match.group(1).lower()
    for name in ("data-lang", "data-language", "lang"):
        value = node.attributes.get(name, "")
        if node.tag in {"pre", "code"} and LANGUAGE_NAME.fullmatch(value):
            return value.lower()
    return ""


def block_language(node: Node) -> str:
    for candidate in (node, *node.elements()):
        language = node_language(candidate)
        if language:
            return language
    return ""


def render_children(
    node: Node, base_url: str, languages: Mapping[str, str], ancestors: tuple[Node, ...]
) -> Iterator[str]:
    chain = (*ancestors, node)
    for index, child in enumerate(node.children):
        if isinstance(child, str):
            yield html.escape(child, quote=False)
        elif child.tag in SKIPPED_TAGS:
            continue
        elif child.tag == "pre":
            yield render_code(child, node, index, languages, chain)
        elif child.tag in {"img", "graphic"}:
            yield render_image(child, base_url)
        else:
            yield from render_element(child, base_url, languages, chain)


def render_element(
    node: Node, base_url: str, languages: Mapping[str, str], ancestors: tuple[Node, ...]
) -> Iterator[str]:
    attributes = "".join(
        f' {name}="{html.escape(value)}"'
        for name, value in node.attributes.items()
        if name in {"href", "title", "class"}
    )
    yield f"<{node.tag}{attributes}>"
    if node.tag not in VOID_TAGS:
        yield from render_children(node, base_url, languages, ancestors)
        yield f"</{node.tag}>"


def render_code(
    node: Node,
    parent: Node,
    index: int,
    languages: Mapping[str, str],
    ancestors: tuple[Node, ...],
) -> str:
    code = node.text().replace("\r\n", "\n").replace("\xa0", " ").strip("\n")
    if not code.strip():
        return ""
    nested = any(isinstance(child, Node) and child.tag == "pre" for child in node.children)
    if "\n" not in code and not nested and is_inline(parent, index, ancestors):
        return f"<code>{html.escape(code, quote=False)}</code>"
    language = block_language(node)
    for ancestor in reversed(ancestors[-3:]):
        language = language or node_language(ancestor)
    language = language or languages.get(code_key(code), "")
    attribute = f' class="language-{html.escape(language)}"' if language else ""
    return f"<pre><code{attribute}>{html.escape(code, quote=False)}</code></pre>"


def is_inline(parent: Node, index: int, ancestors: tuple[Node, ...]) -> bool:
    if any(ancestor.tag in INLINE_PARENTS for ancestor in ancestors):
        return True
    after = neighbour_text(parent, index + 1)
    if SENTENCE_CONTINUATION.match(after):
        return True
    before = neighbour_text(parent, index - 1).rstrip()
    return bool(before) and not before.endswith(SENTENCE_END) and isinstance(
        parent.children[index - 1], str
    )


def neighbour_text(parent: Node, index: int) -> str:
    if not 0 <= index < len(parent.children):
        return ""
    child = parent.children[index]
    return child if isinstance(child, str) else ""


def render_image(node: Node, base_url: str) -> str:
    if is_tracker(node):
        return ""
    source = image_source(node)
    if not source:
        return ""
    address = urljoin(base_url, source)
    if urlsplit(address).scheme not in {"http", "https"}:
        return ""
    alternative = html.escape(node.attributes.get("alt", ""))
    return f'<img src="{html.escape(address)}" alt="{alternative}">'


def is_tracker(node: Node) -> bool:
    for name in ("width", "height"):
        value = node.attributes.get(name, "").removesuffix("px")
        if value.isdigit() and int(value) <= TRACKER_SIZE:
            return True
    return False


def image_source(node: Node) -> str:
    for name in LAZY_SOURCES:
        value = node.attributes.get(name, "").strip()
        if value and not value.startswith("data:"):
            return value
    source = node.attributes.get("src", "").strip()
    if source and not source.startswith("data:"):
        return source
    return largest_candidate(
        node.attributes.get("data-srcset") or node.attributes.get("srcset", "")
    )


def largest_candidate(source_set: str) -> str:
    best, best_width = "", 0
    for candidate in source_set.split(", "):
        parts = candidate.strip().split()
        if not parts or parts[0].startswith("data:"):
            continue
        descriptor = parts[1] if len(parts) > 1 else ""
        width = int(descriptor[:-1]) if descriptor[:-1].isdigit() else 1
        if not best or best_width < width <= LARGEST_USEFUL_WIDTH:
            best, best_width = parts[0], width
    return best
