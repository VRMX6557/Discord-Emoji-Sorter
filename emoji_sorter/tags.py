"""Разбор тегов Discord и сборка текста для буфера обмена."""

import re
from typing import List, Tuple

from .models import Tag

# Реальный формат Discord: <:name:id> / <a:name:id>; дополнительно принимаем
# <name:id> из ТЗ. Имя не содержит двоеточий, пробелов и угловых скобок.
TAG_RE = re.compile(r"^<(a:)?(?::)?([^:<>\s]+):(\d+)>$")


def parse_one(token: str) -> Tuple[Tag | None, str]:
    """Разобрать один токен. Возвращает (Tag|None, ошибка|'')."""
    token = token.strip()
    if not token:
        return None, ""
    m = TAG_RE.match(token)
    if m:
        animated = bool(m.group(1))
        return Tag(
            raw=token,
            kind="animated" if animated else "custom",
            name=m.group(2),
            full=token,
            id=m.group(3),
        ), ""
    # Похоже на тег, но не подходит под формат — это ошибка, а не эмодзи.
    if "<" in token or ">" in token:
        return None, "Неверный формат тега: " + token
    # Всё остальное считаем unicode-эмодзи (включая ZWJ-последовательности).
    return Tag(raw=token, kind="unicode", name=token, full=token), ""


def parse_tags(text: str) -> Tuple[List[Tag], List[str]]:
    """Parse tags from text. Supports Discord tags without spaces between them."""
    tags: List[Tag] = []
    errors: List[str] = []
    # Extract Discord custom/animated tags even when they are not separated by spaces.
    pattern = re.compile(r"<a?:[^:<>\s]+:\d+>")
    matches = list(pattern.finditer(text))
    if matches:
        last = 0
        for m in matches:
            between = text[last:m.start()]
            for token in between.split():
                tag, err = parse_one(token)
                if err:
                    errors.append(err)
                elif tag is not None:
                    tags.append(tag)
            tag, err = parse_one(m.group(0))
            if err:
                errors.append(err)
            elif tag is not None:
                tags.append(tag)
            last = m.end()
        tail = text[last:]
        for token in tail.split():
            tag, err = parse_one(token)
            if err:
                errors.append(err)
            elif tag is not None:
                tags.append(tag)
        return tags, errors

    for token in text.split():
        tag, err = parse_one(token)
        if err:
            errors.append(err)
        elif tag is not None:
            tags.append(tag)
    return tags, errors


def copy_text(tags: List[Tag]) -> str:
    """Полные теги через пробел — ровно то, что уходит в буфер обмена."""
    return " ".join(t.full for t in tags)


def group_copy_text(cells: dict, items: list) -> str:
    """Текст для одной группы. Буферные индексы сюда не попадают по построению:
    функция берёт только явно перечисленные items."""
    return copy_text([cells[i].tag for i in items if i in cells])
