"""Модели данных. Модуль не зависит от GUI — его можно тестировать без PySide6."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


BUFFER_ID = "__buffer__"  # служебный идентификатор буферной зоны


@dataclass(frozen=True)
class Tag:
    """Одна ячейка списка тегов.

    kind = "custom"   — <name:id>
           "animated" — <a:name:id>
           "unicode"  — обычный unicode-эмодзи без тега
    full — то, что кладётся в буфер обмена;
    caption — подпись на карточке.
    """

    raw: str
    kind: str
    name: str
    full: str
    id: str = ""

    @property
    def caption(self) -> str:
        return self.raw if self.kind == "unicode" else ":" + self.name + ":"


@dataclass
class Cell:
    """Одна нарезанная ячейка скриншота."""

    index: int  # глобальный порядок (0-based)
    image: str  # путь к PNG в кэше
    tag: Tag
    source: str = ""  # имя исходного файла
    row: int = 0
    col: int = 0

    def to_dict(self) -> Dict:
        return {
            "index": self.index,
            "image": self.image,
            "source": self.source,
            "row": self.row,
            "col": self.col,
            "tag": {
                "raw": self.tag.raw, "kind": self.tag.kind, "name": self.tag.name,
                "full": self.tag.full, "id": self.tag.id,
            },
        }

    @staticmethod
    def from_dict(d: Dict) -> "Cell":
        t = d["tag"]
        tag = Tag(t["raw"], t["kind"], t["name"], t["full"], t.get("id", ""))
        return Cell(int(d["index"]), d["image"], tag, d.get("source", ""),
                    int(d.get("row", 0)), int(d.get("col", 0)))


@dataclass
class Group:
    """Группа карточек. Буфер — отдельная сущность с BUFFER_ID."""

    id: str
    name: str
    items: List[int] = field(default_factory=list)
    collapsed: bool = False


@dataclass
class GridOverride:
    """Ручная настройка сетки для одного скриншота. None = авто."""

    columns: Optional[int] = None
    rows: Optional[int] = None
    region: Optional[Tuple[int, int, int, int]] = None  # left, top, right, bottom
    threshold: Optional[int] = None
    # Позиция левой верхней ячейки и геометрия (ручной режим).
    origin_x: Optional[int] = None
    origin_y: Optional[int] = None
    gap_x: Optional[int] = None
    gap_y: Optional[int] = None
    cell_size: Optional[int] = None
    # Дополнительные пустые ячейки в конце строк (индекс = номер строки).
    # Пустой эмодзи — полноценная ячейка и должен получить позицию и тег.
    extra: List[int] = field(default_factory=list)
    # Номера ячеек скриншота (0-based, слева направо, сверху вниз).
    disabled_cells: List[int] = field(default_factory=list)  # исключить найденные/добавленные
    enabled_cells: List[int] = field(default_factory=list)   # включить незаданные

    def to_dict(self) -> Dict:
        return {
            "columns": self.columns, "rows": self.rows,
            "region": list(self.region) if self.region else None,
            "threshold": self.threshold,
            "origin_x": self.origin_x,
            "origin_y": self.origin_y,
            "gap_x": self.gap_x,
            "gap_y": self.gap_y,
            "cell_size": self.cell_size,
            "extra": list(self.extra),
            "disabled_cells": list(self.disabled_cells),
            "enabled_cells": list(self.enabled_cells),
        }

    @staticmethod
    def from_dict(d: Optional[Dict]) -> "GridOverride":
        if not d:
            return GridOverride()
        region = d.get("region")
        extra = d.get("extra") or []
        return GridOverride(
            columns=d.get("columns"), rows=d.get("rows"),
            region=tuple(region) if region else None,
            threshold=d.get("threshold"),
            origin_x=d.get("origin_x"),
            origin_y=d.get("origin_y"),
            gap_x=d.get("gap_x"),
            gap_y=d.get("gap_y"),
            cell_size=d.get("cell_size"),
            extra=[int(v) for v in extra],
            disabled_cells=[int(v) for v in (d.get("disabled_cells") or [])],
            enabled_cells=[int(v) for v in (d.get("enabled_cells") or [])],
        )


@dataclass
class GridInfo:
    """Результат анализа сетки одного файла."""

    path: str
    file_hash: str
    size: Tuple[int, int]
    xs: List[float]
    ys: List[float]
    counts: List[int]  # число занятых колонок в каждом ряду
    columns: int
    rows: int
    threshold: int
    region: Tuple[int, int, int, int]
    cache_key: str
    preview: str = ""
    # Базовое заполнение до пользовательского включения/выключения.
    render_counts: List[int] = field(default_factory=list)
    # Точные координаты включённых ячеек в порядке чтения.
    cell_positions: List[Tuple[int, int]] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(self.counts)
