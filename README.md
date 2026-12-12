# Discord Emoji Sorter

Windows desktop app (Python + PySide6) for downloading and sorting Discord emojis into groups.

## Support

- [Boosty](https://boosty.to/vrmx)
- [DonationAlerts](https://www.donationalerts.com/r/vrmx)

## Features

- **Download emojis** — paste Discord emoji tags (`<:name:id>`, `<a:name:id>`) and download images.
- **Groups** — sort emoji cards into groups.
- **Drag & drop cards** — move cards between groups/buffer.
- **Import local images** — drag image files from Explorer into a group (files are copied into the group folder).
- **Rename** — RMB on a card renames the file in the group folder (downloads are not changed); group batch rename supports template `(N)_[name]`.
- **Copy/export text** — copy group text for reuse.
- **Session** — state is saved locally in `cache/session.json`.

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

# Discord Emoji Sorter (Русский)

Windows-десктоп приложение (Python + PySide6) для загрузки и сортировки Discord-эмодзи по группам.

## Поддержать

- [Boosty](https://boosty.to/vrmx)
- [DonationAlerts](https://www.donationalerts.com/r/vrmx)

## Возможности

- **Загрузка эмодзи** — вставьте Discord-теги (`<:name:id>`, `<a:name:id>`) и скачайте изображения.
- **Группы** — сортировка карточек эмодзи по группам.
- **Drag & drop карточек** — перенос карточек между группами/буфером.
- **Импорт локальных изображений** — перетащите файлы изображений из Проводника в группу (файлы копируются в папку группы).
- **Переименование** — ПКМ по карточке переименовывает файл в папке группы (файлы в `downloads` не меняются); групповое переименование поддерживает шаблон `(N)_[name]`.
- **Копирование/экспорт текста** — копирование текста группы для повторного использования.
- **Сессия** — состояние сохраняется локально в `cache/session.json`.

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

- Загруженные файлы и кэш хранятся в `cache/` рядом с приложением.
- Папки групп создаются в `cache/groups/`.
- При импорте локальных файлов перетаскиванием в группу исходные файлы копируются в папку группы.
