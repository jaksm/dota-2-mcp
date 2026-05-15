from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator


class KVParseError(ValueError):
    """Raised when a KeyValues file cannot be parsed."""


@dataclass(slots=True)
class Token:
    kind: str
    value: str
    line: int
    column: int


class TokenStream:
    def __init__(self, tokens: Iterator[Token]) -> None:
        self._iterator = iter(tokens)
        self._buffer: list[Token] = []

    def peek(self) -> Token | None:
        if not self._buffer:
            self._fill()
        return self._buffer[0] if self._buffer else None

    def pop(self) -> Token | None:
        if not self._buffer:
            self._fill()
        if not self._buffer:
            return None
        return self._buffer.pop(0)

    def _fill(self) -> None:
        token = next(self._iterator, None)
        if token is not None:
            self._buffer.append(token)


def load_kv(text: str, source_name: str) -> dict[str, object]:
    stream = TokenStream(tokenize(text, source_name))
    root: dict[str, object] = {}
    while stream.peek() is not None:
        key = _expect_key(stream, source_name)
        value = _parse_value(stream, source_name)
        _merge_key(root, key, value)
    return root


def tokenize(text: str, source_name: str) -> Iterator[Token]:
    index = 0
    line = 1
    column = 1
    length = len(text)

    while index < length:
        char = text[index]

        if char in " \t\r":
            index += 1
            column += 1
            continue

        if char == "\n":
            index += 1
            line += 1
            column = 1
            continue

        if char == "/" and index + 1 < length and text[index + 1] == "/":
            index += 2
            column += 2
            while index < length and text[index] != "\n":
                index += 1
                column += 1
            continue

        if char == "{":
            yield Token("LBRACE", char, line, column)
            index += 1
            column += 1
            continue

        if char == "}":
            yield Token("RBRACE", char, line, column)
            index += 1
            column += 1
            continue

        if char == '"':
            start_line = line
            start_column = column
            index += 1
            column += 1
            chars: list[str] = []
            while index < length:
                current = text[index]
                if current == "\\" and index + 1 < length:
                    escaped = text[index + 1]
                    mapping = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
                    chars.append(mapping.get(escaped, escaped))
                    index += 2
                    column += 2
                    continue
                if current == '"':
                    index += 1
                    column += 1
                    break
                chars.append(current)
                index += 1
                if current == "\n":
                    line += 1
                    column = 1
                else:
                    column += 1
            else:
                raise KVParseError(
                    f"{source_name}:{start_line}:{start_column}: unterminated quoted string"
                )
            yield Token("STRING", "".join(chars), start_line, start_column)
            continue

        start = index
        start_line = line
        start_column = column
        while index < length:
            current = text[index]
            if current in " \t\r\n{}":
                break
            if current == "/" and index + 1 < length and text[index + 1] == "/":
                break
            index += 1
            column += 1
        yield Token("BARE", text[start:index], start_line, start_column)


def _expect_key(stream: TokenStream, source_name: str) -> str:
    token = stream.pop()
    if token is None:
        raise KVParseError(f"{source_name}: unexpected EOF while reading key")
    if token.kind == "RBRACE":
        raise KVParseError(f"{source_name}:{token.line}:{token.column}: unexpected closing brace")
    if token.kind not in {"STRING", "BARE"}:
        raise KVParseError(f"{source_name}:{token.line}:{token.column}: expected key token")
    return token.value


def _parse_value(stream: TokenStream, source_name: str) -> object:
    token = stream.pop()
    if token is None:
        raise KVParseError(f"{source_name}: unexpected EOF while reading value")
    if token.kind == "LBRACE":
        return _parse_object(stream, source_name)
    if token.kind in {"STRING", "BARE"}:
        return token.value
    raise KVParseError(f"{source_name}:{token.line}:{token.column}: expected value token")


def _parse_object(stream: TokenStream, source_name: str) -> dict[str, object]:
    mapping: dict[str, object] = {}
    while True:
        token = stream.peek()
        if token is None:
            raise KVParseError(f"{source_name}: unexpected EOF inside object")
        if token.kind == "RBRACE":
            stream.pop()
            return mapping
        key = _expect_key(stream, source_name)
        value = _parse_value(stream, source_name)
        _merge_key(mapping, key, value)


def _merge_key(mapping: dict[str, object], key: str, value: object) -> None:
    existing = mapping.get(key)
    if existing is None:
        mapping[key] = value
        return
    if isinstance(existing, list):
        existing.append(value)
        return
    mapping[key] = [existing, value]
