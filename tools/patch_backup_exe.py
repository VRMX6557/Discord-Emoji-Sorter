r"""Patch Emoji Sorter exe (PyInstaller onefile, Python 3.15) without source.

Usage:
  .venv\Scripts\python.exe tools/patch_backup_exe.py --base "backup/Emoji Sorter_backup_12-12-26.exe" --out "dist/Emoji Sorter.patched.exe"

Edits are done by replacing marshalled code objects/constants inside PYZ.
Add new patches in PATCHES section.
"""
from __future__ import annotations
import argparse, marshal, os, shutil, struct, zlib
from pathlib import Path
from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
from PyInstaller.building.utils import replace_filename_in_code_object
from PyInstaller.compat import BYTECODE_MAGIC

PYZ_ITEM_MODULE = 0
PYZ_ITEM_PKG = 1
PYZ_ITEM_NSPKG = 2
COOKIE_FORMAT = '!8siiii64s'
COOKIE_LEN = struct.calcsize(COOKIE_FORMAT)
COMPRESSION_LEVEL = 9


def walk(code):
    yield code
    for c in code.co_consts:
        if hasattr(c, 'co_code'):
            yield from walk(c)


def replace_in_code(code, replacements, const_replacements):
    changed = False
    new_consts = []
    for c in code.co_consts:
        if hasattr(c, 'co_code'):
            nc = replace_in_code(c, replacements, const_replacements)
            if nc.co_name in replacements and replacements[nc.co_name] is not None:
                repl = replacements[nc.co_name]
                # Guard: avoid replacing wrong function with same common name.
                if nc.co_name == '__init__':
                    # Only replace CardWidget.__init__ (identified by known names).
                    names = set(nc.co_names)
                    if {'image_label', 'caption_label', '_pixmap', 'set_square'}.issubset(names):
                        nc = repl; changed = True
                    elif nc is not c:
                        changed = True
                elif nc.co_name == 'mouseReleaseEvent':
                    # Only replace CardWidget.mouseReleaseEvent (identified by known names).
                    names = set(nc.co_names)
                    if {'_moved', 'clicked', '_drag_start', 'emit'}.issubset(names):
                        nc = repl; changed = True
                    elif nc is not c:
                        changed = True
                elif nc.co_name == 'dragEnterEvent':
                    # Only replace DropGrid.dragEnterEvent.
                    names = set(nc.co_names)
                    if {'_mime_index', 'mimeData', 'acceptProposedAction', 'setProperty', 'style'}.issubset(names):
                        nc = repl; changed = True
                    elif nc is not c:
                        changed = True
                elif nc.co_name == 'dragMoveEvent':
                    # Only replace DropGrid.dragMoveEvent.
                    names = set(nc.co_names)
                    if {'_mime_index', '_insert_index', 'clear_highlight', 'cards'}.issubset(names):
                        nc = repl; changed = True
                    elif nc is not c:
                        changed = True
                elif nc.co_name == 'dropEvent':
                    # Only replace DropGrid.dropEvent.
                    names = set(nc.co_names)
                    if {'_mime_index', '_insert_index', 'drop_request', 'emit', 'zone_id', 'clear_highlight'}.issubset(names):
                        nc = repl; changed = True
                    elif nc is not c:
                        changed = True
                else:
                    nc = repl; changed = True
            elif nc is not c:
                changed = True
            new_consts.append(nc)
        elif isinstance(c, str) and c in const_replacements:
            new_consts.append(const_replacements[c]); changed = True
        else:
            new_consts.append(c)
    if not changed:
        return code
    return code.replace(co_consts=tuple(new_consts))


def load_replacement_func(src: str, name: str):
    mod_code = compile(src, f'<patch:{name}>', 'exec')
    for c in mod_code.co_consts:
        if hasattr(c, 'co_code') and c.co_name == name:
            return c
    raise RuntimeError(f'function {name} not found in patch source')


# ---------- PATCHES ----------

CONST_REPLACEMENTS = {
    # 'Old': 'New',
    'F(NN)_[name]': '(N)_[name]',
    'DiscordFavSort': 'Emoji Sorter',
}

# Replacement for _DownloadWorker.run: parallel downloads, respects system proxy/SSL.
RUN_SRC = r'''
def run(self):
    import os
    import urllib.request
    import concurrent.futures
    import threading
    import ssl
    import datetime
    try:
        from . import storage as _storage
    except Exception:
        import emoji_sorter.storage as _storage
    def _log(msg):
        try:
            lp = _storage.cache_dir() / 'app.log'
            lp.parent.mkdir(parents=True, exist_ok=True)
            with open(lp, 'a', encoding='utf-8') as _f:
                _f.write(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3] + ' [download] ' + str(msg) + '\n')
        except Exception:
            pass

    results = []
    errors = []
    total = len(self.tags)
    done = 0
    err_count = 0
    lock = threading.Lock()
    _log(f'start total={total} size={self.size} out_dir={self.out_dir}')

    # SSL context: certifi if available, else default, else unverified (public CDN)
    ctx = None
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        try:
            ctx = ssl.create_default_context()
        except Exception:
            try:
                ctx = ssl._create_unverified_context()
            except Exception:
                ctx = None

    def fetch_one(i, tag):
        try:
            ext = "gif" if getattr(tag, 'kind', '') == 'animated' else 'webp'
            url = f"https://cdn.discordapp.com/emojis/{tag.id}.{ext}?size={self.size}&quality=lossless"
            name = f"{tag.id}_{self.size}.{ext}"
            out_path = os.path.join(self.out_dir, name)
            req = urllib.request.Request(url, headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36',
                'Accept': 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8',
            })
            with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
                data = resp.read()
            if not data:
                raise ValueError('empty response')
            with open(out_path, 'wb') as f:
                f.write(data)
            return (i, {'tag': tag, 'image': out_path}, None)
        except Exception as e:
            try:
                if getattr(tag, 'kind', '') != 'animated':
                    url2 = f"https://cdn.discordapp.com/emojis/{tag.id}.png?size={self.size}&quality=lossless"
                    name2 = f"{tag.id}_{self.size}.png"
                    out_path2 = os.path.join(self.out_dir, name2)
                    req = urllib.request.Request(url2, headers={
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36',
                        'Accept': 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8',
                    })
                    with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
                        data = resp.read()
                    if not data:
                        raise ValueError('empty response')
                    with open(out_path2, 'wb') as f:
                        f.write(data)
                    return (i, {'tag': tag, 'image': out_path2}, None)
                return (i, None, f"{tag.id}: {e}")
            except Exception as e2:
                return (i, None, f"{tag.id}: {e2}")

    max_workers = min(6, max(2, total or 1))
    indexed = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = [ex.submit(fetch_one, i, tag) for i, tag in enumerate(self.tags)]
        for fut in concurrent.futures.as_completed(futures):
            i, ok, err = fut.result()
            with lock:
                if ok is not None:
                    indexed.append((i, ok))
                else:
                    errors.append(err)
                    err_count += 1
                done += 1
                self.progress.emit(done, total, err_count)

    indexed.sort(key=lambda x: x[0])
    results = [r for _, r in indexed]
    _log(f'finished ok={len(results)} errors={len(errors)}')
    self.finished.emit(results, errors)
'''

GROUP_FOLDER_SRC = r'''
def _group_folder(self, group_id):
    name = str(group_id)
    for g in self.groups:
        if g.id == group_id:
            name = (g.name or group_id).strip()
            break
    safe = re.sub(r'[<>:"/\\|?*]+', '_', name).strip().strip('.')
    if not safe:
        safe = str(group_id)
    for g in self.groups:
        if g.id != group_id:
            other = re.sub(r'[<>:"/\\|?*]+', '_', (g.name or g.id).strip()).strip().strip('.') or str(g.id)
            if other.lower() == safe.lower():
                safe = f"{safe}_{group_id}"
                break
    return storage.cache_dir() / "groups" / safe
'''

# Fix phantom top-level windows: do not reparent to None before deleteLater.
CLEAR_ZONES_SRC = r'''
def _clear_zones(self):
    try:
        import datetime
        from . import storage as _storage
        lp = _storage.cache_dir() / 'app.log'
        lp.parent.mkdir(parents=True, exist_ok=True)
        with open(lp, 'a', encoding='utf-8') as _f:
            _f.write(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3] + ' [ui] _clear_zones start groups=' + str(len(self.group_widgets)) + '\n')
    except Exception:
        pass
    for gw in self.group_widgets.values():
        self.groups_layout.removeWidget(gw)
        gw.hide()
        gw.deleteLater()
    self.group_widgets.clear()
    if self.buffer_widget:
        root = self.buffer_widget.grid
        while root.cards:
            c = root.cards.pop()
            c.hide()
            c.deleteLater()
        self.buffer_widget.update_count()
    try:
        import datetime
        from . import storage as _storage
        lp = _storage.cache_dir() / 'app.log'
        with open(lp, 'a', encoding='utf-8') as _f:
            _f.write(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3] + ' [ui] _clear_zones end\n')
    except Exception:
        pass
'''

# Fix phantom windows during relayout (drag/drop/rebuild): don't setParent(None).
RELAYOUT_SRC = r'''
def relayout(self):
    items = list(self.cards)
    ph = self._placeholder
    ph_index = self._placeholder_index
    if ph is not None and ph_index is not None:
        ph_index = max(0, min(ph_index, len(items)))
        items.insert(ph_index, ph)
    wanted = {id(w) for w in items}
    i = 0
    while i < self.layout_.count():
        item = self.layout_.itemAt(i)
        w = item.widget() if item else None
        if w is not None and id(w) not in wanted:
            self.layout_.takeAt(i)
            if w is not ph:
                w.hide()
            continue
        i += 1
    for idx, widget in enumerate(items):
        self.layout_.addWidget(widget, idx // self.columns, idx % self.columns)
    self.layout_.invalidate()
'''

# Reduce flicker/phantom windows during rebuild after download.
REBUILD_ZONES_SRC = r'''
def _rebuild_zones(self):
    try:
        import datetime
        from . import storage as _storage
        lp = _storage.cache_dir() / 'app.log'
        lp.parent.mkdir(parents=True, exist_ok=True)
        with open(lp, 'a', encoding='utf-8') as _f:
            _f.write(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3] + ' [ui] _rebuild_zones start groups=' + str(len(self.groups)) + ' buffer=' + str(len(self.buffer_items)) + '\n')
    except Exception:
        pass
    self.setUpdatesEnabled(False)
    try:
        self._clear_zones()
        for group in self.groups:
            gw = GroupWidget(group, self.slider.value(), self.groups_host)
            for i in group.items:
                if i in self.cells:
                    card = CardWidget(self.cells[i], 96, self.show_names, parent=gw.grid)
                    card.clicked.connect(self.open_relink)
                    gw.grid.insert_widget(card, len(gw.grid.cards))
            gw.name_changed.connect(self._on_group_name)
            gw.copy_clicked.connect(self.copy_group)
            gw.delete_clicked.connect(self.delete_group)
            gw.drop_request.connect(self.handle_drop)
            gw.relink.connect(self.open_relink)
            gw.rename_clicked.connect(self.rename_group)
            gw.open_folder_clicked.connect(self.open_group_folder)
            self.group_widgets[group.id] = gw
            self.groups_layout.insertWidget(self.groups_layout.count() - 1, gw)
            gw.update_count()
        for i in self.buffer_items:
            if i in self.cells:
                card = CardWidget(self.cells[i], 96, self.show_names, parent=self.buffer_widget.grid)
                card.set_number_visible(False)
                card.clicked.connect(self.open_relink)
                self.buffer_widget.grid.insert_widget(card, len(self.buffer_widget.grid.cards))
        self.buffer_widget.update_count()
        self._on_slider(self.slider.value())
        self._on_buffer_slider(self.buffer_slider.value())
    finally:
        self.setUpdatesEnabled(True)
    try:
        import datetime
        from . import storage as _storage
        lp = _storage.cache_dir() / 'app.log'
        with open(lp, 'a', encoding='utf-8') as _f:
            _f.write(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3] + ' [ui] _rebuild_zones end\n')
    except Exception:
        pass
'''

# Fix drag placeholder offset: hide placeholder before measuring insert index.
UPDATE_CARD_DRAG_SRC = r'''
def _update_card_drag(self, global_pos):
    session = getattr(self, '_drag_session', None)
    if not session:
        return
    card = session['card']
    new_pos = self.mapFromGlobal(global_pos - session['offset'])
    card.move(new_pos)
    card.raise_()
    target_grid = self._drag_target_grid(global_pos)
    if target_grid is None:
        return
    old = session.get('target_grid')
    if old is not None:
        old.hide_placeholder()
    local = target_grid.mapFromGlobal(global_pos)
    pos = target_grid._insert_index(local)
    size = self._grid_card_size(target_grid)
    target_grid.show_placeholder(pos, size)
    session['target_grid'] = target_grid
    session['target_pos'] = pos
'''

FINISH_CARD_DRAG_SRC = r'''
def _finish_card_drag(self, global_pos):
    session = getattr(self, '_drag_session', None)
    if not session:
        return
    try:
        QApplication.instance().removeEventFilter(self)
    except Exception:
        pass
    card = session['card']
    source_grid = session['source_grid']
    over_grid = self._drag_target_grid(global_pos)
    target_grid = over_grid or session.get('target_grid') or source_grid
    # Hide placeholders before measuring position.
    for gw in self.group_widgets.values():
        gw.grid.hide_placeholder()
    if self.buffer_widget:
        self.buffer_widget.grid.hide_placeholder()
    if over_grid:
        local = target_grid.mapFromGlobal(global_pos)
        target_pos = target_grid._insert_index(local)
    else:
        target_pos = session.get('target_pos', session.get('source_index', 0))
    card.setProperty("dragging", False)
    card.style().unpolish(card)
    card.style().polish(card)
    self._drag_session = None
    self._commit_card_drop(card, source_grid, target_grid, target_pos)
'''

# Drop to the cell under cursor (not half-width insertion point).
INSERT_INDEX_SRC = r'''
def _insert_index(self, pos):
    if not self.cards:
        return 0
    cols = max(1, self.columns)
    spacing = self.layout_.spacing()
    margins = self.layout_.contentsMargins()
    left = margins.left()
    top = margins.top()
    card_w = max(1, self.cards[0].width())
    card_h = max(1, self.cards[0].height())
    step_x = card_w + spacing
    step_y = card_h + spacing

    total_rows = (len(self.cards) + cols - 1) // cols
    content_bottom = top + total_rows * step_y - spacing
    if pos.y() > content_bottom:
        return len(self.cards)

    y_rel = pos.y() - top
    if y_rel < 0:
        row = 0
    else:
        row = int(y_rel // step_y)
    row = max(0, min(row, total_rows - 1))

    x_rel = pos.x() - left
    if x_rel < 0:
        col = 0
    else:
        col = int(x_rel // step_x)
    col = max(0, min(col, cols - 1))

    row_start = row * cols
    row_len = min(cols, len(self.cards) - row_start)
    insert_col = max(0, min(col, row_len))
    return row_start + insert_col
'''

# RMB click on card triggers rename (replaces old relink-file dialog).
MOUSE_RELEASE_SRC = r'''
def mouseReleaseEvent(self, event):
    if not self._moved and event.button() == Qt.RightButton:
        self.clicked.emit(self.cell.index)
    self._drag_start = None
    super().mouseReleaseEvent(event)
'''

# Rename a single card's file in its group folder. Does NOT touch downloads.
OPEN_RELINK_RENAME_SRC = r'''
def open_relink(self, cell_index: int) -> None:
    try:
        import os, shutil, re
        from pathlib import Path
        cell = self.cells.get(cell_index)
        if not cell:
            return
        # Find group containing this card
        group = None
        group_id = None
        for g in self.groups:
            if cell_index in getattr(g, 'items', []):
                group = g
                group_id = g.id
                break
        if group is None:
            self.status.showMessage("Карточка не в группе — переименование доступно только для карточек в группе")
            return
        src = Path(cell.image) if getattr(cell, 'image', None) else None
        if src is None or not src.exists():
            QMessageBox.warning(self, "Переименовать", f"Файл не найден:\n{cell.image}")
            return
        prefill = (getattr(cell.tag, 'name', '') or src.stem)
        from PySide6.QtWidgets import QInputDialog
        new_name, ok = QInputDialog.getText(self, "Переименовать", "Новое имя:", text=prefill)
        if not ok:
            return
        new_name = (new_name or '').strip()
        if not new_name:
            return
        safe = re.sub(r'[<>:"/\\|?*]+', '_', new_name).strip().strip('.')
        ext = src.suffix or '.png'
        # Avoid double extension when user typed e.g. "name.png"
        if safe.lower().endswith(ext.lower()) and len(safe) > len(ext):
            safe = safe[: -len(ext)].rstrip('.')
        if not safe:
            return
        folder = self._group_folder(group_id)
        folder.mkdir(parents=True, exist_ok=True)
        dst = folder / (safe + ext)
        # Resolve collision (only if different file)
        if dst.exists():
            try:
                same = src.resolve() == dst.resolve()
            except Exception:
                same = (str(src) == str(dst))
            if not same:
                k = 2
                while True:
                    cand = folder / f"{safe}_{k}{ext}"
                    if not cand.exists():
                        dst = cand
                        break
                    k += 1
        try:
            src_res = src.resolve()
            folder_res = folder.resolve()
            in_group = (src_res.parent == folder_res)
            if in_group:
                # Rename ONLY the file in the group folder
                if src_res != dst.resolve():
                    os.replace(str(src_res), str(dst))
            else:
                # Source is outside group folder (e.g. downloads): copy to group folder, DO NOT touch downloads
                if not dst.exists() or src_res != dst.resolve():
                    # if dst is same path (unlikely here) skip copy
                    if str(src_res) != str(dst.resolve()):
                        shutil.copy2(str(src), str(dst))
            cell.image = str(dst)
            old_tag = cell.tag
            new_tag_name = dst.stem
            if getattr(old_tag, 'id', ''):
                if getattr(old_tag, 'kind', '') == 'animated':
                    full = f"<a:{new_tag_name}:{old_tag.id}>"
                else:
                    full = f"<:{new_tag_name}:{old_tag.id}>"
                cell.tag = Tag(raw=full, kind=old_tag.kind, name=new_tag_name, full=full, id=old_tag.id)
            else:
                cell.tag = Tag(raw=new_tag_name, kind=getattr(old_tag, 'kind', ''), name=new_tag_name, full=new_tag_name, id='')
            card = self._find_card(cell_index)
            if card:
                card._pixmap = QPixmap(cell.image)
                card.set_square(card._size)
                if hasattr(card, 'refresh_tag'):
                    card.refresh_tag()
            self.status.showMessage(f"Переименовано: {dst.name}")
        except Exception as e:
            try:
                QMessageBox.warning(self, "Переименовать", f"Не удалось переименовать:\n{e}")
            except Exception:
                pass
    except Exception as e:
        try:
            QMessageBox.warning(self, "Переименовать", f"Ошибка переименования:\n{e}")
        except Exception:
            pass
'''

# Fix phantom windows: CardWidget created QLabel() without parent (top-level flash).
CARDWIDGET_INIT_SRC = r'''
def __init__(self, cell, size=96, show_name=True, parent=None):
    QFrame.__init__(self, parent)
    self.cell = cell
    self.setObjectName("card")
    self.setCursor(Qt.OpenHandCursor)
    try:
        self.setToolTip("%d · %s\n%s" % (cell.index, cell.tag.caption, cell.tag.full))
    except Exception:
        self.setToolTip("%s\n%s" % (cell.tag.caption, cell.tag.full))
    self.setAttribute(Qt.WA_AcceptTouchEvents, True)
    self._drag_start = None
    self._moved = False
    self._size = size
    self._number_visible = False
    self._show_name = bool(show_name)
    lay = QVBoxLayout(self)
    lay.setContentsMargins(3, 3, 3, 3)
    lay.setSpacing(0)
    self.image_label = QLabel("", self)
    self.image_label.setObjectName("cardImage")
    self.image_label.setAlignment(Qt.AlignCenter)
    self.caption_label = QLabel(str(cell.tag.caption), self)
    self.caption_label.setObjectName("cardCaption")
    self.caption_label.setAlignment(Qt.AlignCenter)
    self.caption_label.setVisible(self._show_name)
    lay.addWidget(self.image_label, 1)
    lay.addWidget(self.caption_label, 0)
    self._pixmap = QPixmap(cell.image) if cell.image and os.path.exists(cell.image) else QPixmap()
    self.set_square(size)
'''


# Accept internal card drag OR local image files from Explorer.
DRAG_ENTER_EVENT_SRC = r"""
def dragEnterEvent(self, event):
    import os
    mime = event.mimeData()
    accept = self._mime_index(mime) is not None
    if not accept and mime.hasUrls():
        for u in mime.urls():
            try:
                if not u.isLocalFile():
                    continue
                p = u.toLocalFile()
                if not p:
                    continue
                ext = os.path.splitext(p)[1].lower()
                if ext in ('.png', '.webp', '.gif', '.jpg', '.jpeg', '.bmp') and os.path.isfile(p):
                    accept = True
                    break
            except Exception:
                continue
    if accept:
        event.acceptProposedAction()
        self.setProperty("dropTarget", True)
        self.style().unpolish(self)
        self.style().polish(self)
"""

# Show insert position highlight for both internal and file drags.
DRAG_MOVE_EVENT_SRC = r"""
def dragMoveEvent(self, event):
    import os
    mime = event.mimeData()
    internal = self._mime_index(mime) is not None
    file_drag = False
    if not internal and mime.hasUrls():
        for u in mime.urls():
            try:
                if not u.isLocalFile():
                    continue
                p = u.toLocalFile()
                if not p:
                    continue
                ext = os.path.splitext(p)[1].lower()
                if ext in ('.png', '.webp', '.gif', '.jpg', '.jpeg', '.bmp') and os.path.isfile(p):
                    file_drag = True
                    break
            except Exception:
                continue
    if not internal and not file_drag:
        return
    event.acceptProposedAction()
    try:
        idx = self._insert_index(event.position().toPoint())
    except Exception:
        idx = len(self.cards)
    self.clear_highlight()
    if idx < len(self.cards):
        c = self.cards[idx]
        c.setProperty("insertBefore", True)
        c.style().unpolish(c)
        c.style().polish(c)
"""

# Internal drag keeps existing behavior. File drag copies images into group/buffer folder.
DROP_EVENT_SRC = r"""
def dropEvent(self, event):
    mime = event.mimeData()
    idx_mime = self._mime_index(mime)
    if idx_mime is not None:
        pos = self._insert_index(event.position().toPoint())
        event.acceptProposedAction()
        self.setProperty("dropTarget", False)
        self.style().unpolish(self)
        self.style().polish(self)
        self.clear_highlight()
        self.drop_request.emit(idx_mime, self.zone_id, pos)
        return

    # External file drop from Explorer
    if not mime.hasUrls():
        return
    import os, shutil, re
    from pathlib import Path
    try:
        from .models import BUFFER_ID, Cell, Tag
    except Exception:
        from emoji_sorter.models import BUFFER_ID, Cell, Tag
    try:
        from . import storage as _storage
    except Exception:
        try:
            import emoji_sorter.storage as _storage
        except Exception:
            _storage = None

    paths = []
    seen = set()
    for u in mime.urls():
        try:
            if not u.isLocalFile():
                continue
            p = u.toLocalFile()
            if not p:
                continue
            ext = os.path.splitext(p)[1].lower()
            if ext not in ('.png', '.webp', '.gif', '.jpg', '.jpeg', '.bmp'):
                continue
            if not os.path.isfile(p):
                continue
            key = os.path.normcase(os.path.normpath(p))
            if key in seen:
                continue
            seen.add(key)
            paths.append(p)
        except Exception:
            continue
    if not paths:
        return

    try:
        pos = self._insert_index(event.position().toPoint())
    except Exception:
        pos = len(self.cards)
    event.acceptProposedAction()
    self.setProperty("dropTarget", False)
    self.style().unpolish(self)
    self.style().polish(self)
    self.clear_highlight()

    win = self.window()
    if win is None:
        return
    zone = self.zone_id

    # Determine destination folder
    try:
        if zone == BUFFER_ID or zone == '__buffer__':
            base = getattr(win, '_downloads_dir', None)
            if not base and _storage is not None:
                base = _storage.cache_dir() / 'downloads'
            dest_dir = Path(base) if base else None
        else:
            dest_dir = Path(win._group_folder(zone))
    except Exception:
        dest_dir = None
    if dest_dir is None:
        return
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        return

    n = 0
    for src_path in paths:
        try:
            src = Path(src_path)
            stem = re.sub(r'[<>:"/\\|?*]+', '_', src.stem).strip().strip('.')
            if not stem:
                stem = 'image'
            ext = src.suffix.lower() if src.suffix else '.png'
            if ext not in ('.png', '.webp', '.gif', '.jpg', '.jpeg', '.bmp'):
                ext = '.png'
            dst = dest_dir / (stem + ext)
            if dst.exists():
                try:
                    same = src.resolve() == dst.resolve()
                except Exception:
                    same = (str(src) == str(dst))
                if not same:
                    k = 2
                    while True:
                        cand = dest_dir / (stem + '_' + str(k) + ext)
                        if not cand.exists():
                            dst = cand
                            break
                        k += 1
            # Copy source into destination (do NOT move/delete source)
            need_copy = True
            try:
                if dst.exists() and src.resolve() == dst.resolve():
                    need_copy = False
            except Exception:
                pass

            # Avoid duplicate card when dropping same file already at destination
            if not need_copy:
                try:
                    dst_norm = os.path.normcase(os.path.normpath(str(dst)))
                    already = False
                    for _c in win.cells.values():
                        try:
                            if os.path.normcase(os.path.normpath(str(getattr(_c, 'image', '')))) == dst_norm:
                                already = True
                                break
                        except Exception:
                            continue
                    if already:
                        continue
                except Exception:
                    pass

            if need_copy:
                shutil.copy2(str(src), str(dst))

            tag = Tag(raw=dst.stem, kind='custom', name=dst.stem, full=dst.stem, id='')
            next_idx = (max(win.cells.keys()) + 1) if getattr(win, 'cells', None) else 0
            cell = Cell(index=next_idx, image=str(dst), tag=tag, source=str(src_path), row=0, col=0)
            win.cells[next_idx] = cell
            if zone == BUFFER_ID or zone == '__buffer__':
                insert_at = min(max(0, pos), len(win.buffer_items))
                win.buffer_items.insert(insert_at, next_idx)
            else:
                placed = False
                for g in win.groups:
                    if g.id == zone:
                        insert_at = min(max(0, pos), len(g.items))
                        g.items.insert(insert_at, next_idx)
                        placed = True
                        break
                if not placed:
                    win.buffer_items.append(next_idx)
            pos += 1
            n += 1
        except Exception:
            continue

    if n > 0:
        try:
            win._rebuild_zones()
        except Exception:
            pass
        try:
            win.status.showMessage("Импортировано файлов: " + str(n))
        except Exception:
            pass
"""

FUNC_REPLACEMENTS = {
    'run': RUN_SRC,               # _DownloadWorker.run (parallel)
    '_group_folder': GROUP_FOLDER_SRC,  # group folder named as group name
    '_clear_zones': CLEAR_ZONES_SRC,    # fix phantom windows (no reparent to None)
    'relayout': RELAYOUT_SRC,           # fix phantom windows during relayout
    '_rebuild_zones': REBUILD_ZONES_SRC, # reduce flicker during rebuild
    '__init__': CARDWIDGET_INIT_SRC,    # fix phantom QLabel windows (CardWidget only; no-arg super() breaks)
    '_update_card_drag': UPDATE_CARD_DRAG_SRC,
    '_finish_card_drag': FINISH_CARD_DRAG_SRC,
    '_insert_index': INSERT_INDEX_SRC,
    'mouseReleaseEvent': MOUSE_RELEASE_SRC, # RMB-only click emits signal (LMB reserved for drag)
    'open_relink': OPEN_RELINK_RENAME_SRC,  # RMB rename: renames file in group folder only
    'dragEnterEvent': DRAG_ENTER_EVENT_SRC, # DropGrid: accept internal drag or local image files
    'dragMoveEvent': DRAG_MOVE_EVENT_SRC,   # DropGrid: highlight insert pos for internal/file drag
    'dropEvent': DROP_EVENT_SRC,             # DropGrid: internal move or import copied files
}


def patch_exe(base_exe: Path, out_exe: Path):
    work = out_exe.parent / '_patchwork_tmp'
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    arch = CArchiveReader(str(base_exe))
    pyz_data = arch.extract('PYZ.pyz')
    pyz_path = work / 'PYZ_orig.pyz'
    pyz_path.write_bytes(pyz_data)
    pyz = ZlibArchiveReader(str(pyz_path))

    items = {name: pyz.extract(name) for name in pyz.toc.keys()}
    app = items['emoji_sorter.app']

    replacements = {name: load_replacement_func(src, name) for name, src in FUNC_REPLACEMENTS.items()}
    new_app = replace_in_code(app, replacements, CONST_REPLACEMENTS)
    items['emoji_sorter.app'] = new_app

    # rebuild PYZ
    new_pyz_path = work / 'PYZ.pyz'
    with open(new_pyz_path, 'wb') as fp:
        fp.write(b'\0' * 12)
        toc = []
        for name, codeobj in items.items():
            orig = pyz.toc[name]
            orig_type = orig[0]
            if orig_type == PYZ_ITEM_NSPKG:
                toc.append((name, (PYZ_ITEM_NSPKG, fp.tell(), 0)))
                continue
            if orig_type == PYZ_ITEM_PKG:
                co_filename = os.path.join(*name.split('.'), '__init__.py')
                tc = PYZ_ITEM_PKG
            else:
                co_filename = os.path.join(*name.split('.')) + '.py'
                tc = PYZ_ITEM_MODULE
            codeobj2 = replace_filename_in_code_object(codeobj, co_filename)
            data = marshal.dumps(codeobj2)
            obj = zlib.compress(data, 9)
            toc.append((name, (tc, fp.tell(), len(obj))))
            fp.write(obj)
        toc_offset = fp.tell()
        fp.write(marshal.dumps(toc))
        fp.seek(0)
        fp.write(b'PYZ\0')
        fp.write(BYTECODE_MAGIC)
        fp.write(struct.pack('!i', toc_offset))

    # rebuild CArchive + exe
    orig = Path(base_exe).read_bytes()
    cookie = orig[-COOKIE_LEN:]
    magic, pkglen, tocoff, toclen, pyvers, pylibname = struct.unpack(COOKIE_FORMAT, cookie)
    bootloader = orig[:len(orig) - pkglen]

    archive_path = work / 'archive.bin'
    with open(archive_path, 'wb') as out_fp:
        toc = []
        for name, entry in arch.toc.items():
            dpos, dlen, ulen, flag, typcd = entry
            data = arch.extract(name)
            if name == 'PYZ.pyz':
                data = new_pyz_path.read_bytes()
                ulen = len(data)
                flag = 0
            if flag == 1:
                blob = zlib.compress(data, COMPRESSION_LEVEL)
            else:
                blob = data
            toc.append((out_fp.tell(), len(blob), ulen, int(flag), typcd, name))
            out_fp.write(blob)
        toc_offset2 = out_fp.tell()
        toc_data = CArchiveWriter_like_serialize(toc)
        toc_len2 = len(toc_data)
        out_fp.write(toc_data)
        archive_len2 = toc_offset2 + toc_len2 + COOKIE_LEN
        cookie2 = struct.pack(COOKIE_FORMAT, magic, archive_len2, toc_offset2, toc_len2, pyvers, pylibname)
        out_fp.write(cookie2)

    out_exe.parent.mkdir(parents=True, exist_ok=True)
    out_exe.write_bytes(bootloader + archive_path.read_bytes())
    shutil.rmtree(work, ignore_errors=True)
    return out_exe


def CArchiveWriter_like_serialize(toc):
    # local copy of PyInstaller CArchiveWriter._serialize_toc
    TOC_ENTRY_LENGTH = 18
    TOC_ENTRY_FORMAT = '!iIIIBc'
    serialized_toc = []
    for toc_entry in toc:
        data_offset, compressed_length, data_length, compress, typecode, name = toc_entry
        name = name.encode('utf-8')
        name_length = len(name) + 1
        entry_length = TOC_ENTRY_LENGTH + name_length
        if entry_length % 16 != 0:
            padding_length = 16 - (entry_length % 16)
            name_length += padding_length
        serialized_entry = struct.pack(
            TOC_ENTRY_FORMAT + f"{name_length}s",
            TOC_ENTRY_LENGTH + name_length,
            data_offset,
            compressed_length,
            data_length,
            compress,
            typecode.encode('ascii'),
            name,
        )
        serialized_toc.append(serialized_entry)
    return b''.join(serialized_toc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    out = patch_exe(Path(args.base), Path(args.out))
    print(f'Wrote {out} ({out.stat().st_size} bytes)')

if __name__ == '__main__':
    main()
