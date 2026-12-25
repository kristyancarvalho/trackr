from __future__ import annotations

import re
from functools import lru_cache

from pygments.lexer import Lexer
from pygments.lexers import get_lexer_by_name
from pygments.token import Comment, Keyword, Name, Number, Operator, String, _TokenType
from pygments.util import ClassNotFound

MAXIMUM_CHARACTERS = 20_000
SHELL_COMMANDS = frozenset(
    "apt apt-get apt-cache awk bash brew cargo cat cd chmod chown cp curl dnf docker dpkg echo "
    "export flatpak git grep journalctl ln ls make mkdir mount mv nano npm pacman paru pip "
    "podman rm rpm sed snap ssh sudo systemctl tar touch uname vim wget yay yum zypper".split()
)
KINDS: tuple[tuple[_TokenType, str], ...] = (
    (Comment, "comment"),
    (String, "string"),
    (Number, "number"),
    (Keyword, "keyword"),
    (Operator.Word, "keyword"),
    (Name.Builtin, "name"),
    (Name.Function, "name"),
    (Name.Class, "name"),
    (Name.Decorator, "name"),
    (Name.Tag, "keyword"),
    (Name.Attribute, "name"),
    (Name.Variable, "name"),
)
ALIASES = {"shell": "bash", "sh": "bash", "console": "bash", "terminal": "bash", "zsh": "bash"}
PLAIN = frozenset({"text", "plain", "plaintext", "none", "output"})
PROMPT = re.compile(r"^\s*\$\s")
PROMPTED_COMMAND = re.compile(r"^[ \t]*\$[ \t]+(?:sudo[ \t]+)?([A-Za-z][\w.+-]*)", re.MULTILINE)
PLAIN_COMMAND = re.compile(r"^[ \t]*(?:sudo[ \t]+)?([A-Za-z][\w.+-]*)(?=\s|$)", re.MULTILINE)


def looks_like_shell(code: str) -> bool:
    lines = [line.strip() for line in code.splitlines()]
    commands = [line for line in lines if line and not line.startswith("#")]
    return bool(commands) and all(
        PROMPT.match(line) or line.split()[0] in SHELL_COMMANDS for line in commands
    )


@lru_cache(maxsize=64)
def lexer_for(language: str) -> Lexer | None:
    try:
        return get_lexer_by_name(ALIASES.get(language, language), stripnl=False, ensurenl=False)
    except ClassNotFound:
        return None


def token_kind(token: _TokenType) -> str | None:
    return next((kind for family, kind in KINDS if token in family), None)


def highlight(code: str, language: str | None) -> list[tuple[int, int, str]]:
    name = (language or "").lower()
    prompted = code.lstrip().startswith("$ ")
    if (not name or name in PLAIN and prompted) and looks_like_shell(code):
        name = "bash"
    if not name or name in PLAIN or len(code) > MAXIMUM_CHARACTERS:
        return []
    lexer = lexer_for(name)
    if lexer is None:
        return []
    spans: list[tuple[int, int, str]] = []
    for start, token, value in lexer.get_tokens_unprocessed(f"{code}\n"):
        kind = token_kind(token)
        if kind is None or not value.strip():
            continue
        end = min(start + len(value), len(code))
        if spans and spans[-1][1] == start and spans[-1][2] == kind:
            spans[-1] = (spans[-1][0], end, kind)
        else:
            spans.append((start, end, kind))
    if name == "bash" or name in ALIASES:
        spans = with_commands(code, spans)
    return spans


def with_commands(code: str, spans: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    prompted = any(PROMPT.match(line) for line in code.splitlines())
    pattern = PROMPTED_COMMAND if prompted else PLAIN_COMMAND
    added = [
        (match.start(1), match.end(1), "name")
        for match in pattern.finditer(code)
        if not code[: match.start()].rstrip("\n").endswith("\\")
        and not any(start < match.end(1) and match.start(1) < end for start, end, _ in spans)
    ]
    return sorted([*spans, *added])
