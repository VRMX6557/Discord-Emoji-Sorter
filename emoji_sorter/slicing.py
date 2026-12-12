"""Автоматическая нарезка сетки эмодзи.

Алгоритм не знает число колонок заранее: он ищет связные области, отделённые
от фона, кластеризует их центры и получает число колонок/строк из кластеров.
Допуск кластеризации считается от размера областей, а не в фиксированных пикселях.
"""

from collections import deque
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw

from .models import GridInfo, GridOverride
from . import storage

try:  # cv2 ускоряет поиск связных областей, но не является обязательным
    import cv2
except Exception:  # pragma: no cover - зависит от окружения
    cv2 = None


@dataclass
class _Comp:
    cx: float
    cy: float
    w: float
    h: float
    area: float


def dominant_color(img: Image.Image, border: bool = True) -> Tuple[int, int, int]:
    """Доминирующий цвет: по краям изображения, при малой доле — по всему."""
    arr = np.asarray(img.convert("RGB"))
    h, w = arr.shape[:2]
    if border:
        t = max(2, min(h, w) // 50)
        sample = np.concatenate([
            arr[:t].reshape(-1, 3), arr[-t:].reshape(-1, 3),
            arr[t:-t, :t].reshape(-1, 3), arr[t:-t, -t:].reshape(-1, 3),
        ])
        step = max(1, min(h, w) // 200)
        whole = arr[::step, ::step].reshape(-1, 3)
    else:
        sample = arr[::max(1, min(h, w) // 200), ::max(1, min(h, w) // 200)].reshape(-1, 3)
        whole = sample
    if len(sample) == 0:
        return (0, 0, 0)

    def mode_of(pix: np.ndarray) -> Tuple[Tuple[int, int, int], float]:
        q = (pix // 16) * 16
        keys = q[:, 0].astype(np.int64) * 65536 + q[:, 1].astype(np.int64) * 256 + q[:, 2].astype(np.int64)
        values, counts = np.unique(keys, return_counts=True)
        best = int(values[int(np.argmax(counts))])
        color = ((best >> 16) & 255, (best >> 8) & 255, best & 255)
        mask = np.all(q == np.array(color, dtype=np.int64), axis=1)
        share = float(counts.max()) / len(pix)
        real = tuple(int(v) for v in np.median(pix[mask], axis=0))
        return real, share

    edge_color, edge_share = mode_of(sample)
    if border and edge_share < 0.12:
        whole_color, _ = mode_of(whole)
        return whole_color
    return edge_color


def _keys_from_counts(counts: List[int], columns: int) -> set:
    """Номера ячеек из построчного списка counts (0-based)."""
    keys = set()
    if columns <= 0:
        return keys
    for row, count in enumerate(counts):
        for col in range(max(0, int(count))):
            keys.add(row * columns + col)
    return keys


def positions(info: GridInfo):
    """Позиции включённых ячеек в порядке слева направо, сверху вниз."""
    cell_positions = getattr(info, "cell_positions", None)
    if cell_positions is not None:
        for row, col in cell_positions:
            yield row, col
        return
    # Совместимость со старыми сохранёнными/синтетическими GridInfo.
    for row, count in enumerate(info.counts):
        for col in range(count):
            yield row, col


def _mask_scale(arr: np.ndarray) -> int:
    h, w = arr.shape[:2]
    return max(1, int(round(max(h, w) / 1100)))


def _make_mask(
    arr: np.ndarray,
    bg: Tuple[int, int, int],
    threshold: int,
    morph_close: bool = True,
    scale_override: Optional[int] = None,
):
    """Булева маска «пиксель отличается от фона»."""
    h, w = arr.shape[:2]
    scale = _mask_scale(arr) if scale_override is None else max(1, int(scale_override))
    if scale > 1:
        if cv2 is not None:
            small = cv2.resize(arr, (w // scale, h // scale), interpolation=cv2.INTER_AREA)
        else:
            small = np.asarray(Image.fromarray(arr).resize((w // scale, h // scale), Image.BILINEAR))
    else:
        small = arr
    diff = small.astype(np.int32) - np.array(bg, dtype=np.int32)
    mask = (np.sqrt((diff * diff).sum(axis=2)) > threshold).astype(np.uint8)
    if morph_close and cv2 is not None:
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    return mask, scale


def _components(mask: np.ndarray, scale: int) -> List[_Comp]:
    """Связные области по 8 соседям."""
    comps: List[_Comp] = []
    if cv2 is not None:
        n, _labels, stats, cents = cv2.connectedComponentsWithStats(mask, 8)
        for i in range(1, n):
            x, y, cw, ch, area = stats[i]
            comps.append(_Comp(
                cx=float(cents[i][0]) * scale, cy=float(cents[i][1]) * scale,
                w=float(cw) * scale, h=float(ch) * scale, area=float(area) * scale * scale,
            ))
        return comps

    # Резервный путь без opencv: BFS по уменьшенной маске.
    hs, ws = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    neighbours = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    for y in range(hs):
        for x in range(ws):
            if not mask[y, x] or seen[y, x]:
                continue
            q = deque([(x, y)])
            seen[y, x] = True
            pts = []
            while q:
                px, py = q.popleft()
                pts.append((px, py))
                for dx, dy in neighbours:
                    nx, ny = px + dx, py + dy
                    if 0 <= nx < ws and 0 <= ny < hs and mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        q.append((nx, ny))
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            comps.append(_Comp(
                cx=(min(xs) + max(xs)) / 2 * scale, cy=(min(ys) + max(ys)) / 2 * scale,
                w=(max(xs) - min(xs) + 1) * scale, h=(max(ys) - min(ys) + 1) * scale,
                area=len(pts) * scale * scale,
            ))
    return comps


def _cluster(values: List[float], tol: float) -> List[float]:
    """Группировка близких значений; tol задаётся долей от размера ячейки."""
    if not values:
        return []
    out: List[List[float]] = []
    for v in sorted(values):
        if not out or v - out[-1][-1] > tol:
            out.append([v])
        else:
            out[-1].append(v)
    return [float(sum(c) / len(c)) for c in out]


def _median_spacing(centers: List[float], fallback: float) -> float:
    if len(centers) < 2:
        return fallback
    return float(median([b - a for a, b in zip(centers, centers[1:])]))


def _nearest(value: float, centers: List[float]) -> int:
    return min(range(len(centers)), key=lambda i: abs(centers[i] - value))


def _regularity(values: List[float]) -> float:
    """Насколько ровно распределены центры; 1 — идеально ровно."""
    if len(values) < 3:
        return 1.0
    diffs = [b - a for a, b in zip(sorted(values), sorted(values)[1:])]
    mean = sum(diffs) / len(diffs)
    if mean <= 1e-9:
        return 0.0
    variance = sum((d - mean) ** 2 for d in diffs) / len(diffs)
    return max(0.0, 1.0 - (variance ** 0.5 / mean))


def _candidate_score(info: GridInfo) -> float:
    """Оценка гипотезы сетки без заранее заданного числа ячеек."""
    if info.columns <= 0 or info.rows <= 0 or info.total <= 0:
        return -1e9
    dx = _median_spacing(info.xs, 0.0)
    dy = _median_spacing(info.ys, 0.0)
    if dx <= 1e-6 or dy <= 1e-6:
        return -1e9
    square_pitch = max(0.0, 1.0 - abs(dx - dy) / max(dx, dy))
    return _regularity(info.xs) + _regularity(info.ys) + square_pitch


def _mask_variants():
    """Варианты маски: сначала прежний режим, затем резервные для плотных сеток."""
    return [
        {"morph_close": True, "scale_override": None},
        {"morph_close": False, "scale_override": None},
        {"morph_close": True, "scale_override": 1},
        {"morph_close": False, "scale_override": 1},
    ]


def analyze_grid(
    path: str,
    override: Optional[GridOverride] = None,
    threshold: int = 28,
    file_hash_value: Optional[str] = None,
) -> GridInfo:
    """Найти сетку в скриншоте. Не нарезает — только возвращает геометрию."""
    override = override or GridOverride()
    errors: List[str] = []
    candidates: List[Tuple[float, int, GridInfo]] = []

    # Ручные колонки/строки не требуют угадывания числа кластеров; всё равно
    # пробуем резервные маски, если старый режим не нашёл ни одной ячейки.
    for order, mask_options in enumerate(_mask_variants()):
        try:
            info = _analyze_grid_once(
                path, override, threshold, file_hash_value, **mask_options
            )
        except ValueError as e:
            errors.append(str(e))
            continue
        candidates.append((_candidate_score(info), -order, info))

    if candidates:
        return max(candidates, key=lambda item: (item[0], item[1]))[2]

    detail = errors[0] if errors else "Не найдено ни одной ячейки"
    raise ValueError(detail)


def _analyze_grid_once(
    path: str,
    override: Optional[GridOverride] = None,
    threshold: int = 28,
    file_hash_value: Optional[str] = None,
    morph_close: bool = True,
    scale_override: Optional[int] = None,
) -> GridInfo:
    override = override or GridOverride()
    img = Image.open(path).convert("RGB")
    w, h = img.size
    # New manual geometry: origin + cell_size + gaps. Backward compat: region.
    if override.origin_x is not None or override.origin_y is not None:
        l = max(0, int(override.origin_x or 0))
        t = max(0, int(override.origin_y or 0))
        cs = int(override.cell_size or 0)
        gx = int(override.gap_x or 0)
        gy = int(override.gap_y or 0)
        cols_n = int(override.columns or 0)
        rows_n = int(override.rows or 0)
        if cs > 0 and cols_n > 0 and rows_n > 0:
            r = min(w, l + cols_n * cs + max(0, cols_n - 1) * gx)
            b = min(h, t + rows_n * cs + max(0, rows_n - 1) * gy)
        elif cs > 0 and cols_n > 0:
            r = min(w, l + cols_n * cs + max(0, cols_n - 1) * gx)
            b = h
        elif cs > 0 and rows_n > 0:
            r = w
            b = min(h, t + rows_n * cs + max(0, rows_n - 1) * gy)
        else:
            # Unknown extent: analyze from origin to image edge, but do not force full-grid stretch.
            r, b = w, h
    else:
        region0 = tuple(int(v) for v in (override.region or (0, 0, w, h)))
        l, t, r, b = region0
    l, t = max(0, l), max(0, t)
    r, b = min(w, r), min(h, b)
    if r - l < 8 or b - t < 8:
        raise ValueError("Область сетки слишком мала")
    region = (l, t, r, b)
    crop = img.crop(region)
    bg = dominant_color(crop, border=(override.region is None and override.origin_x is None and override.origin_y is None))
    arr = np.asarray(crop)
    mask, scale = _make_mask(
        arr, bg, threshold, morph_close=morph_close, scale_override=scale_override
    )
    comps = _components(mask, scale)

    cw, ch = crop.size
    min_side = max(3.0, 0.035 * min(cw, ch))
    max_w, max_h = 0.36 * cw, 0.36 * ch
    comps = [
        c for c in comps
        if min_side <= c.w <= max_w and min_side <= c.h <= max_h
        and c.area >= 0.10 * c.w * c.h
    ]
    for c in comps:  # центры из маски пересчитываем в координаты исходника
        c.cx += l
        c.cy += t
    if not comps:
        # Dense no-gap grid may become one giant component and get filtered out.
        # Infer square grid from foreground bounding box.
        fg = np.argwhere(mask)
        if fg.size == 0:
            raise ValueError("?? ??????? ?? ????? ??????: ?????????? ?????? ????? ??? ???????")
        y0m, x0m = fg.min(axis=0)
        y1m, x1m = fg.max(axis=0) + 1
        bw, bh = float(x1m - x0m), float(y1m - y0m)
        best = None
        for rows_guess in range(1, 61):
            cell_h = bh / rows_guess
            cols_guess = max(1, int(round(bw / max(1.0, cell_h))))
            cell_w = bw / max(1, cols_guess)
            if cell_w < 8 or cell_h < 8:
                continue
            sq = abs(cell_w - cell_h) / max(cell_w, cell_h)
            fit = abs(cols_guess * cell_w - bw) / max(1.0, bw) + abs(rows_guess * cell_h - bh) / max(1.0, bh)
            score = sq * 2.0 + fit
            if best is None or score < best[0]:
                best = (score, cols_guess, rows_guess, cell_w, cell_h)
        if best and best[0] < 0.35:
            _, cg, rg, cell_w, cell_h = best
            comps = []
            for rr in range(rg):
                for cc in range(cg):
                    cx = (x0m + (cc + 0.5) * cell_w) * scale + l
                    cy = (y0m + (rr + 0.5) * cell_h) * scale + t
                    comps.append(_Comp(cx=cx, cy=cy, w=cell_w*scale, h=cell_h*scale, area=(cell_w*scale)*(cell_h*scale)))
        if not comps:
            raise ValueError("?? ??????? ?? ????? ??????: ?????????? ?????? ????? ??? ???????")

    med_w = float(median([c.w for c in comps]))
    med_h = float(median([c.h for c in comps]))
    if override.cell_size and override.cell_size > 0:
        med_w = med_h = float(override.cell_size)
    tol_x, tol_y = 0.5 * med_w, 0.5 * med_h

    manual_pitch_x = None
    manual_pitch_y = None
    if override.cell_size and override.cell_size > 0:
        manual_pitch_x = float(override.cell_size + max(0, int(override.gap_x or 0)))
        manual_pitch_y = float(override.cell_size + max(0, int(override.gap_y or 0)))

    if override.columns and override.columns > 0:
        n = override.columns
        if manual_pitch_x is not None:
            start_x = l + med_w / 2.0
            xs = [start_x + i * manual_pitch_x for i in range(n)]
        else:
            xs = [l + (i + 0.5) * (r - l) / n for i in range(n)]
    else:
        xs = _cluster([c.cx for c in comps], tol_x)

    if override.rows and override.rows > 0:
        n = override.rows
        if manual_pitch_y is not None:
            start_y = t + med_h / 2.0
            ys = [start_y + i * manual_pitch_y for i in range(n)]
        else:
            ys = [t + (i + 0.5) * (b - t) / n for i in range(n)]
    else:
        ys = _cluster([c.cy for c in comps], tol_y)

    if not xs or not ys:
        raise ValueError("Не удалось определить число колонок или строк")

    # Square-cell fallback for dense/no-gap grids where connected components merge.
    # Cells are always square in this app, so X/Y pitch should be consistent.
    if manual_pitch_x is None and manual_pitch_y is None:
        dx_est = _median_spacing(xs, med_w * 1.2)
        dy_est = _median_spacing(ys, med_h * 1.2)
        auto_cols = not (override.columns and override.columns > 0)
        auto_rows = not (override.rows and override.rows > 0)
        if auto_rows and dx_est > 0 and len(ys) >= 1:
            expected_rows = max(1, int(round((b - t) / max(1.0, dx_est))))
            if len(ys) < max(2, expected_rows - 1) and (dy_est > dx_est * 1.35 or len(ys) * 1.5 < len(xs)):
                ys2 = _cluster([c.cy for c in comps], 0.45 * dx_est)
                if len(ys2) > len(ys):
                    ys = ys2
                if len(ys) < max(2, expected_rows - 1):
                    y0 = min([c.cy for c in comps]) if comps else (t + dx_est / 2)
                    top_limit = b - dx_est / 2
                    ys = []
                    y = y0
                    while y <= top_limit + 1e-6 and len(ys) < 200:
                        ys.append(y)
                        y += dx_est
        if auto_cols and dy_est > 0 and len(xs) >= 1:
            expected_cols = max(1, int(round((r - l) / max(1.0, dy_est))))
            if len(xs) < max(2, expected_cols - 1) and (dx_est > dy_est * 1.35 or len(xs) * 1.5 < len(ys)):
                xs2 = _cluster([c.cx for c in comps], 0.45 * dy_est)
                if len(xs2) > len(xs):
                    xs = xs2
                if len(xs) < max(2, expected_cols - 1):
                    x0 = min([c.cx for c in comps]) if comps else (l + dy_est / 2)
                    right_limit = r - dy_est / 2
                    xs = []
                    x = x0
                    while x <= right_limit + 1e-6 and len(xs) < 200:
                        xs.append(x)
                        x += dy_est

    # Auto-detected grid should have uniform spacing.
    def _regularize(centers: List[float], fallback_step: float) -> List[float]:
        if len(centers) < 2:
            return centers
        step = _median_spacing(centers, fallback_step)
        if step <= 1e-6:
            return centers
        start_c = float(centers[0])
        return [start_c + i * step for i in range(len(centers))]

    if not (override.columns and override.columns > 0) and manual_pitch_x is None:
        xs = _regularize(xs, med_w * 1.2)
    if not (override.rows and override.rows > 0) and manual_pitch_y is None:
        ys = _regularize(ys, med_h * 1.2)

    # Занятость рядов: последний ряд может быть неполным.
    # Основной признак — центр связной области, дополнительный — наличие
    # не-фоновых пикселей внутри самой ячейки (спасает тусклые эмодзи).
    occupied = [set() for _ in ys]
    for c in comps:
        occupied[_nearest(c.cy, ys)].add(_nearest(c.cx, xs))
    dx = _median_spacing(xs, med_w * 1.2)
    dy = _median_spacing(ys, med_h * 1.2)
    mh, mw = mask.shape
    for ri, y in enumerate(ys):
        for ci, x in enumerate(xs):
            x0 = max(0, int((x - l - dx / 2) / scale))
            x1 = min(mw, int((x - l + dx / 2) / scale))
            y0 = max(0, int((y - t - dy / 2) / scale))
            y1 = min(mh, int((y - t + dy / 2) / scale))
            if x1 <= x0 or y1 <= y0:
                continue
            filled = int(mask[y0:y1, x0:x1].sum())
            if filled >= max(1, 0.005 * (x1 - x0) * (y1 - y0)):
                occupied[ri].add(ci)
    # Неполной по умолчанию может быть последняя строка: все предыдущие считаем
    # заполненными до числа колонок, даже если эмодзи пустой/невидимый.
    # Выключенные ячейки не должны просто сокращать число в ряду: нужно
    # сохранять точные координаты включённых ячеек, включая пропуски в середине.
    counts = [len(xs) if ri < len(ys) - 1 else (max(cs) + 1 if cs else 0)
              for ri, cs in enumerate(occupied)]
    # Пользователь может явно добавить пустые ячейки в конец любой строки.
    for ri, extra in enumerate(override.extra or []):
        if 0 <= ri < len(counts) and int(extra) > 0:
            counts[ri] += int(extra)
    render_counts = list(counts)

    ncols = len(xs)
    nrows = len(ys)
    # Если дополнительные ячейки запрошены в заполненном ряду, расширяем
    # синтетическую геометрию на отсутствующие колонки; ячейки остаются
    # добавленными в конец текущей строки, а не переходят в следующую.
    required_cols = max(render_counts or [0])
    if required_cols > ncols:
        dx = _median_spacing(xs, med_w * 1.2)
        while len(xs) < required_cols:
            xs.append(xs[-1] + dx)
        ncols = len(xs)
    capacity = ncols * nrows
    base_keys = _keys_from_counts(render_counts, ncols)

    def clean_keys(values) -> set:
        result = set()
        for value in values or []:
            try:
                key = int(value)
            except (TypeError, ValueError):
                continue
            if 0 <= key < capacity:
                result.add(key)
        return result

    disabled_keys = clean_keys(override.disabled_cells)
    enabled_keys = clean_keys(override.enabled_cells)
    selected_keys = sorted((((base_keys - disabled_keys) | enabled_keys) & set(range(capacity))))

    output_counts = [0 for _ in range(nrows)]
    cell_positions = []
    for cell_key in selected_keys:
        row = cell_key // ncols
        col = cell_key % ncols
        cell_positions.append((row, col))
        output_counts[row] += 1

    key = storage.settings_key(
        file_hash_value or storage.file_hash(path), override, threshold
    )
    return GridInfo(
        path=str(Path(path).resolve()),
        file_hash=file_hash_value or storage.file_hash(path),
        size=(w, h), xs=xs, ys=ys, counts=output_counts,
        columns=ncols, rows=nrows, threshold=threshold, region=region,
        cache_key=key, render_counts=render_counts, cell_positions=cell_positions,
    )


def _cell_box(info: GridInfo, row: int, col: int, w: int, h: int) -> Tuple[int, int, int, int]:
    dx = _median_spacing(info.xs, 64.0)
    dy = _median_spacing(info.ys, 64.0)
    # Fixed square cells by design.
    side = max(4.0, min(dx, dy))
    pad = max(1, int(0.03 * side))
    x, y = info.xs[col], info.ys[row]
    left = max(0, int(round(x - side / 2 + pad)))
    top = max(0, int(round(y - side / 2 + pad)))
    right = min(w, int(round(x + side / 2 - pad)))
    bottom = min(h, int(round(y + side / 2 - pad)))
    if right - left < 4 or bottom - top < 4:  # вырожденная ячейка — оставляем центр
        left = max(0, int(x) - 2)
        top = max(0, int(y) - 2)
        right = min(w, left + 4)
        bottom = min(h, top + 4)
    # Force square result after clipping.
    size = max(4, min(right - left, bottom - top))
    cx = (left + right) // 2
    cy = (top + bottom) // 2
    left = max(0, cx - size // 2)
    top = max(0, cy - size // 2)
    right = min(w, left + size)
    bottom = min(h, top + size)
    left = max(0, right - size)
    top = max(0, bottom - size)
    return left, top, right, bottom


def make_preview(img: Image.Image, info: GridInfo, out_path: str) -> str:
    """Предпросмотр сетки с номерами позиций — для предупреждения и настроек."""
    draw = ImageDraw.Draw(img)
    for n, (row, col) in enumerate(positions(info), start=1):
        box = _cell_box(info, row, col, img.width, img.height)
        draw.rectangle(box, outline=(255, 60, 60), width=2)
        draw.text((box[0] + 2, box[1] + 2), str(n), fill=(255, 255, 0))
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    return out_path


def slice_grid(
    path: str,
    override: Optional[GridOverride] = None,
    threshold: int = 28,
    cell_size: int = 128,
) -> Tuple[GridInfo, List[str]]:
    """Нарезать один скриншот. Возвращает (геометрия, пути к PNG ячеек)."""
    override = override or GridOverride()
    fh = storage.file_hash(path)
    info = analyze_grid(path, override, threshold, fh)
    folder = storage.cache_folder(fh, info.cache_key)
    cells_folder = folder / "cells"
    cells_folder.mkdir(parents=True, exist_ok=True)

    img = Image.open(path).convert("RGB")
    bg = dominant_color(img.crop(info.region), border=(override.region is None))
    dx = _median_spacing(info.xs, 64.0)
    dy = _median_spacing(info.ys, 64.0)
    images: List[str] = []
    for row, col in positions(info):
        idx = len(images)
        out = cells_folder / ("%04d.png" % idx)
        if not out.exists():
            box = _cell_box(info, row, col, img.width, img.height)
            crop = img.crop(box)
            ratio = crop.width / float(crop.height)
            if ratio >= 1:
                nw, nh = cell_size, max(1, int(round(cell_size / ratio)))
            else:
                nw, nh = max(1, int(round(cell_size * ratio))), cell_size
            scaled = crop.resize((nw, nh), Image.LANCZOS)
            canvas = Image.new("RGB", (cell_size, cell_size), bg)
            canvas.paste(scaled, ((cell_size - nw) // 2, (cell_size - nh) // 2))
            canvas.save(out)
        images.append(str(out))

    info.preview = make_preview(img.copy(), info, str(folder / "preview.png"))
    return info, images
