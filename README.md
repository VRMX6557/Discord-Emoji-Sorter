# Discord Emoji Sorter

Windows desktop app (Python + PySide6) for downloading and sorting Discord emojis into groups.

## Support

- [Boosty](https://boosty.to/vrmx)
- [DonationAlerts](https://www.donationalerts.com/r/vrmx)

## Features

- **Download emojis** — paste Discord emoji tags (`<:name:id>`, `<a:name:id>`) and download images.
- **Skip existing downloads** — already downloaded emoji files are reused (not downloaded again).
- **Groups** — sort emoji cards into groups.
- **Drag & drop cards** — move cards between groups/buffer.
- **Multi-select** — double-click starts selection, single click toggles selection, drag moves selected cards as a block; RMB clears selection.
- **Card menu (RMB)** — when no selection is active: `Rename` (renames file in group folder only; downloads are not changed) or `Duplicate` (duplicates card next to original without copying the file).
- **Import local images** — drag image files from Explorer into a group (files are copied into the group folder).
- **Find cards** — `Ctrl+F` selects cards by name.
- **Columns control** — `Ctrl + mouse wheel` changes column count in the area under cursor (main/buffer).
- **Localization** — RU/EN interface, flag button under `Hide buffer` (system language on first launch, choice is saved).
- **Session save** — `Ctrl+S` saves session manually; autosave runs every 3 minutes after the last successful save (manual/autosave resets timer). State is stored locally in `cache/session.json`.
- **Copy/export text** — copy group text for reuse.
- **Group batch rename** — supports template `(N)_[name]`.

Data is stored locally.

## Install

1. Download `Emoji Sorter.exe` from [GitHub Releases](https://github.com/VRMX6557/Discord-Emoji-Sorter/releases).
2. Run the exe. No Python or extra files are required.

Data (`cache/`, session, downloads, group folders) is stored next to the app.

## Run from source (development)

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Or use `run.bat`.

## Build exe

```bat
build.bat
```

Build uses `build.spec` and `requirements-build.txt`.

## Notes

- Downloaded files and cache are stored in `cache/` next to the app.
- Group folders are created in `cache/groups/`.
- When importing local files by drag-and-drop into a group, the original files are copied into the group folder.

---

# Discord Emoji Sorter (RU)

Windows-десктопное приложение (Python + PySide6) для скачивания и сортировки Discord-эмодзи по группам.

## Поддержать

- [Boosty](https://boosty.to/vrmx)
- [DonationAlerts](https://www.donationalerts.com/r/vrmx)

## Возможности

- **Скачивание эмодзи** — вставьте Discord-теги (`<:name:id>`, `<a:name:id>`) и скачайте изображения.
- **Без повторного скачивания** — уже скачанные файлы эмодзи переиспользуются (не скачиваются повторно).
- **Группы** — сортировка карточек эмодзи по группам.
- **Drag & drop карточек** — перенос карточек между группами/буфером.
- **Мультивыбор** — двойной клик начинает выделение, одиночный клик переключает выделение, перетаскивание переносит выделенный блок; ПКМ снимает выделение.
- **Меню карточки (ПКМ)** — когда выделения нет: `Переименовать` (переименовывает файл только в папке группы; `downloads` не меняется) или `Дублировать` (дублирует карточку рядом с оригиналом без копирования файла).
- **Импорт локальных изображений** — перетащите файлы из Проводника в группу (файлы копируются в папку группы).
- **Поиск карточек** — `Ctrl+F` выделяет карточки по имени.
- **Управление колонками** — `Ctrl + колесо мыши` меняет число колонок в области под курсором (основная область/буфер).
- **Локализация** — интерфейс RU/EN, кнопка-флаг под `Скрыть буфер` (при первом запуске берётся язык системы, выбор сохраняется).
- **Сохранение сессии** — `Ctrl+S` сохраняет сессию вручную; автосохранение каждые 3 минуты после последнего успешного сохранения (ручное/авто сбрасывает таймер). Состояние хранится локально в `cache/session.json`.
- **Копирование/экспорт текста** — копирование текста группы для повторного использования.
- **Массовое переименование в группе** — поддерживает шаблон `(N)_[name]`.

Данные хранятся локально.

## Установка

1. Скачайте `Emoji Sorter.exe` из [GitHub Releases](https://github.com/VRMX6557/Discord-Emoji-Sorter/releases).
2. Запустите exe. Python и дополнительные файлы не нужны.

Данные (`cache/`, сессия, загрузки, папки групп) хранятся рядом с приложением.

## Запуск из исходников (разработка)

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Или используйте `run.bat`.

## Сборка exe

```bat
build.bat
```

Сборка использует `build.spec` и `requirements-build.txt`.

## Примечания

- Скачанные файлы и кэш хранятся в `cache/` рядом с приложением.
- Папки групп создаются в `cache/groups/`.
- При импорте локальных файлов перетаскиванием в группу исходные файлы копируются в папку группы.
