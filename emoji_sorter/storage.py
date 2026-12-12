"""Кэш и сохранение сессии. Все ошибки файловой системы возвращаются как строки."""

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def project_dir() -> Path:
    """Папка проекта или папка с exe; корень для cache/session.json."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def cache_dir() -> Path:
    return project_dir() / "cache"


def session_path() -> Path:
    return cache_dir() / "session.json"


def file_hash(path: str) -> str:
    """SHA-256 содержимого файла. Ошибка чтения поднимает OSError."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def settings_key(file_hash_value: str, override, threshold: int) -> str:
    """Ключ кэша: хэш файла + ручные настройки + порог."""
    payload = json.dumps(
        {"v": 4, "file": file_hash_value, "override": override.to_dict(),
         "threshold": threshold},
        sort_keys=True, ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]


def cache_folder(file_hash_value: str, key: str) -> Path:
    p = cache_dir() / file_hash_value[:16] / key
    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return p


def save_json(path: Path, data: Dict) -> str:
    """Безопасная запись JSON. Возвращает '' или текст ошибки."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return ""
    except (OSError, ValueError, TypeError) as e:
        return str(e)


def load_json(path: Path) -> Tuple[Optional[Dict], str]:
    """Безопасное чтение JSON. Возвращает (данные|None, ошибка|'')."""
    try:
        if not path.exists():
            return None, ""
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return None, "Сессия имеет неверный формат"
        return data, ""
    except (OSError, ValueError) as e:
        return None, str(e)


def session_snapshot(
    files: List[Dict],
    tags_text: str,
    cells: List[Dict],
    groups: List[Dict],
    buffer: List[int],
    columns_slider: int,
    buffer_columns: int = 8,
    buffer_visible: bool = True,
    buffer_width: int = 320,
    source_mode: str = "screenshots",
    archive_path: str = "",
    last_archive_import: str = "",
) -> Dict:
    """Собрать структуру сессии. В cells хранится полный снимок — восстановление
    не зависит от наличия исходных скриншотов."""
    return {
        "version": 1,
        "columns_slider": max(8, int(columns_slider)),
        "buffer_columns": max(1, int(buffer_columns)),
        "buffer_visible": bool(buffer_visible),
        "buffer_width": max(240, int(buffer_width)),
        "source_mode": "archive" if source_mode == "archive" else "screenshots",
        "archive_path": archive_path or "",
        "last_archive_import": last_archive_import or "",
        "tags_text": tags_text,
        "files": files,
        "cells": cells,
        "groups": groups,
        "buffer": [int(i) for i in buffer],
    }
