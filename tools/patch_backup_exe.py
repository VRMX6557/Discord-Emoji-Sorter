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
                    names = set(nc.co_names)
                    if {'image_label', 'caption_label', '_pixmap', 'set_square'}.issubset(names):
                        nc = repl; changed = True
                    elif {'_restore_session', '_build_ui', 'buffer_items', 'group_widgets'}.issubset(names):
                        main_init = replacements.get('__main_init__')
                        if main_init is not None:
                            nc = main_init; changed = True
                        elif nc is not c:
                            changed = True
                    elif {'layout_', 'cards', 'columns', 'setAcceptDrops', '_apply_spacing_for_size'}.issubset(names):
                        dg_init = replacements.get('__dropgrid_init__')
                        if dg_init is not None:
                            nc = dg_init; changed = True
                        elif nc is not c:
                            changed = True
                    elif {'name_edit', 'open_folder_btn', 'rename_btn', 'toggle_btn', 'count_label', 'update_count', 'set_collapsed'}.issubset(names):
                        gw_init = replacements.get('__groupwidget_init__')
                        if gw_init is not None:
                            nc = gw_init; changed = True
                        elif nc is not c:
                            changed = True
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
                elif nc.co_name == 'update_count':
                    names = set(nc.co_names)
                    if {'group', 'grid', 'cards', 'count_label'}.issubset(names):
                        gw_uc = replacements.get('__groupwidget_update_count__')
                        if gw_uc is not None:
                            nc = gw_uc; changed = True
                        elif nc is not c:
                            changed = True
                    else:
                        if nc is not c:
                            changed = True
                elif nc.co_name == 'set_collapsed':
                    names = set(nc.co_names)
                    if {'group', 'collapsed', 'grid', 'setVisible', 'toggle_btn', 'update_count'}.issubset(names) or {'group', 'grid', 'toggle_btn', 'setText'}.issubset(names):
                        gw_sc = replacements.get('__groupwidget_set_collapsed__')
                        if gw_sc is not None:
                            nc = gw_sc; changed = True
                        elif nc is not c:
                            changed = True
                    else:
                        if nc is not c:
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
        # Logging disabled: avoid disk I/O from the worker thread.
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

# GroupWidget: icon buttons row (folder next to name, count right of folder, actions on right).
GROUPWIDGET_INIT_SRC = r'''
def __init__(self, group, columns, parent=None):
    QFrame.__init__(self, parent)
    self.group = group
    self.setObjectName("group")
    outer = QVBoxLayout(self)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)

    def _mk_icon(name, color="#DBDEE1", size=16):
        from PySide6.QtGui import QPixmap, QPainter, QColor, QPen, QIcon, QPainterPath
        from PySide6.QtCore import Qt, QPointF, QRectF
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor(color))
        pen.setWidthF(1.2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        if name == 'folder':
            # 1A thin outline folder
            path = QPainterPath()
            path.moveTo(2.0, 5.0); path.lineTo(6.0, 5.0); path.lineTo(7.0, 6.0); path.lineTo(14.0, 6.0)
            path.lineTo(14.0, 12.2); path.quadTo(14.0, 13.0, 13.2, 13.0)
            path.lineTo(2.8, 13.0); path.quadTo(2.0, 13.0, 2.0, 12.2)
            path.closeSubpath(); p.drawPath(path)
        elif name == 'rename':
            # 3A pencil with base line
            p.drawLine(QPointF(3.0, 13.0), QPointF(13.0, 13.0))
            path = QPainterPath()
            path.moveTo(5.0, 11.0); path.lineTo(11.2, 4.8)
            path.quadTo(11.8, 4.2, 11.2, 3.6); path.lineTo(10.4, 2.8)
            path.quadTo(9.8, 2.2, 9.2, 2.8); path.lineTo(3.0, 9.0)
            path.lineTo(3.0, 11.0); path.closeSubpath(); p.drawPath(path)
        elif name == 'copy':
            # 2A two overlapping squares
            p.drawRoundedRect(QRectF(5.0, 5.0, 7.0, 7.0), 1.0, 1.0)
            path = QPainterPath()
            path.moveTo(4.0, 10.0); path.lineTo(3.8, 10.0)
            path.quadTo(2.0, 10.0, 2.0, 8.2); path.lineTo(2.0, 3.8)
            path.quadTo(2.0, 2.0, 3.8, 2.0); path.lineTo(8.2, 2.0)
            path.quadTo(10.0, 2.0, 10.0, 3.8); path.lineTo(10.0, 4.0)
            p.drawPath(path)
        elif name == 'delete':
            # 4A thin trash can
            p.drawLine(QPointF(3.0, 4.5), QPointF(13.0, 4.5))
            p.drawLine(QPointF(5.5, 4.5), QPointF(6.0, 3.5))
            p.drawLine(QPointF(6.0, 3.5), QPointF(10.0, 3.5))
            p.drawLine(QPointF(10.0, 3.5), QPointF(10.5, 4.5))
            path = QPainterPath()
            path.moveTo(4.5, 4.5); path.lineTo(5.2, 11.5)
            path.quadTo(5.3, 12.4, 6.2, 12.4); path.lineTo(9.8, 12.4)
            path.quadTo(10.7, 12.4, 10.8, 11.5); path.lineTo(11.5, 4.5)
            p.drawPath(path)
        elif name == 'collapse':
            # 5A thin chevron down
            p.drawPolyline([QPointF(4.0, 6.0), QPointF(8.0, 10.0), QPointF(12.0, 6.0)])
        elif name == 'expand':
            # 5A thin chevron up
            p.drawPolyline([QPointF(4.0, 10.0), QPointF(8.0, 6.0), QPointF(12.0, 10.0)])

        p.end()
        return QIcon(pm)

    self._icon = _mk_icon

    head = QHBoxLayout()
    head.setContentsMargins(8, 6, 8, 4)
    head.setSpacing(8)

    left = QVBoxLayout()
    left.setSpacing(4)
    name_row = QHBoxLayout()
    name_row.setSpacing(6)
    self.name_edit = QLineEdit(group.name)
    self.name_edit.setObjectName("groupName")
    self.name_edit.setFixedWidth(180)
    self.name_edit.textChanged.connect(lambda t: self.name_changed.emit(group.id, t))
    name_row.addWidget(self.name_edit)

    from PySide6.QtCore import QSize
    _isz = QSize(16, 16)
    self.open_folder_btn = QPushButton("")
    self.open_folder_btn.setIcon(_mk_icon('folder'))
    self.open_folder_btn.setIconSize(_isz)
    self.open_folder_btn.setObjectName("iconBtn")
    self.open_folder_btn.setFixedSize(30, 28)
    self.open_folder_btn.setStyleSheet("padding: 0px; margin: 0px;")
    self.open_folder_btn.setToolTip("Open group folder")
    self.open_folder_btn.clicked.connect(lambda: self.open_folder_clicked.emit(group.id))
    name_row.addWidget(self.open_folder_btn)

    self.count_label = QLabel()
    self.count_label.setObjectName("muted")
    name_row.addWidget(self.count_label)
    name_row.addStretch(1)
    left.addLayout(name_row)
    head.addLayout(left, 1)

    actions = QHBoxLayout()
    actions.setSpacing(6)

    self.copy_btn = QPushButton("")
    self.copy_btn.setIcon(_mk_icon('copy', '#FFFFFF'))
    self.copy_btn.setIconSize(_isz)
    self.copy_btn.setObjectName("primaryIcon")
    self.copy_btn.setFixedSize(30, 28)
    self.copy_btn.setStyleSheet("padding: 0px; margin: 0px;")
    self.copy_btn.setToolTip("Copy text")
    self.copy_btn.clicked.connect(lambda: self.copy_clicked.emit(group.id))
    actions.addWidget(self.copy_btn)

    self.rename_btn = QPushButton("")
    self.rename_btn.setIcon(_mk_icon('rename'))
    self.rename_btn.setIconSize(_isz)
    self.rename_btn.setObjectName("iconBtn")
    self.rename_btn.setFixedSize(30, 28)
    self.rename_btn.setStyleSheet("padding: 0px; margin: 0px;")
    self.rename_btn.setToolTip("Rename emojis in group")
    self.rename_btn.clicked.connect(lambda: self.rename_clicked.emit(group.id))
    actions.addWidget(self.rename_btn)

    self.delete_btn = QPushButton("")
    self.delete_btn.setIcon(_mk_icon('delete', '#FF7B7F'))
    self.delete_btn.setIconSize(_isz)
    self.delete_btn.setObjectName("dangerIcon")
    self.delete_btn.setFixedSize(30, 28)
    self.delete_btn.setStyleSheet("padding: 0px; margin: 0px;")
    self.delete_btn.setProperty("iconNormal", _mk_icon('delete', '#FF7B7F'))
    self.delete_btn.setProperty("iconHover", _mk_icon('delete', '#FFFFFF'))
    self.delete_btn.setAttribute(Qt.WA_Hover, True)
    self.delete_btn.setToolTip("Delete group")
    self.delete_btn.clicked.connect(lambda: self.delete_clicked.emit(group.id))
    actions.addWidget(self.delete_btn)

    self.toggle_btn = QPushButton("")
    self.toggle_btn.setIcon(_mk_icon('expand' if bool(getattr(group, 'collapsed', False)) else 'collapse'))
    self.toggle_btn.setIconSize(_isz)
    self.toggle_btn.setObjectName("iconBtn")
    self.toggle_btn.setFixedSize(30, 28)
    self.toggle_btn.setStyleSheet("padding: 0px; margin: 0px;")
    self.toggle_btn.setToolTip("Collapse group")
    self.toggle_btn.clicked.connect(self._toggle_collapsed)
    actions.addWidget(self.toggle_btn)

    head.addLayout(actions)
    outer.addLayout(head)

    self.grid = DropGrid(group.id, columns, self)
    self.grid.setObjectName("groupGrid")
    self.grid.drop_request.connect(self.drop_request)
    outer.addWidget(self.grid)
    self.update_count()
    self.set_collapsed(bool(getattr(group, "collapsed", False)))
'''

GROUPWIDGET_UPDATE_COUNT_SRC = r'''
def update_count(self):
    n = len(self.grid.cards)
    collapsed = bool(getattr(self.group, "collapsed", False))
    lang = 'ru'
    try:
        w = self.window()
        lang = str(getattr(w, '_lang', 'ru') or 'ru').lower()
    except Exception:
        pass
    if lang.startswith('ru'):
        suffix = " (\u0441\u043a\u0440\u044b\u0442\u043e)" if collapsed else ""
        self.count_label.setText("%d \u0448\u0442.%s" % (n, suffix))
    else:
        suffix = " (hidden)" if collapsed else ""
        self.count_label.setText("%d pcs.%s" % (n, suffix))
'''

GROUPWIDGET_SET_COLLAPSED_SRC = r'''
def set_collapsed(self, collapsed):
    self.group.collapsed = bool(collapsed)
    self.grid.setVisible(not self.group.collapsed)
    try:
        self.toggle_btn.setText("")
        if hasattr(self, '_icon'):
            self.toggle_btn.setIcon(self._icon('expand' if self.group.collapsed else 'collapse'))
        else:
            from PySide6.QtGui import QPixmap, QPainter, QColor, QPen, QIcon
            from PySide6.QtCore import Qt, QPointF
            pm = QPixmap(16, 16); pm.fill(Qt.transparent)
            pr = QPainter(pm); pr.setRenderHint(QPainter.Antialiasing, True)
            pen = QPen(QColor('#DBDEE1')); pen.setWidthF(1.6); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
            pr.setPen(pen)
            if self.group.collapsed:
                pr.drawPolyline([QPointF(4.0, 10.0), QPointF(8.0, 6.0), QPointF(12.0, 10.0)])
            else:
                pr.drawPolyline([QPointF(4.0, 6.0), QPointF(8.0, 10.0), QPointF(12.0, 6.0)])
            pr.end()
            self.toggle_btn.setIcon(QIcon(pm))
    except Exception:
        pass
    try:
        lang = 'ru'
        try:
            w = self.window()
            lang = str(getattr(w, '_lang', 'ru') or 'ru').lower()
        except Exception:
            pass
        if lang.startswith('ru'):
            self.toggle_btn.setToolTip('\u0420\u0430\u0437\u0432\u0435\u0440\u043d\u0443\u0442\u044c \u0433\u0440\u0443\u043f\u043f\u0443' if self.group.collapsed else '\u0421\u0432\u0435\u0440\u043d\u0443\u0442\u044c \u0433\u0440\u0443\u043f\u043f\u0443')
        else:
            self.toggle_btn.setToolTip('Expand group' if self.group.collapsed else 'Collapse group')
    except Exception:
        pass
    self.update_count()
'''

# Fix phantom top-level windows: do not reparent to None before deleteLater.
CLEAR_ZONES_SRC = r'''
def _clear_zones(self):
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
'''


# Fix phantom windows during relayout (drag/drop/rebuild): don't setParent(None).
DROPGRID_INIT_SRC = r'''
def __init__(self, zone_id: str, columns: int, parent=None):
    super(DropGrid, self).__init__(parent)
    self.zone_id = zone_id
    self.columns = columns
    self.cards = []
    self._last_size = 0
    self._last_spacing = -1
    self._placeholder = None
    self._placeholder_index = None
    self.setObjectName('dropgrid')
    self.setAcceptDrops(True)
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QSizePolicy, QGridLayout
    except Exception:
        from PySide6.QtWidgets import QSizePolicy, QGridLayout
        Qt = None
    self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
    self.layout_ = QGridLayout(self)
    try:
        if Qt is not None:
            self.layout_.setAlignment(Qt.AlignCenter)
    except Exception:
        pass
    self._apply_spacing_for_size(96)
    # Invisible square-cell grid: no spacing, no outer margins. Cards are
    # centred inside cells with an inset applied to the card size itself.
    self.layout_.setSpacing(0)
    self.layout_.setContentsMargins(0, 0, 0, 0)
'''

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
    try:
        from PySide6.QtCore import Qt
        self.layout_.setAlignment(Qt.AlignLeft | Qt.AlignTop)
    except Exception:
        pass
    for idx, widget in enumerate(items):
        try:
            from PySide6.QtCore import Qt
            self.layout_.addWidget(widget, idx // self.columns, idx % self.columns, Qt.AlignCenter)
        except Exception:
            self.layout_.addWidget(widget, idx // self.columns, idx % self.columns)
    self.layout_.invalidate()
'''

# Reduce flicker/phantom windows during rebuild after download.
REBUILD_ZONES_SRC = r'''
def _rebuild_zones(self):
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

START_CARD_DRAG_SRC = r"""
def start_card_drag(self, card, global_pos=None, *args, **kwargs):
    try:
        try:
            from PySide6.QtCore import QPoint
        except Exception:
            pass
        try:
            from PySide6.QtGui import QCursor
        except Exception:
            QCursor = None
        if global_pos is None:
            try:
                if QCursor is not None:
                    global_pos = QCursor.pos()
            except Exception:
                global_pos = None
        # If global_pos looks like an event, extract.
        try:
            if global_pos is not None and hasattr(global_pos, 'globalPosition') and not hasattr(global_pos, 'x'):
                global_pos = global_pos.globalPosition().toPoint()
        except Exception:
            pass
        source_grid = None
        try:
            for gw in list(getattr(self, 'group_widgets', {}).values()):
                g = getattr(gw, 'grid', None)
                if g is not None and card in list(getattr(g, 'cards', [])):
                    source_grid = g
                    break
        except Exception:
            source_grid = None
        if source_grid is None:
            try:
                bw = getattr(self, 'buffer_widget', None)
                if bw is not None and getattr(bw, 'grid', None) is not None and card in list(getattr(bw.grid, 'cards', [])):
                    source_grid = bw.grid
            except Exception:
                pass
        if source_grid is None:
            try:
                source_grid = card.parentWidget()
            except Exception:
                source_grid = None
        if source_grid is None:
            return
        try:
            source_index = list(source_grid.cards).index(card)
        except Exception:
            source_index = 0
        try:
            offset = global_pos - card.mapToGlobal(QPoint(0, 0))
        except Exception:
            try:
                offset = QPoint(0, 0)
            except Exception:
                offset = global_pos
        cards = [card]
        source_indices = [source_index]
        try:
            selected = set(getattr(self, '_selected_cells', None) or [])
            card_idx = getattr(getattr(card, 'cell', None), 'index', None)
            if card_idx is not None and card_idx in selected and len(selected) >= 2:
                picked = []
                for i, c in enumerate(list(getattr(source_grid, 'cards', []))):
                    try:
                        ci = getattr(getattr(c, 'cell', None), 'index', None)
                    except Exception:
                        ci = None
                    if ci in selected:
                        picked.append((i, c, ci))
                if len(picked) >= 2 and any(c is card for _, c, _ in picked):
                    cards = [c for _, c, _ in picked]
                    source_indices = [i for i, _, _ in picked]
        except Exception:
            cards = [card]
            source_indices = [source_index]
        session = {
            'card': card,
            'cards': list(cards),
            'source_grid': source_grid,
            'source_index': source_index,
            'source_indices': list(source_indices),
            'offset': offset,
            'target_grid': source_grid,
            'target_pos': source_index,
        }
        self._drag_session = session
        try:
            for c in cards:
                try:
                    c.setProperty('dragging', True)
                    c.style().unpolish(c); c.style().polish(c)
                    c.raise_()
                except Exception:
                    pass
            card.raise_()
        except Exception:
            pass
        try:
            QApplication.instance().installEventFilter(self)
        except Exception:
            pass
    except Exception:
        try:
            self._drag_session = None
        except Exception:
            pass
"""

COMMIT_CARD_DROP_SRC = r"""
def _commit_card_drop(self, card, source_grid, target_grid, target_pos, cards=None, session=None):
    try:
        if session is None:
            session = getattr(self, '_drag_session', None) or {}
        if cards is None:
            cards = session.get('cards') if isinstance(session, dict) else None
        if not cards:
            cards = [card] if card is not None else []
        if not cards or source_grid is None or target_grid is None:
            return
        # Determine zone ids
        src_zone = getattr(source_grid, 'zone_id', None)
        tgt_zone = getattr(target_grid, 'zone_id', None)
        # Normalize buffer id comparisons
        _buf = '__buffer__'
        try:
            _buf = BUFFER_ID
        except Exception:
            _buf = '__buffer__'
        def _is_buffer(z):
            try:
                if z == '__buffer__' or str(z) == '__buffer__':
                    return True
            except Exception:
                pass
            try:
                return z == _buf
            except Exception:
                return False
        # Resolve model lists
        def _zone_list(z):
            if _is_buffer(z):
                return self.buffer_items
            for g in getattr(self, 'groups', []):
                if getattr(g, 'id', None) == z:
                    return g.items
            return None
        src_list = _zone_list(src_zone)
        tgt_list = _zone_list(tgt_zone)
        # Build move items (indices in model) in source order
        # Map cards -> cell indices
        move_cards = []
        seen = set()
        for c in cards:
            try:
                ci = getattr(getattr(c, 'cell', None), 'index', None)
            except Exception:
                ci = None
            if ci is None or id(c) in seen:
                continue
            seen.add(id(c))
            move_cards.append((c, ci))
        if not move_cards:
            return
        moving_indices = [ci for _, ci in move_cards]
        moving_set = set(moving_indices)

        # Fallback: if model lists missing, just rebuild visuals by moving widgets
        if src_list is None or tgt_list is None:
            # Simple visual move fallback
            try:
                for c, _ in move_cards:
                    try:
                        if c in source_grid.cards:
                            source_grid.cards.remove(c)
                    except Exception:
                        pass
                    try:
                        target_grid.insert_widget(c, min(max(0, target_pos), len(target_grid.cards)))
                        target_pos += 1
                    except Exception:
                        pass
                try:
                    source_grid.relayout()
                except Exception:
                    pass
                try:
                    target_grid.relayout()
                except Exception:
                    pass
            except Exception:
                pass
            return

        # Compute adjusted target_pos when same list
        # target_pos is index in target_grid cards (visual). Use it as model insert index.
        insert_at = max(0, int(target_pos))
        if src_list is tgt_list:
            # Remove count of moved items that were before insert_at in the visual order
            # Need to map visual positions to model items; easier use source_indices from session if available
            src_indices = session.get('source_indices') if isinstance(session, dict) else None
            if src_indices:
                before = sum(1 for si in src_indices if si < insert_at)
                insert_at = insert_at - before
            else:
                # conservative
                pass
        # Remove moving indices from source list (all occurrences)
        # Preserve the order as they appear in src_list
        ordered_moving = [x for x in src_list if x in moving_set]
        # Also include any not found in src_list but present in moving_indices (defensive)
        for mi in moving_indices:
            if mi not in ordered_moving and mi in moving_set:
                # keep only those that were actually in src_list; skip ghosts
                pass
        # Remove
        try:
            src_list[:] = [x for x in src_list if x not in moving_set]
        except Exception:
            # manual
            i = 0
            while i < len(src_list):
                if src_list[i] in moving_set:
                    src_list.pop(i)
                else:
                    i += 1

        # Clamp insert_at for target list
        if src_list is tgt_list:
            tgt_list_now = src_list
        else:
            tgt_list_now = tgt_list
        insert_at = max(0, min(insert_at, len(tgt_list_now)))

        # Insert in preserved order
        for j, mi in enumerate(ordered_moving):
            tgt_list_now.insert(insert_at + j, mi)

        # Clear selection on successful non-restore drop.
        try:
            self._selected_cells = set()
        except Exception:
            pass

        # Rebuild UI
        try:
            self._rebuild_zones()
        except Exception:
            # Fallback: minimal relayout
            try:
                source_grid.relayout()
            except Exception:
                pass
            try:
                target_grid.relayout()
            except Exception:
                pass
    except Exception:
        try:
            self._rebuild_zones()
        except Exception:
            pass
"""

FINISH_CARD_DRAG_SRC = r"""
def _finish_card_drag(self, global_pos):
    session = getattr(self, '_drag_session', None)
    if not session:
        return
    try:
        QApplication.instance().removeEventFilter(self)
    except Exception:
        pass
    card = session.get('card')
    cards = session.get('cards') or ([card] if card is not None else [])
    source_grid = session.get('source_grid')
    over_grid = self._drag_target_grid(global_pos)
    target_grid = over_grid or session.get('target_grid') or source_grid
    # Hide placeholders before measuring position.
    try:
        for gw in self.group_widgets.values():
            gw.grid.hide_placeholder()
    except Exception:
        pass
    try:
        if self.buffer_widget:
            self.buffer_widget.grid.hide_placeholder()
    except Exception:
        pass
    # Buffer-area fallback when over_grid is None (map global pos into buffer_widget rect if visible).
    try:
        if over_grid is None:
            bw = getattr(self, 'buffer_widget', None)
            if bw is not None and bw.isVisible():
                br = bw.grid if getattr(bw, 'grid', None) is not None else bw
                # check rect of buffer grid/widget
                rect_widget = bw.grid if getattr(bw, 'grid', None) is not None else bw
                top_left = rect_widget.mapToGlobal(rect_widget.rect().topLeft())
                rect = rect_widget.rect().translated(top_left)
                # QRect doesn't have translated(QPoint) returning QRect in all cases; build manually
                try:
                    from PySide6.QtCore import QRect, QPoint as _QPoint
                    gtl = rect_widget.mapToGlobal(_QPoint(0, 0))
                    gr = QRect(gtl.x(), gtl.y(), rect_widget.width(), rect_widget.height())
                    if gr.contains(global_pos):
                        target_grid = bw.grid
                        over_grid = bw.grid
                except Exception:
                    # fallback: simple bounds
                    gtl = rect_widget.mapToGlobal(QPoint(0, 0))
                    if (gtl.x() <= global_pos.x() <= gtl.x() + rect_widget.width() and
                        gtl.y() <= global_pos.y() <= gtl.y() + rect_widget.height()):
                        target_grid = bw.grid
                        over_grid = bw.grid
    except Exception:
        pass
    if over_grid is not None:
        try:
            local = target_grid.mapFromGlobal(global_pos)
            target_pos = target_grid._insert_index(local)
        except Exception:
            target_pos = session.get('target_pos', session.get('source_index', 0))
    else:
        target_pos = session.get('target_pos', session.get('source_index', 0))
    # Clear dragging style on all dragged cards.
    try:
        for c in cards:
            try:
                c.setProperty("dragging", False)
                c.style().unpolish(c)
                c.style().polish(c)
            except Exception:
                pass
    except Exception:
        pass
    self._drag_session = None
    try:
        self._commit_card_drop(card, source_grid, target_grid, target_pos, cards=cards, session=session)
    except TypeError:
        # fallback for unexpected signature
        self._commit_card_drop(card, source_grid, target_grid, target_pos)
"""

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
    # With the invisible cell grid, the step between cards is the cell size,
    # not card + spacing (spacing is zero and cards are centred in cells).
    cell = int(getattr(self, '_cell', 0) or 0)
    step_x = cell if cell > 0 else card_w + spacing
    step_y = step_x

    total_rows = (len(self.cards) + cols - 1) // cols
    content_bottom = top + total_rows * step_y - (step_y - card_h)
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
    return min(len(self.cards), row_start + insert_col)
'''


# RMB click on card triggers rename (replaces old relink-file dialog).
# Extended: double-click LMB toggles selection; selection-mode click toggles; RMB clears selection.
MOUSE_RELEASE_SRC = r"""
def mouseReleaseEvent(self, event):
    try:
        import time
        win = self.window()
        if win is not None and not hasattr(win, '_selected_cells'):
            try:
                win._selected_cells = set()
            except Exception:
                pass
        selected = set()
        try:
            selected = set(getattr(win, '_selected_cells', None) or [])
        except Exception:
            selected = set()
        if not self._moved:
            idx = None
            try:
                idx = getattr(self.cell, 'index', None)
            except Exception:
                idx = None
            if event.button() == Qt.LeftButton and idx is not None:
                now = time.monotonic()
                last_ts = float(getattr(self, '_last_click_ts', 0.0) or 0.0)
                last_idx = getattr(self, '_last_click_index', None)
                is_double = (last_idx == idx and (now - last_ts) <= 0.35)
                self._last_click_ts = now
                self._last_click_index = idx
                if is_double:
                    # Double-click: force-select (starts selection mode).
                    selected.add(idx)
                    try:
                        win._selected_cells = set(selected)
                    except Exception:
                        pass
                    try:
                        self.setProperty('selected', True)
                        self.setStyleSheet("QFrame#card{border: 2px solid #5865f2; border-radius: 6px; background: rgba(88, 101, 242, 0.18);}")
                        self.style().unpolish(self); self.style().polish(self); self.update()
                    except Exception:
                        pass
                else:
                    if len(selected) > 0:
                        # Selection mode active: single click toggles this card.
                        if idx in selected:
                            selected.discard(idx)
                            new_state = False
                        else:
                            selected.add(idx)
                            new_state = True
                        try:
                            win._selected_cells = set(selected)
                        except Exception:
                            pass
                        try:
                            self.setProperty('selected', bool(new_state))
                            if new_state:
                                self.setStyleSheet("QFrame#card{border: 2px solid #5865f2; border-radius: 6px; background: rgba(88, 101, 242, 0.18);}")
                            else:
                                self.setStyleSheet("")
                            self.style().unpolish(self); self.style().polish(self); self.update()
                        except Exception:
                            pass
                    else:
                        # No selection mode: just record timestamp for double-click detection.
                        pass
            elif event.button() == Qt.RightButton:
                if len(selected) > 0:
                    # Clear ALL selections; do NOT rename.
                    try:
                        win._selected_cells = set()
                    except Exception:
                        pass
                    try:
                        # Clear visuals on all known cards.
                        for gw in list(getattr(win, 'group_widgets', {}).values()):
                            try:
                                for c in list(getattr(gw.grid, 'cards', [])):
                                    try:
                                        c._apply_selected_style(False)
                                    except Exception:
                                        try:
                                            c.setProperty('selected', False)
                                            c.setStyleSheet('')
                                            c.style().unpolish(c); c.style().polish(c)
                                        except Exception:
                                            pass
                            except Exception:
                                pass
                        bw = getattr(win, 'buffer_widget', None)
                        if bw is not None:
                            try:
                                for c in list(getattr(bw.grid, 'cards', [])):
                                    try:
                                        c._apply_selected_style(False)
                                    except Exception:
                                        try:
                                            c.setProperty('selected', False)
                                            c.setStyleSheet('')
                                            c.style().unpolish(c); c.style().polish(c)
                                        except Exception:
                                            pass
                            except Exception:
                                pass
                    except Exception:
                        pass
                else:
                    # Normal rename behavior.
                    try:
                        self.clicked.emit(self.cell.index)
                    except Exception:
                        pass
    except Exception:
        # Fallback to original behavior.
        try:
            if (not self._moved) and event.button() == Qt.RightButton:
                self.clicked.emit(self.cell.index)
        except Exception:
            pass
    self._drag_start = None
    try:
        super().mouseReleaseEvent(event)
    except Exception:
        try:
            QFrame.mouseReleaseEvent(self, event)
        except Exception:
            pass
"""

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
            self.status.showMessage("╨Ъ╨░╤А╤В╨╛╤З╨║╨░ ╨╜╨╡ ╨▓ ╨│╤А╤Г╨┐╨┐╨╡ тАФ ╨┐╨╡╤А╨╡╨╕╨╝╨╡╨╜╨╛╨▓╨░╨╜╨╕╨╡ ╨┤╨╛╤Б╤В╤Г╨┐╨╜╨╛ ╤В╨╛╨╗╤М╨║╨╛ ╨┤╨╗╤П ╨║╨░╤А╤В╨╛╤З╨╡╨║ ╨▓ ╨│╤А╤Г╨┐╨┐╨╡")
            return
        src = Path(cell.image) if getattr(cell, 'image', None) else None
        if src is None or not src.exists():
            QMessageBox.warning(self, "╨Я╨╡╤А╨╡╨╕╨╝╨╡╨╜╨╛╨▓╨░╤В╤М", f"╨д╨░╨╣╨╗ ╨╜╨╡ ╨╜╨░╨╣╨┤╨╡╨╜:\n{cell.image}")
            return
        prefill = (getattr(cell.tag, 'name', '') or src.stem)
        from PySide6.QtWidgets import QInputDialog
        new_name, ok = QInputDialog.getText(self, "╨Я╨╡╤А╨╡╨╕╨╝╨╡╨╜╨╛╨▓╨░╤В╤М", "╨Э╨╛╨▓╨╛╨╡ ╨╕╨╝╤П:", text=prefill)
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
            self.status.showMessage(f"╨Я╨╡╤А╨╡╨╕╨╝╨╡╨╜╨╛╨▓╨░╨╜╨╛: {dst.name}")
        except Exception as e:
            try:
                QMessageBox.warning(self, "╨Я╨╡╤А╨╡╨╕╨╝╨╡╨╜╨╛╨▓╨░╤В╤М", f"╨Э╨╡ ╤Г╨┤╨░╨╗╨╛╤Б╤М ╨┐╨╡╤А╨╡╨╕╨╝╨╡╨╜╨╛╨▓╨░╤В╤М:\n{e}")
            except Exception:
                pass
    except Exception as e:
        try:
            QMessageBox.warning(self, "╨Я╨╡╤А╨╡╨╕╨╝╨╡╨╜╨╛╨▓╨░╤В╤М", f"╨Ю╤И╨╕╨▒╨║╨░ ╨┐╨╡╤А╨╡╨╕╨╝╨╡╨╜╨╛╨▓╨░╨╜╨╕╤П:\n{e}")
        except Exception:
            pass
'''

# Fix phantom windows: CardWidget created QLabel() without parent (top-level flash).
# + selection helpers: timestamp for double-click detection (no mouseDoubleClickEvent in backup).
CARDWIDGET_INIT_SRC = r'''
def __init__(self, cell, size=96, show_name=True, parent=None):
    QFrame.__init__(self, parent)
    self.cell = cell
    self.setObjectName("card")
    self.setCursor(Qt.OpenHandCursor)
    try:
        self.setToolTip(str(cell.tag.full))
    except Exception:
        try:
            self.setToolTip(str(cell.tag.caption))
        except Exception:
            pass
    self.setAttribute(Qt.WA_AcceptTouchEvents, True)
    self.setAttribute(Qt.WA_Hover, True)
    self._drag_start = None
    self._moved = False
    self._last_click_ts = 0.0
    self._last_click_index = None
    self._size = size
    self._number_visible = False
    self._show_name = bool(show_name)
    self._movie = None
    self._anim_mode = 'hover'
    self._hovered = False
    self._in_anim_apply = False

    def _show_static():
        self._in_anim_apply = True
        try:
            self.set_square(self._size)
        finally:
            self._in_anim_apply = False

    def _apply_anim_mode(mode, play=False):
        self._anim_mode = mode
        m = getattr(self, '_movie', None)
        if m is not None:
            try:
                m.stop()
            except Exception:
                pass
            self._movie = None
            self._on_anim_frame = None
        path = str(getattr(getattr(self, 'cell', None), 'image', '') or '')
        if not path.lower().endswith('.gif') or mode == 'off':
            _show_static()
            return
        try:
            from PySide6.QtGui import QMovie
            from PySide6.QtCore import QSize
            m = QMovie(path)
            side_size = max(16, int(getattr(self, '_size', 0)))
            margin = 2 if side_size < 48 else 3
            caption_h = (10 if side_size < 72 else 16) if side_size >= 40 else 0
            target = QSize(max(1, side_size - margin * 2), max(1, side_size - margin * 2 - caption_h))
            win = self.window()
            cache = getattr(win, '_pixmap_cache', None) if win is not None else None
            if cache is None and win is not None:
                cache = {}
                win._pixmap_cache = cache

            def _on_anim_frame():
                try:
                    raw = m.currentPixmap()
                    if raw.isNull():
                        return
                    key = (path + '#anim' + str(m.currentFrameNumber()), target.width(), target.height())
                    pm = cache.get(key) if cache is not None else None
                    if pm is None:
                        pm = raw.scaled(target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                        if cache is not None:
                            if len(cache) >= 512:
                                cache.clear()
                            cache[key] = pm
                    self.image_label.setPixmap(pm)
                except Exception:
                    pass

            m.frameChanged.connect(_on_anim_frame)
            self._movie = m
            self._on_anim_frame = _on_anim_frame
            if play:
                m.start()
                _on_anim_frame()
            else:
                _show_static()
        except Exception:
            _show_static()

    self._show_static = _show_static
    self._apply_anim_mode = _apply_anim_mode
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
            win.status.showMessage("╨Ш╨╝╨┐╨╛╤А╤В╨╕╤А╨╛╨▓╨░╨╜╨╛ ╤Д╨░╨╣╨╗╨╛╨▓: " + str(n))
        except Exception:
            pass
"""


APPLY_CARD_SIZES_SRC = r'''
def _apply_card_sizes(self) -> None:
    if getattr(self, '_applying_card_sizes', False):
        return
    if not self.cards or self.width() <= 0:
        return
    cols = max(1, self.columns)
    width = self.width()

    # Keep the existing scrollbar-stabilisation logic (with hysteresis) so the
    # bar cannot oscillate when the grid grows/shrinks.
    try:
        from PySide6.QtWidgets import QScrollArea, QStyle
        sa = None
        w = self
        for _ in range(4):
            p = w.parentWidget() if w is not None else None
            if p is None:
                break
            if isinstance(p, QScrollArea):
                sa = p
                break
            w = p
        if sa is not None:
            extent = int(sa.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent))
            viewport_h = max(0, int(sa.viewport().height()))
            viewport_w = max(0, int(sa.viewport().width()))
            sb = sa.verticalScrollBar()
            sb_visible = bool(sb is not None and sb.isVisible())
            if extent <= 0 or viewport_h <= 0:
                raise RuntimeError('skip-scrollbar-stabilization')

            def _metrics_for_width(ww):
                ww = max(1, int(ww))
                cell = max(1, ww // cols)
                inset = 2
                size = max(16, min(180, cell - 2 * inset))
                ph = getattr(self, '_placeholder', None)
                ph_index = getattr(self, '_placeholder_index', None)
                total_items = len(self.cards) + (1 if (ph is not None and ph_index is not None and ph.isVisible()) else 0)
                rows = max(1, (total_items + cols - 1) // cols)
                return cell, size, rows * cell

            base = min(int(self.width()), viewport_w) if viewport_w > 0 else int(self.width())
            base = max(1, int(base))
            reserve = bool(getattr(self, '_cs_sb_reserve', False))
            need_full = _metrics_for_width(base)[2]
            if reserve:
                if need_full <= max(0, viewport_h - 8):
                    reserve = False
            else:
                if need_full > viewport_h + 8:
                    reserve = True
            self._cs_sb_reserve = reserve
            if sb_visible:
                width = base
            else:
                width = max(1, base - extent) if reserve else base
    except Exception:
        pass

    prev_size = self._last_size
    cell = max(1, int(width) // cols)
    inset = 2
    size = max(16, min(180, cell - 2 * inset))
    if size == prev_size and cell == getattr(self, '_last_cell', 0):
        return

    self._applying_card_sizes = True
    try:
        self._last_size = size
        self._last_cell = cell
        self._cell = cell
        self._inset = inset
        self.layout_.setSpacing(0)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        # Square invisible cells: force exact column/row extents, then centre
        # the smaller card widget in each cell.
        try:
            rows = max(1, (len(self.cards) + cols - 1) // cols)
            # QGridLayout keeps stale column/row definitions after the column
            # count changes. Reset unused ones to 0, otherwise they inflate the
            # grid and cards overlap when the columns are reduced.
            for i in range(max(cols, self.layout_.columnCount())):
                self.layout_.setColumnMinimumWidth(i, cell if i < cols else 0)
            for r in range(max(rows, self.layout_.rowCount())):
                self.layout_.setRowMinimumHeight(r, cell if r < rows else 0)
        except Exception:
            pass
        if size != prev_size:
            for card in self.cards:
                card.set_square(size)
        self.layout_.activate()
    finally:
        self._applying_card_sizes = False
'''


SET_COLUMNS_SRC = r'''
def set_columns(self, n: int) -> None:
    new_columns = max(1, int(n))
    if new_columns == self.columns:
        return
    self.columns = new_columns
    self._last_size = 0
    self._last_spacing = -1
    self.relayout()
    self._apply_card_sizes()
'''



MAINWINDOW_INIT_SRC = r'''
def __init__(self):
    super(MainWindow, self).__init__()
    self.setWindowTitle('Emoji Sorter')
    self.resize(1180, 820)
    self._center_on_screen()
    self.tags = []
    self.cells = {}
    self.files = []
    self.overrides = {}
    self.thresholds = {}
    self.groups = []
    self.buffer_items = []
    self.group_widgets = {}
    self.buffer_widget = None
    self._group_counter = 0
    self._tags_text = ''
    self.show_names = True
    self._download_thread = None
    self._download_worker = None
    self._lang = 'ru'
    self._anim_mode = 'hover'

    def _anim_icon(mode, size=16):
        from PySide6.QtGui import QPixmap, QPainter, QColor, QIcon, QPolygonF
        from PySide6.QtCore import QPointF, QRectF
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        try:
            p.setRenderHint(QPainter.Antialiasing, True)
            p.scale(float(size) / 24.0, float(size) / 24.0)
            p.setPen(Qt.NoPen)
            if mode == 'always':
                p.setBrush(QColor('#7fb0ff'))
                p.drawPolygon(QPolygonF([QPointF(6, 4.5), QPointF(20, 12), QPointF(6, 19.5)]))
            elif mode == 'hover':
                p.setBrush(QColor('#7fb0ff'))
                p.drawPolygon(QPolygonF([QPointF(5, 3), QPointF(5, 18), QPointF(9, 14), QPointF(12, 20), QPointF(15, 18.6), QPointF(12, 12.8), QPointF(18, 12.8)]))
                p.drawPolygon(QPolygonF([QPointF(17.2, 2.5), QPointF(18.1, 5.2), QPointF(20.8, 6.1), QPointF(18.1, 7), QPointF(17.2, 9.7), QPointF(16.3, 7), QPointF(13.6, 6.1), QPointF(16.3, 5.2)]))
            else:
                p.setBrush(QColor('#c8ccd4'))
                p.drawRoundedRect(QRectF(7, 5, 3.5, 14), 1.2, 1.2)
                p.drawRoundedRect(QRectF(13.5, 5, 3.5, 14), 1.2, 1.2)
        finally:
            p.end()
        return QIcon(pm)

    def _apply_anim_mode():
        mode = getattr(self, '_anim_mode', 'hover')
        btn = getattr(self, 'anim_mode_btn', None)
        if btn is not None:
            try:
                btn.setIcon(_anim_icon(mode, 18))
                btn.setToolTip(self._t('anim_' + mode))
            except Exception:
                pass
        cards = []
        try:
            from PySide6.QtWidgets import QWidget as _AnimQWidget
            cards = [w for w in self.findChildren(_AnimQWidget)
                     if str(w.objectName() or '') == 'card' and hasattr(w, '_apply_anim_mode')]
        except Exception:
            cards = []
        visible = set()
        if mode == 'always':
            for c in cards:
                try:
                    if c.isVisible() and not c.visibleRegion().isEmpty():
                        visible.add(id(c))
                except Exception:
                    pass
        for c in cards:
            try:
                fn = getattr(c, '_apply_anim_mode', None)
                if fn is not None:
                    fn(mode, id(c) in visible)
            except Exception:
                pass

    def _cycle_anim_mode():
        order = ['hover', 'off', 'always']
        try:
            idx = order.index(getattr(self, '_anim_mode', 'hover'))
        except Exception:
            idx = 0
        self._anim_mode = order[(idx + 1) % len(order)]
        try:
            self._apply_anim_mode()
        except Exception:
            pass
        try:
            self._save_session(reason='manual', show_status=False)
        except Exception:
            pass

    self._anim_icon = _anim_icon

    from PySide6.QtWidgets import QLabel
    self._glass_tip = QLabel(None)
    self._glass_tip.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput)
    self._glass_tip.setAttribute(Qt.WA_TranslucentBackground, True)
    self._glass_tip.setObjectName('glassTip')
    self._tip_anchor = None

    def _make_tip_pixmap(text):
        from PySide6.QtGui import QPixmap, QPainter, QColor, QPen, QFontMetrics, QFont
        from PySide6.QtCore import QRectF
        txt = str(text)
        font = QFont('Segoe UI', 9)
        fm = QFontMetrics(font)
        w = fm.horizontalAdvance(txt) + 20
        h = fm.height() + 10
        pm = QPixmap(w + 6, h + 6)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 90))
        p.drawRoundedRect(QRectF(2, 3, w + 2, h + 2), 7, 7)
        p.setBrush(QColor(46, 50, 58, 215))
        p.setPen(QPen(QColor(255, 255, 255, 45), 1))
        p.drawRoundedRect(QRectF(1, 1, w + 4, h + 4), 7, 7)
        p.setPen(QColor('#f2f3f5'))
        p.setFont(font)
        p.drawText(QRectF(1, 1, w + 4, h + 4), Qt.AlignCenter, txt)
        p.end()
        return pm

    self._make_tip_pixmap = _make_tip_pixmap
    try:
        from PySide6.QtCore import QTimer
        self._tip_timer = QTimer(self)
        self._tip_timer.setSingleShot(True)
        self._tip_timer.timeout.connect(self._glass_tip.hide)
    except Exception:
        self._tip_timer = None

    self._apply_anim_mode = _apply_anim_mode
    self._cycle_anim_mode = _cycle_anim_mode

    self._I18N = {
        'ru': {
            'download': 'Загрузить',
            'apply': 'Применить',
            'clear': 'Удалить файлы',
            'add_group': 'Добавить группу',
            'hide_buffer': 'Скрыть буфер',
            'show_buffer': 'Показать буфер',
            'open_folder': 'Открыть папку',
            'clear_list': 'Стереть',
            'placeholder': '<:name:id> или <a:name:id>',
            'size': 'Размер:',
            'waiting': 'Ожидание',
            'cells_per_row': 'Ячеек в строке:',
            'drag_hint': 'Перетаскивайте эмодзи между группами и буфером',
            'ready': 'Готово. Вставьте ID эмодзи и нажмите "Применить".',
            'group_n': 'Группа {n}',
            'group': 'Группа',
            'buffer': 'Буфер',
            'buffer_count': '{n} в буфере',
            'group_count': '{n} шт.{hidden}',
            'hidden_suffix': ' (скрыто)',
            'copy': 'Копировать',
            'delete': 'Удалить',
            'rename': 'Переименовать',
            'duplicate': 'Дублировать',
            'show': 'Показать',
            'hide': 'Скрыть',
            'buffer_columns': 'Колонки буфера',
            'group_deleted': 'Группа удалена, её эмодзи перемещены в буфер',
            'added_group': 'Добавлена {name}',
            'nothing_reset': 'Нечего сбрасывать: сначала разберите скриншоты',
            'reset_done': 'Сброс выполнен: все элементы в одной группе',
            'copied_tags': 'Скопированы теги: {n} — группа «{name}»',
            'cache_cleared': 'Кэш и карточки очищены',
            'clear_cache_title': 'Удалить файлы',
            'clear_cache_confirm': 'Удалить скачанный кэш и все карточки/группы?\nЭто действие нельзя отменить.',
            'wait_download': 'Дождитесь завершения загрузки',
            'downloading_already': 'Загрузка уже выполняется',
            'err_paste': 'Ошибка: вставьте ID или теги эмодзи',
            'err_no_ids': 'Ошибка: не найдено ни одного ID/тега',
            'downloading': 'Загрузка: {done} / {total}',
            'downloading_emojis': 'Загрузка эмодзи: {done} / {total}',
            'downloaded': 'Загружено {n}',
            'downloaded_colon': 'Загружено: {n}',
            'errors': ', ошибок: {n}',
            'no_emojis_rename': 'В этой группе нет эмодзи для переименования',
            'rename_title': 'Переименовать эмодзи в группе',
            'template_label': 'Шаблон имени',
            'template_help': 'Токены: (N) / (NN) / (NNN) — номер по порядку (с 1), [name] — текущее имя.',
            'rename_btn': 'Переименовать',
            'cancel': 'Отмена',
            'template_empty': 'Шаблон пустой',
            'cannot_create_folder': 'Не удалось создать папку:\n',
            'no_file': 'Нет файла: ',
            'renamed': 'Переименовано: {n}',
            'preview': 'Предпросмотр:\n',
            'and_more': '... и ещё ',
            'group_folder': 'Папка группы',
            'cannot_open_folder': 'Не удалось открыть папку:\n',
            'downloads_folder': 'Папка загрузок',
            'session_load_error': 'Ошибка загрузки сессии: ',
            'session_restored': 'Сессия восстановлена — элементов: {n}',
            'session_restore_failed': 'Не удалось восстановить сессию: ',
            'session_save_failed': 'Не удалось сохранить сессию: ',
            'session_saved': 'Сессия сохранена (Ctrl+S)',
            'session_autosaved': 'Сессия автосохранена',
            'relink_error': 'Ошибка: ',
            'relink_changed': 'Тег ячейки {n} изменён',
            'relink_swapped': 'Ячейки {a} и {b} поменяны местами',
            'find_title': 'Поиск по имени',
            'find_prompt': 'Имя карточки:',
            'anim_always': 'Анимация: Всегда',
            'anim_hover': 'Анимация: Наведение',
            'anim_off': 'Анимация: Выключить',
            'window_title': 'Emoji Sorter'
        },
        'en': {
            'download': 'Download',
            'apply': 'Apply',
            'clear': 'Delete files',
            'add_group': 'Add group',
            'hide_buffer': 'Hide buffer',
            'show_buffer': 'Show buffer',
            'open_folder': 'Open folder',
            'clear_list': 'Clear',
            'placeholder': '<:name:id> or <a:name:id>',
            'size': 'Size:',
            'waiting': 'Waiting',
            'cells_per_row': 'Cells per row:',
            'drag_hint': 'Drag emojis between groups and buffer',
            'ready': 'Ready. Paste emoji IDs and click "Apply".',
            'group_n': 'Group {n}',
            'group': 'Group',
            'buffer': 'Buffer',
            'buffer_count': '{n} in buffer',
            'group_count': '{n} pcs.{hidden}',
            'hidden_suffix': ' (hidden)',
            'copy': 'Copy',
            'delete': 'Delete',
            'rename': 'Rename',
            'duplicate': 'Duplicate',
            'show': 'Show',
            'hide': 'Hide',
            'buffer_columns': 'Buffer columns',
            'group_deleted': 'Group deleted, its emojis moved to buffer',
            'added_group': 'Added {name}',
            'nothing_reset': 'Nothing to reset: parse screenshots first',
            'reset_done': 'Reset done: all items in one group',
            'copied_tags': 'Copied tags: {n} — group "{name}"',
            'cache_cleared': 'Cache and cards cleared',
            'clear_cache_title': 'Delete files',
            'clear_cache_confirm': 'Delete downloaded cache files and all cards/groups?\nThis action cannot be undone.',
            'wait_download': 'Wait for download to finish',
            'downloading_already': 'Download is already running',
            'err_paste': 'Error: paste emoji IDs or tags',
            'err_no_ids': 'Error: no IDs/tags found',
            'downloading': 'Downloading: {done} / {total}',
            'downloading_emojis': 'Downloading emojis: {done} / {total}',
            'downloaded': 'Downloaded {n}',
            'downloaded_colon': 'Downloaded: {n}',
            'errors': ', errors: {n}',
            'no_emojis_rename': 'No emojis to rename in this group',
            'rename_title': 'Rename emojis in group',
            'template_label': 'Name template',
            'template_help': 'Tokens: (N) / (NN) / (NNN) — sequence number (from 1), [name] — current name.',
            'rename_btn': 'Rename',
            'cancel': 'Cancel',
            'template_empty': 'Template is empty',
            'cannot_create_folder': 'Could not create folder:\n',
            'no_file': 'No file: ',
            'renamed': 'Renamed: {n}',
            'preview': 'Preview:\n',
            'and_more': '... and ',
            'group_folder': 'Group folder',
            'cannot_open_folder': 'Could not open folder:\n',
            'downloads_folder': 'Downloads folder',
            'session_load_error': 'Session load error: ',
            'session_restored': 'Session restored — items: {n}',
            'session_restore_failed': 'Failed to restore session: ',
            'session_save_failed': 'Failed to save session: ',
            'session_saved': 'Session saved (Ctrl+S)',
            'session_autosaved': 'Session autosaved',
            'relink_error': 'Error: ',
            'relink_changed': 'Cell {n} tag changed',
            'relink_swapped': 'Cells {a} and {b} swapped',
            'find_title': 'Find by name',
            'find_prompt': 'Card name:',
            'anim_always': 'Animation: Always',
            'anim_hover': 'Animation: Hover',
            'anim_off': 'Animation: Off',
            'window_title': 'Emoji Sorter'
        }
    }

    def _t(key, **kw):
        try:
            lang = getattr(self, '_lang', 'ru') or 'ru'
            d = self._I18N.get(lang) or self._I18N.get('ru') or {}
            s = d.get(key)
            if s is None:
                s = (self._I18N.get('en') or {}).get(key, key)
            if kw:
                try:
                    return s.format(**kw)
                except Exception:
                    return s
            return s
        except Exception:
            return key
    self._t = _t

    def _detect_system_lang():
        try:
            from PySide6.QtCore import QLocale
            # prefer explicit ui languages
            try:
                langs = list(QLocale.system().uiLanguages() or [])
            except Exception:
                langs = []
            for l in langs:
                ll = str(l).lower()
                if ll.startswith('ru'):
                    return 'ru'
                if ll.startswith('en'):
                    return 'en'
            try:
                lang = QLocale.system().language()
                # QLocale.Language.Russian == 59 historically, but compare by name safely
                name = str(lang).lower()
                if 'russian' in name or str(int(lang)) == '59':
                    return 'ru'
            except Exception:
                pass
        except Exception:
            pass
        return 'en'
    self._detect_system_lang = _detect_system_lang

    def _save_session(reason='manual', show_status=True):
        try:
            files = []
            for p in list(getattr(self, 'files', []) or []):
                try:
                    ov = self.overrides.get(p, GridOverride())
                    ovd = ov.to_dict() if hasattr(ov, 'to_dict') else ov
                except Exception:
                    ovd = {}
                try:
                    th = self.thresholds.get(p, 28)
                except Exception:
                    th = 28
                files.append({'path': p, 'override': ovd, 'threshold': th})
            groups = [{"id": g.id, "name": g.name, "items": list(g.items), "collapsed": bool(getattr(g, "collapsed", False))} for g in list(getattr(self, 'groups', []) or [])]
            try:
                if getattr(self, '_buffer_visible', True):
                    sizes = self.workspace.sizes()
                    if len(sizes) == 2 and sizes[1] > 0:
                        self._buffer_width = sizes[1]
            except Exception:
                pass
            try:
                if hasattr(self, 'tags_edit'):
                    tags_text = self.tags_edit.toPlainText()
                else:
                    tags_text = getattr(self, '_tags_text', '')
            except Exception:
                tags_text = getattr(self, '_tags_text', '')
            try:
                cells = [self.cells[i].to_dict() for i in sorted(self.cells)]
            except Exception:
                cells = []
            data = storage.session_snapshot(
                files=files,
                tags_text=tags_text,
                cells=cells,
                groups=groups,
                buffer=list(getattr(self, 'buffer_items', []) or []),
                columns_slider=self.slider.value(),
                buffer_columns=self.buffer_slider.value(),
                buffer_visible=getattr(self, '_buffer_visible', True),
                buffer_width=getattr(self, '_buffer_width', 0),
                source_mode="download",
                archive_path="",
                last_archive_import="",
            )
            try:
                data['lang'] = getattr(self, '_lang', 'ru')
                data['anim_mode'] = getattr(self, '_anim_mode', 'hover')
            except Exception:
                pass
            err = storage.save_json(storage.session_path(), data)
            if err:
                try:
                    self.status.showMessage(self._t('session_save_failed') + str(err))
                except Exception:
                    pass
                return False
            try:
                if reason != 'close':
                    self._reset_autosave_timer()
            except Exception:
                pass
            if show_status:
                try:
                    import datetime as _dt_save
                    _ts = _dt_save.datetime.now().strftime('%H:%M:%S')
                except Exception:
                    _ts = ''
                try:
                    if reason == 'manual':
                        _msg = self._t('session_saved')
                        if _ts:
                            _msg = _msg + ' ' + _ts
                        self.status.showMessage(_msg)
                    else:
                        _msg = self._t('session_autosaved')
                        if _ts:
                            _msg = _msg + ' ' + _ts
                        self.status.showMessage(_msg)
                except Exception:
                    pass
            else:
                if reason == 'autosave':
                    try:
                        import datetime as _dt_save
                        _ts = _dt_save.datetime.now().strftime('%H:%M:%S')
                    except Exception:
                        _ts = ''
                    try:
                        _msg = self._t('session_autosaved')
                        if _ts:
                            _msg = _msg + ' ' + _ts
                        self.status.showMessage(_msg)
                    except Exception:
                        pass
            return True
        except Exception as e:
            try:
                self.status.showMessage(self._t('session_save_failed') + str(e))
            except Exception:
                pass
            return False

    def _reset_autosave_timer():
        try:
            t = getattr(self, '_autosave_timer', None)
            if t is not None:
                t.start(180000)
        except Exception:
            pass

    self._save_session = _save_session
    self._reset_autosave_timer = _reset_autosave_timer

    def _buffer_available_width():
        bw = getattr(self, 'buffer_widget', None)
        # Use the actual visible pane width; this is what the user resizes with splitter.
        try:
            if bw is not None:
                w = int(bw.width())
                # subtract small inner padding/frame reserve
                return max(1, w - 8)
        except Exception:
            pass
        return 1

    def _buffer_max_cols_for_width(av=None):
        if av is None:
            av = _buffer_available_width()
        min_card = 40
        spacing = 6
        margins = 12
        mx = int((max(1, int(av) - margins) + spacing) // (min_card + spacing))
        return max(1, min(40, mx))

    def _refresh_column_maxima():
        # Single source of truth for column maxima. No side-effect relayout loops.
        if getattr(self, '_refreshing_cols', False):
            return
        self._refreshing_cols = True
        try:
            sp = getattr(self, 'slider', None)
            if sp is not None and hasattr(sp, 'setMaximum'):
                # Keep main range consistent with _update_dynamic_ranges (fixed 8..40).
                mx = 40
                cur = int(sp.value())
                newv = max(8, min(mx, cur))
                sp.blockSignals(True)
                sp.setRange(8, mx)
                if newv != cur:
                    sp.setValue(newv)
                sp.blockSignals(False)
                # apply only when changed; do not recurse via dynamic ranges
                if newv != cur:
                    try:
                        for gw in self.group_widgets.values():
                            gw.grid.set_columns(newv)
                    except Exception:
                        pass
        except Exception:
            pass
        try:
            bsp = getattr(self, 'buffer_slider', None)
            if bsp is not None and hasattr(bsp, 'setMaximum'):
                av = _buffer_available_width()
                # Even a very narrow buffer (min width ~86px -> av ~46px) must
                # reduce columns so cards stay readable; do not skip the clamp.
                if av >= 40:
                    mx = _buffer_max_cols_for_width(av)
                else:
                    mx = 1
                cur = int(bsp.value())
                newv = min(cur, mx)
                bsp.blockSignals(True)
                bsp.setRange(1, mx)
                if newv != cur:
                    bsp.setValue(newv)
                bsp.blockSignals(False)
                if newv != cur:
                    try:
                        if hasattr(self, 'buffer_widget') and self.buffer_widget is not None:
                            self.buffer_widget.grid.set_columns(newv)
                    except Exception:
                        pass
        except Exception:
            pass
        finally:
            self._refreshing_cols = False
    self._buffer_available_width = _buffer_available_width
    self._buffer_max_cols_for_width = _buffer_max_cols_for_width
    self._refresh_column_maxima = _refresh_column_maxima

    self._build_ui()
    try:
        self._refresh_column_maxima()
    except Exception:
        pass
    try:
        from PySide6.QtCore import QTimer as _QTimer
        self._cols_watch = _QTimer(self)
        self._cols_watch.setInterval(150)
        def _watch_cols():
            try:
                if not getattr(self, '_buffer_visible', False):
                    return
                bsp = getattr(self, 'buffer_slider', None)
                bw = getattr(self, 'buffer_widget', None)
                if bsp is None or bw is None or not hasattr(self, '_buffer_max_cols_for_width'):
                    return
                mx = int(_buffer_max_cols_for_width())
                cur = int(bsp.value())
                if cur > mx:
                    bsp.blockSignals(True)
                    bsp.setRange(1, mx)
                    bsp.setValue(mx)
                    bsp.blockSignals(False)
                    try:
                        bw.grid.set_columns(mx)
                    except Exception:
                        pass
                else:
                    # keep range in sync with width
                    try:
                        if int(bsp.maximum()) != mx:
                            bsp.blockSignals(True)
                            bsp.setRange(1, mx)
                            bsp.setValue(min(cur, mx))
                            bsp.blockSignals(False)
                    except Exception:
                        pass
                # The spinbox value is the source of truth for the grid layout.
                # Several code paths set the value with signals blocked, so always
                # enforce that the actual grid uses the same number of columns.
                try:
                    _g = getattr(bw, 'grid', None)
                    if _g is not None and int(getattr(_g, 'columns', -1)) != cur:
                        _g.set_columns(cur)
                except Exception:
                    pass
                # Keep compact header readable when the pane is very narrow.
                try:
                    from PySide6.QtCore import Qt as _QtW
                    _w = int(bw.width())
                    _lt = getattr(self, '_buffer_columns_text_label', None)
                    if _lt is not None:
                        _full = getattr(self, '_buffer_columns_text_full', 'Колонки буфера')
                        _want = 'Кол.' if _w < 170 else _full
                        if str(_lt.text()) != _want:
                            _lt.setText(_want)
                    _cl = getattr(bw, 'count_label', None)
                    if _cl is not None and int(_cl.width()) > 0:
                        _txt = str(_cl.text() or '')
                        _fullc = getattr(self, '_buffer_count_full', '')
                        if 'в буфере' in _txt or 'in buffer' in _txt:
                            self._buffer_count_full = _txt
                            _fullc = _txt
                        if _fullc:
                            # Always show just the number: the full phrase is
                            # redundant and gets truncated on narrow panes.
                            import re as _re_count
                            _num = _re_count.match(r'\s*(\d+)', _fullc)
                            _want_c = _num.group(1) if _num else _fullc
                            if _txt != _want_c:
                                _cl.setText(_want_c)
                except Exception:
                    pass
            except Exception:
                pass
        self._cols_watch.timeout.connect(_watch_cols)
        self._cols_watch.start()
    except Exception:
        pass
    self._apply_system_theme()

    # Language toggle button (flag only) on the right side of the status bar.
    try:
        from PySide6.QtWidgets import QPushButton, QSizePolicy
        # Idempotent: reuse existing button if already created
        existing_lang = getattr(self, 'lang_btn', None)
        if existing_lang is not None:
            try:
                # remove from old layout/parent to avoid duplicates
                old_parent = existing_lang.parentWidget()
                old_lay = old_parent.layout() if old_parent is not None else None
                if old_lay is not None:
                    old_lay.removeWidget(existing_lang)
                # if it was already a permanent widget in a status bar, remove it too
                try:
                    _sb_old = self.statusBar()
                except Exception:
                    _sb_old = getattr(self, 'status', None)
                if _sb_old is not None and hasattr(_sb_old, 'removeWidget'):
                    try:
                        _sb_old.removeWidget(existing_lang)
                    except Exception:
                        pass
                existing_lang.setParent(None)
            except Exception:
                pass
        self.lang_btn = QPushButton('')
        self.lang_btn.setObjectName('langToggle')
        try:
            self.lang_btn.setFixedSize(36, 22)
        except Exception:
            try:
                self.lang_btn.setFixedWidth(36)
            except Exception:
                pass
        try:
            self.lang_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        except Exception:
            pass
        try:
            self.lang_btn.setStyleSheet('QPushButton#langToggle { padding: 0px; margin: 0px; border-radius: 4px; }')
        except Exception:
            pass
        def _set_lang_flag():
            try:
                from PySide6.QtGui import QPixmap, QColor, QPainter, QIcon
                from PySide6.QtCore import Qt, QSize
                lang = str(getattr(self, '_lang', 'ru')).lower()
                pm = QPixmap(24, 16)
                pm.fill(QColor('transparent'))
                pnt = QPainter(pm)
                try:
                    if lang.startswith('ru'):
                        pnt.fillRect(0, 0, 24, 6, QColor('#FFFFFF'))
                        pnt.fillRect(0, 6, 24, 5, QColor('#0039A6'))
                        pnt.fillRect(0, 11, 24, 5, QColor('#D52B1E'))
                    else:
                        # simple EN/US-style flag: white base + red stripes + blue canton
                        pnt.fillRect(0, 0, 24, 16, QColor('#FFFFFF'))
                        for i in range(0, 16, 4):
                            pnt.fillRect(0, i, 24, 2, QColor('#B22234'))
                        pnt.fillRect(0, 0, 10, 9, QColor('#3C3B6E'))
                    pnt.setPen(QColor('#666666'))
                    pnt.drawRect(0, 0, 23, 15)
                finally:
                    pnt.end()
                self.lang_btn.setIcon(QIcon(pm))
                self.lang_btn.setIconSize(QSize(24, 16))
                self.lang_btn.setText('')
            except Exception:
                # fallback text
                try:
                    self.lang_btn.setText('RU' if str(getattr(self,'_lang','ru')).lower().startswith('ru') else 'EN')
                except Exception:
                    pass
        self._set_lang_flag = _set_lang_flag
        try:
            self.lang_btn.setToolTip('RU / EN')
        except Exception:
            pass
        try:
            sb = None
            try:
                sb = self.statusBar()
            except Exception:
                sb = getattr(self, 'status', None)
            if sb is not None and hasattr(sb, 'addPermanentWidget'):
                # avoid duplicates before adding
                try:
                    sb.removeWidget(self.lang_btn)
                except Exception:
                    pass
                sb.addPermanentWidget(self.lang_btn)
                try:
                    self.lang_btn.show()
                except Exception:
                    pass
            else:
                # fallback: if status bar is unavailable, do not place in side layout
                pass
        except Exception:
            pass
        def _toggle_lang():
            try:
                self._lang = 'en' if str(getattr(self, '_lang', 'ru')).lower().startswith('ru') else 'ru'
            except Exception:
                self._lang = 'ru'
            try:
                self._apply_language()
            except Exception:
                pass
            try:
                # persist immediately
                self._save_session(reason='lang', show_status=False)
            except Exception:
                pass
        self.lang_btn.clicked.connect(_toggle_lang)
    except Exception:
        self.lang_btn = None

    def _apply_language():
        try:
            lang = getattr(self, '_lang', 'ru')
            is_ru = str(lang).lower().startswith('ru')
            flag = '\U0001F1F7\U0001F1FA' if is_ru else '\U0001F1FA\U0001F1F8'
            try:
                _abtn = getattr(self, 'anim_mode_btn', None)
                if _abtn is not None:
                    _abtn.setToolTip(self._t('anim_' + str(getattr(self, '_anim_mode', 'hover'))))
            except Exception:
                pass
            # Hide buffer hint label ("Эмодзи отсюда..." / "Emojis from here...")
            try:
                from PySide6.QtWidgets import QLabel
                bw = getattr(self, 'buffer_widget', None)
                if bw is not None:
                    for lab in bw.findChildren(QLabel):
                        try:
                            tt = (lab.text() or '').lower()
                            if ('отсюда' in tt) or ('перетащи' in tt) or ('drag' in tt and 'emoji' in tt) or ('from here' in tt):
                                lab.setVisible(False)
                                lab.setText('')
                        except Exception:
                            pass
            except Exception:
                pass
            try:
                if hasattr(self, 'lang_btn') and self.lang_btn is not None:
                    if hasattr(self, '_set_lang_flag'):
                        self._set_lang_flag()
                    else:
                        try:
                            from PySide6.QtGui import QPixmap, QColor, QPainter, QIcon
                            from PySide6.QtCore import QSize
                            lang = str(getattr(self, '_lang', 'ru')).lower()
                            pm = QPixmap(24, 16)
                            pm.fill(QColor('transparent'))
                            pnt = QPainter(pm)
                            try:
                                if lang.startswith('ru'):
                                    pnt.fillRect(0, 0, 24, 6, QColor('#FFFFFF'))
                                    pnt.fillRect(0, 6, 24, 5, QColor('#0039A6'))
                                    pnt.fillRect(0, 11, 24, 5, QColor('#D52B1E'))
                                else:
                                    pnt.fillRect(0, 0, 24, 16, QColor('#FFFFFF'))
                                    for i in range(0, 16, 4):
                                        pnt.fillRect(0, i, 24, 2, QColor('#B22234'))
                                    pnt.fillRect(0, 0, 10, 9, QColor('#3C3B6E'))
                                pnt.setPen(QColor('#666666'))
                                pnt.drawRect(0, 0, 23, 15)
                            finally:
                                pnt.end()
                            self.lang_btn.setIcon(QIcon(pm))
                            self.lang_btn.setIconSize(QSize(24, 16))
                            self.lang_btn.setText('')
                        except Exception:
                            self.lang_btn.setText('RU' if str(getattr(self,'_lang','ru')).lower().startswith('ru') else 'EN')
                    self.lang_btn.setToolTip('Язык: Русский (нажмите для English)' if is_ru else 'Language: English (click for Russian)')
            except Exception:
                pass
            try:
                self.setWindowTitle(self._t('window_title'))
            except Exception:
                pass
            # Download / side controls
            try:
                if hasattr(self, 'download_btn') and self.download_btn is not None:
                    self.download_btn.setText(self._t('apply'))
            except Exception:
                pass
            try:
                if hasattr(self, 'clear_cache_btn') and self.clear_cache_btn is not None:
                    self.clear_cache_btn.setText(self._t('clear'))
            except Exception:
                pass
            try:
                if hasattr(self, 'clear_list_btn') and self.clear_list_btn is not None:
                    self.clear_list_btn.setText(self._t('clear_list'))
            except Exception:
                pass
            try:
                if hasattr(self, 'add_group_btn') and self.add_group_btn is not None:
                    self.add_group_btn.setText(self._t('add_group'))
            except Exception:
                pass
            try:
                if hasattr(self, 'open_downloads_btn') and self.open_downloads_btn is not None:
                    self.open_downloads_btn.setText(self._t('open_folder'))
            except Exception:
                pass
            try:
                if hasattr(self, 'toggle_buffer') and self.toggle_buffer is not None:
                    self.toggle_buffer.setText(self._t('hide_buffer') if getattr(self, '_buffer_visible', True) else self._t('show_buffer'))
            except Exception:
                pass
            # Keep button widths stable across language switches (user request).
            pass
            try:
                if hasattr(self, 'download_edit') and self.download_edit is not None:
                    self.download_edit.setPlaceholderText(self._t('placeholder'))
            except Exception:
                pass
            try:
                if hasattr(self, '_size_label') and self._size_label is not None:
                    self._size_label.setText(self._t('size'))
            except Exception:
                pass
            try:
                prefix = self._t('cells_per_row')
                if hasattr(self, '_cells_label') and self._cells_label is not None:
                    self._cells_label.setText(prefix)
                if hasattr(self, 'slider_label') and self.slider_label is not None and self.slider_label is not self._cells_label:
                    try:
                        self.slider_label.setText(str(int(self.slider.value())))
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                if hasattr(self, 'download_status') and self.download_status is not None:
                    # only replace default waiting/ready-ish known labels; keep live progress
                    txt = str(self.download_status.text() or '')
                    ru_wait = self._I18N['ru'].get('waiting')
                    en_wait = self._I18N['en'].get('waiting')
                    if txt in (ru_wait, en_wait):
                        self.download_status.setText(self._t('waiting'))
            except Exception:
                pass
            # labels (slider_label is the numeric value; do not overwrite with prefix)
            try:
                if hasattr(self, 'buffer_slider_label') and self.buffer_slider_label is not None:
                    self.buffer_slider_label.setText(self._t('buffer_columns'))
            except Exception:
                pass
            try:
                if hasattr(self, 'size_label') and self.size_label is not None:
                    self.size_label.setText(self._t('size'))
            except Exception:
                pass
            try:
                if hasattr(self, 'drag_hint_label') and self.drag_hint_label is not None:
                    self.drag_hint_label.setText(self._t('drag_hint'))
            except Exception:
                pass
            # status bar default
            try:
                if hasattr(self, 'status') and self.status is not None:
                    txt = str(self.status.currentMessage() or '')
                    if txt in ('', self._I18N['ru'].get('ready'), self._I18N['en'].get('ready')):
                        self.status.showMessage(self._t('ready'))
            except Exception:
                pass
            # buffer widget labels
            try:
                bw = getattr(self, 'buffer_widget', None)
                if bw is not None:
                    try:
                        from PySide6.QtWidgets import QLabel
                        for _lb in bw.findChildren(QLabel):
                            _tx = str(_lb.text() or '')
                            if _tx in ('\u0411\u0443\u0444\u0435\u0440', 'Buffer'):
                                _lb.setText(self._t('buffer'))
                            elif _tx in ('\u044d\u043c\u043e\u0434\u0437\u0438 \u043e\u0442\u0441\u044e\u0434\u0430 \u043d\u0438\u043a\u043e\u0433\u0434\u0430 \u043d\u0435 \u043f\u043e\u043f\u0430\u0434\u0430\u044e\u0442 \u0432 \u0442\u0435\u043a\u0441\u0442 \u043a\u043e\u043f\u0438\u0440\u043e\u0432\u0430\u043d\u0438\u044f', 'emojis from here are never included in copied text'):
                                _lb.setText('\u044d\u043c\u043e\u0434\u0437\u0438 \u043e\u0442\u0441\u044e\u0434\u0430 \u043d\u0438\u043a\u043e\u0433\u0434\u0430 \u043d\u0435 \u043f\u043e\u043f\u0430\u0434\u0430\u044e\u0442 \u0432 \u0442\u0435\u043a\u0441\u0442 \u043a\u043e\u043f\u0438\u0440\u043e\u0432\u0430\u043d\u0438\u044f' if is_ru else 'emojis from here are never included in copied text')
                            elif _tx in ('\u041a\u043e\u043b\u043e\u043d\u043a\u0438 \u0431\u0443\u0444\u0435\u0440\u0430', 'Buffer columns'):
                                _lb.setText(self._t('buffer_columns'))
                    except Exception:
                        pass
                    try:
                        if hasattr(bw, 'update_count'):
                            bw.update_count()
                    except Exception:
                        pass
                    # override count label with localized version
                    try:
                        n = len(getattr(getattr(bw, 'grid', None), 'cards', []) or [])
                        if hasattr(bw, 'count_label') and bw.count_label is not None:
                            bw.count_label.setText(self._t('buffer_count', n=n))
                    except Exception:
                        pass
            except Exception:
                pass
            # normalize default group name on single-group default state
            try:
                groups = list(getattr(self, 'groups', []) or [])
                if len(groups) == 1:
                    g = groups[0]
                    nm = str(getattr(g, 'name', '') or '').strip()
                    if nm in ('\u0413\u0440\u0443\u043f\u043f\u0430 1', 'Group 1'):
                        g.name = self._t('group_n', n=1)
                        gw0 = getattr(self, 'group_widgets', {}).get(g.id)
                        if gw0 is not None and hasattr(gw0, 'name_edit'):
                            try:
                                gw0.name_edit.setText(g.name)
                            except Exception:
                                pass
            except Exception:
                pass
            # groups
            try:
                for _gid, gw in list(getattr(self, 'group_widgets', {}).items()):
                    try:
                        is_icon = bool(getattr(gw, 'copy_btn', None) is not None or str(getattr(getattr(gw, 'open_folder_btn', None), 'text', lambda: '')()).strip() in ('\U0001F4C1', '\U0001F4C2'))
                        # open folder
                        try:
                            if hasattr(gw, 'open_folder_btn') and gw.open_folder_btn is not None:
                                if is_icon:
                                    gw.open_folder_btn.setText('')
                                    gw.open_folder_btn.setToolTip('\u041e\u0442\u043a\u0440\u044b\u0442\u044c \u043f\u0430\u043f\u043a\u0443 \u0433\u0440\u0443\u043f\u043f\u044b' if is_ru else 'Open group folder')
                                else:
                                    gw.open_folder_btn.setText(self._t('open_folder'))
                            elif hasattr(gw, 'open_btn') and gw.open_btn is not None:
                                gw.open_btn.setText(self._t('open_folder'))
                        except Exception:
                            pass
                        # copy
                        try:
                            if hasattr(gw, 'copy_btn') and gw.copy_btn is not None:
                                gw.copy_btn.setText('')
                                gw.copy_btn.setToolTip('\u0421\u043a\u043e\u043f\u0438\u0440\u043e\u0432\u0430\u0442\u044c \u0442\u0435\u043a\u0441\u0442' if is_ru else 'Copy text')
                        except Exception:
                            pass
                        # rename
                        try:
                            if hasattr(gw, 'rename_btn') and gw.rename_btn is not None:
                                if is_icon:
                                    gw.rename_btn.setText('')
                                    gw.rename_btn.setToolTip('\u041f\u0435\u0440\u0435\u0438\u043c\u0435\u043d\u043e\u0432\u0430\u0442\u044c \u044d\u043c\u043e\u0434\u0437\u0438 \u0432 \u0433\u0440\u0443\u043f\u043f\u0435' if is_ru else 'Rename emojis in group')
                                else:
                                    gw.rename_btn.setText(self._t('rename'))
                        except Exception:
                            pass
                        # delete
                        try:
                            if hasattr(gw, 'delete_btn') and gw.delete_btn is not None:
                                gw.delete_btn.setText('')
                                gw.delete_btn.setToolTip('\u0423\u0434\u0430\u043b\u0438\u0442\u044c \u0433\u0440\u0443\u043f\u043f\u0443' if is_ru else 'Delete group')
                        except Exception:
                            pass
                        # legacy text buttons (old layout) fallback
                        try:
                            from PySide6.QtWidgets import QPushButton
                            for _b in gw.findChildren(QPushButton):
                                try:
                                    _obj = str(_b.objectName() or '')
                                except Exception:
                                    _obj = ''
                                if _obj in ('iconBtn', 'primaryIcon', 'dangerIcon'):
                                    continue
                                _tx = str(_b.text() or '')
                                if _tx in ('\u29c9 \u041a\u043e\u043f\u0438\u0440\u043e\u0432\u0430\u0442\u044c', '\u29c9 Copy', self._I18N['ru'].get('copy'), self._I18N['en'].get('copy')):
                                    _b.setText(self._t('copy'))
                                elif _tx in ('\u0423\u0434\u0430\u043b\u0438\u0442\u044c', 'Delete', self._I18N['ru'].get('delete'), self._I18N['en'].get('delete')):
                                    _b.setText(self._t('delete'))
                                elif _tx in ('\u041f\u0435\u0440\u0435\u0438\u043c\u0435\u043d\u043e\u0432\u0430\u0442\u044c', 'Rename', self._I18N['ru'].get('rename'), self._I18N['en'].get('rename')):
                                    _b.setText(self._t('rename'))
                                elif _tx in ('\u041e\u0442\u043a\u0440\u044b\u0442\u044c \u043f\u0430\u043f\u043a\u0443', 'Open folder', self._I18N['ru'].get('open_folder'), self._I18N['en'].get('open_folder')):
                                    _b.setText(self._t('open_folder'))
                        except Exception:
                            pass
                    except Exception:
                        pass
                    try:
                        if hasattr(gw, 'update_count'):
                            gw.update_count()
                    except Exception:
                        pass
                    # override count text with localized version
                    try:
                        g = getattr(gw, 'group', None)
                        n = len(getattr(g, 'items', []) or []) if g is not None else 0
                        hidden = self._t('hidden_suffix') if bool(getattr(g, 'collapsed', False)) else ''
                        if hasattr(gw, 'count_label') and gw.count_label is not None:
                            gw.count_label.setText(self._t('group_count', n=n, hidden=hidden))
                    except Exception:
                        pass
                    try:
                        if hasattr(gw, 'toggle_btn') and gw.toggle_btn is not None:
                            collapsed = bool(getattr(getattr(gw, 'group', None), 'collapsed', False))
                            is_icon_btn = str(getattr(gw.toggle_btn, 'objectName', lambda: '')() or '') == 'iconBtn' or hasattr(gw, '_icon') or is_icon
                            if is_icon_btn:
                                gw.toggle_btn.setText('')
                                try:
                                    if hasattr(gw, '_icon'):
                                        gw.toggle_btn.setIcon(gw._icon('expand' if collapsed else 'collapse'))
                                    else:
                                        from PySide6.QtGui import QPixmap, QPainter, QColor, QPen, QIcon
                                        from PySide6.QtCore import Qt, QPointF
                                        pm = QPixmap(16, 16); pm.fill(Qt.transparent)
                                        pr = QPainter(pm); pr.setRenderHint(QPainter.Antialiasing, True)
                                        pen = QPen(QColor('#DBDEE1')); pen.setWidthF(1.6); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
                                        pr.setPen(pen)
                                        if collapsed:
                                            pr.drawPolyline([QPointF(4.0, 10.0), QPointF(8.0, 6.0), QPointF(12.0, 10.0)])
                                        else:
                                            pr.drawPolyline([QPointF(4.0, 6.0), QPointF(8.0, 10.0), QPointF(12.0, 6.0)])
                                        pr.end(); gw.toggle_btn.setIcon(QIcon(pm))
                                except Exception:
                                    pass
                                if is_ru:
                                    gw.toggle_btn.setToolTip('\u0420\u0430\u0437\u0432\u0435\u0440\u043d\u0443\u0442\u044c \u0433\u0440\u0443\u043f\u043f\u0443' if collapsed else '\u0421\u0432\u0435\u0440\u043d\u0443\u0442\u044c \u0433\u0440\u0443\u043f\u043f\u0443')
                                else:
                                    gw.toggle_btn.setToolTip('Expand group' if collapsed else 'Collapse group')
                            # Force icon-only regardless of language/layout.
                            # (do not touch other group buttons)
                    except Exception:
                        pass
            except Exception:
                pass
        except Exception:
            pass
    self._apply_language = _apply_language
    try:
        self._apply_language()
    except Exception:
        pass

    try:
        from PySide6.QtCore import QTimer
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)
        self._autosave_timer.setInterval(180000)
        self._autosave_timer.timeout.connect(lambda: self._save_session(reason='autosave', show_status=False))
        self._autosave_timer.start(180000)
    except Exception:
        self._autosave_timer = None
    try:
        from PySide6.QtWidgets import QApplication
        _app = QApplication.instance()
        if _app is not None:
            try:
                _app.removeEventFilter(self)
            except Exception:
                pass
            _app.installEventFilter(self)
    except Exception:
        pass
    try:
        hints = QApplication.instance().styleHints()
        if hasattr(hints, 'colorSchemeChanged'):
            hints.colorSchemeChanged.connect(lambda *_: self._apply_system_theme())
    except Exception:
        pass
    self._restore_session()
    try:
        import emoji_sorter.storage as _anim_storage
        _adata, _aerr = _anim_storage.load_json(_anim_storage.session_path())
        if _adata:
            _amode = _adata.get('anim_mode')
            if _amode in ('always', 'hover', 'off'):
                self._anim_mode = _amode
    except Exception:
        pass
    try:
        self._apply_anim_mode()
    except Exception:
        pass
    try:
        # if no lang was restored (old session), detect system language
        if not getattr(self, '_lang_from_session', False):
            self._lang = self._detect_system_lang()
    except Exception:
        pass
    try:
        self._apply_language()
    except Exception:
        pass

'''

CLOSE_EVENT_SRC = r"""
def closeEvent(self, event):
    try:
        t = getattr(self, '_autosave_timer', None)
        if t is not None:
            t.stop()
    except Exception:
        pass
    try:
        if hasattr(self, '_save_session'):
            self._save_session(reason='close', show_status=False)
        else:
            groups = [{"id": g.id, "name": g.name, "items": list(g.items), "collapsed": bool(getattr(g, "collapsed", False))} for g in self.groups]
            if getattr(self, '_buffer_visible', True):
                sizes = self.workspace.sizes()
                if len(sizes) == 2 and sizes[1] > 0:
                    self._buffer_width = sizes[1]
            data = storage.session_snapshot(
                files=[],
                tags_text="",
                cells=[self.cells[i].to_dict() for i in sorted(self.cells)],
                groups=groups,
                buffer=self.buffer_items,
                columns_slider=self.slider.value(),
                buffer_columns=self.buffer_slider.value(),
                buffer_visible=getattr(self, '_buffer_visible', True),
                buffer_width=getattr(self, '_buffer_width', 0),
                source_mode="download",
                archive_path="",
                last_archive_import="",
            )
            try:
                data['lang'] = getattr(self, '_lang', 'ru')
            except Exception:
                pass
            storage.save_json(storage.session_path(), data)
    except Exception:
        pass
    try:
        event.accept()
    except Exception:
        pass
"""


SET_BUFFER_VISIBLE_SRC = r"""
def _set_buffer_visible(self, visible: bool, preserve_width=False) -> None:
    visible = bool(visible)
    if hasattr(self, '_buffer_visible') and (not visible) == (not self._buffer_visible):
        # still ensure button text/visibility are consistent
        pass
    if (not visible) and hasattr(self, '_buffer_width'):
        try:
            sizes = self.workspace.sizes()
            if len(sizes) == 2 and sizes[1] > 0:
                self._buffer_width = sizes[1]
        except Exception:
            pass
    self._buffer_visible = bool(visible)
    try:
        self.buffer_widget.setVisible(bool(visible))
    except Exception:
        pass
    try:
        if hasattr(self, 'toggle_buffer') and self.toggle_buffer is not None:
            if hasattr(self, '_t'):
                self.toggle_buffer.setText(self._t('hide_buffer') if self._buffer_visible else self._t('show_buffer'))
            else:
                self.toggle_buffer.setText(('Скрыть буфер' if self._buffer_visible else 'Показать буфер'))
    except Exception:
        pass
    if self._buffer_visible:
        try:
            total = max(320, self.workspace.width() - 8)
        except Exception:
            total = 0
        if total > 0:
            if hasattr(self, '_buffer_width') and self._buffer_width:
                try:
                    bw = max(220, min(self._max_buffer_width(), int(self._buffer_width)))
                except Exception:
                    bw = 320
                try:
                    # Right-anchor the buffer: derive left from right so the two
                    # sizes always sum to total and no dead gutter is left over.
                    left = max(320, total - bw)
                    right = max(0, total - left)
                    self.workspace.setSizes([left, right])
                except Exception:
                    pass
            else:
                try:
                    left = max(320, total - 320)
                    right = max(0, total - left)
                    self.workspace.setSizes([left, right])
                except Exception:
                    pass
    else:
        try:
            self.workspace.setSizes([1, 0])
        except Exception:
            pass
    try:
        self._update_dynamic_ranges(preserve_values=True)
    except Exception:
        pass
    try:
        self._refresh_card_sizes()
    except Exception:
        pass
"""

TOGGLE_BUFFER_SRC = r"""
def _toggle_buffer(self):
    self._set_buffer_visible(not getattr(self, '_buffer_visible', True))
"""

ADD_GROUP_SRC = r"""
def add_group(self):
    try:
        n = len(self.groups) + 1
        if hasattr(self, '_t'):
            name = self._t('group_n', n=n)
        else:
            name = 'Группа %d' % n
    except Exception:
        name = 'Group %d' % (len(getattr(self,'groups',[])) + 1)
    g = Group(self._next_group_id(), name)
    self.groups.append(g)
    self._rebuild_zones()
    try:
        if hasattr(self, '_apply_language'):
            self._apply_language()
    except Exception:
        pass
    try:
        if hasattr(self, '_t'):
            self.status.showMessage(self._t('added_group', name=g.name))
        else:
            self.status.showMessage('Добавлена ' + g.name)
    except Exception:
        pass
"""

DELETE_GROUP_SRC = r"""
def delete_group(self, group_id):
    g = next((x for x in self.groups if x.id == group_id), None)
    if not g:
        return
    self.buffer_items.extend(g.items)
    try:
        self.groups.remove(g)
    except Exception:
        pass
    if not self.groups:
        try:
            if hasattr(self, '_t'):
                name = self._t('group_n', n=1)
            else:
                name = 'Группа 1'
        except Exception:
            name = 'Group 1'
        self.groups.append(Group(self._next_group_id(), name))
    self._rebuild_zones()
    try:
        if hasattr(self, '_apply_language'):
            self._apply_language()
    except Exception:
        pass
    try:
        if hasattr(self, '_t'):
            self.status.showMessage(self._t('group_deleted'))
        else:
            self.status.showMessage('Группа удалена, её эмодзи перемещены в буфер')
    except Exception:
        pass
"""

RESET_ALL_SRC = r"""
def reset_all(self):
    if not self.cells:
        try:
            if hasattr(self, '_t'):
                self.status.showMessage(self._t('nothing_reset'))
            else:
                self.status.showMessage('Нечего сбрасывать: сначала разберите скриншоты')
        except Exception:
            pass
        return
    try:
        if hasattr(self, '_t'):
            name = self._t('group_n', n=1)
        else:
            name = 'Группа 1'
    except Exception:
        name = 'Group 1'
    self.groups = [Group(self._next_group_id(), name, list(range(len(self.cells))))]
    self.buffer_items = []
    self._rebuild_zones()
    try:
        if hasattr(self, '_apply_language'):
            self._apply_language()
    except Exception:
        pass
    try:
        if hasattr(self, '_t'):
            self.status.showMessage(self._t('reset_done'))
        else:
            self.status.showMessage('Сброс выполнен: все элементы в одной группе')
    except Exception:
        pass
"""

COPY_GROUP_SRC = r"""
def copy_group(self, group_id):
    g = next((x for x in self.groups if x.id == group_id), None)
    if not g:
        return
    text = group_copy_text(self.cells, g.items)
    try:
        QApplication.clipboard().setText(text)
    except Exception:
        pass
    try:
        if hasattr(self, '_t'):
            self.status.showMessage(self._t('copied_tags', n=len(g.items), name=g.name), 5000)
        else:
            self.status.showMessage('Скопированы теги: %d — группа «%s»' % (len(g.items), g.name), 5000)
    except Exception:
        pass
"""

OPEN_DOWNLOADS_FOLDER_SRC = r"""
def _open_downloads_folder(self):
    try:
        downloads_dir = storage.cache_dir() / 'downloads'
        downloads_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        downloads_dir = None
    try:
        target = downloads_dir if downloads_dir is not None else storage.cache_dir()
        os.startfile(str(target))
    except Exception as e:
        try:
            title = self._t('downloads_folder') if hasattr(self, '_t') else 'Папка загрузок'
            msg = self._t('cannot_open_folder') if hasattr(self, '_t') else 'Не удалось открыть папку:\n'
            QMessageBox.warning(self, title, msg + str(e))
        except Exception:
            pass
"""

OPEN_GROUP_FOLDER_SRC = r"""
def open_group_folder(self, group_id):
    try:
        folder = self._group_folder(group_id)
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(str(folder))
    except Exception as e:
        try:
            title = self._t('group_folder') if hasattr(self, '_t') else 'Папка группы'
            msg = self._t('cannot_open_folder') if hasattr(self, '_t') else 'Не удалось открыть папку:\n'
            QMessageBox.warning(self, title, msg + str(e))
        except Exception:
            pass
"""


ON_DOWNLOAD_PROGRESS_SRC = r"""
def _on_download_progress(self, done: int, total: int, errors_count: int):
    try:
        self._download_errors_count = errors_count
    except Exception:
        pass
    try:
        bar = getattr(self, 'download_progress', None)
        if bar is not None:
            try:
                bar.setRange(0, max(1, int(total)))
            except Exception:
                pass
            try:
                bar.setValue(int(done))
            except Exception:
                pass
            try:
                if hasattr(self, '_t'):
                    fmt = self._t('downloading', done='%v', total='%m')
                    if int(errors_count):
                        fmt += self._t('errors', n=int(errors_count))
                else:
                    fmt = 'Downloading: %v / %m'
                    if int(errors_count):
                        fmt += ' (errors: %d)' % int(errors_count)
                bar.setFormat(fmt)
            except Exception:
                pass
    except Exception:
        pass
    try:
        if hasattr(self, 'download_status') and self.download_status is not None:
            if hasattr(self, '_t'):
                msg = self._t('downloading', done=int(done), total=int(total))
                if int(errors_count):
                    msg += self._t('errors', n=int(errors_count))
            else:
                msg = 'Downloading: %d / %d' % (int(done), int(total))
                if int(errors_count):
                    msg += ' (errors: %d)' % int(errors_count)
            self.download_status.setText(msg)
            self.download_status.show()
    except Exception:
        pass
    try:
        if hasattr(self, 'status') and self.status is not None:
            if hasattr(self, '_t'):
                smsg = self._t('downloading_emojis', done=int(done), total=int(total))
            else:
                smsg = 'Downloading emojis: %d / %d' % (int(done), int(total))
            self.status.showMessage(smsg)
    except Exception:
        pass
"""

ON_DOWNLOAD_THREAD_FINISHED_SRC = r"""
def _on_download_thread_finished(self):
    try:
        self._download_thread = None
    except Exception:
        pass
    try:
        self._download_worker = None
    except Exception:
        pass
    try:
        if hasattr(self, 'download_btn') and self.download_btn is not None:
            self.download_btn.setEnabled(True)
    except Exception:
        pass
    try:
        if hasattr(self, 'download_status') and self.download_status is not None:
            self.download_status.setText('')
    except Exception:
        pass
"""

EVENT_FILTER_SRC = r'''
def eventFilter(self, obj, event):
    # Frosted tooltips: center on the widget, keep a 5px gap, flip at screen
    # edges so a tooltip never covers neighbouring controls.
    try:
        if event.type() == event.Type.ToolTip and obj is not None and hasattr(obj, 'toolTip'):
            text = str(obj.toolTip() or '')
            if text and hasattr(obj, 'mapToGlobal'):
                from PySide6.QtWidgets import QApplication
                tip = getattr(self, '_glass_tip', None)
                if tip is not None:
                    pm = self._make_tip_pixmap(text)
                    tip.setPixmap(pm)
                    tip.resize(pm.size())
                    w = max(1, pm.width())
                    h = max(1, pm.height())
                    r = obj.rect()
                    bottom = obj.mapToGlobal(r.bottomLeft())
                    screen = QApplication.screenAt(bottom) or QApplication.primaryScreen()
                    sg = screen.geometry()
                    x = bottom.x() + r.width() // 2 - w // 2
                    y = bottom.y() + 5
                    if x + w > sg.right() - 6:
                        x = sg.right() - w - 6
                    if x < sg.left() + 6:
                        x = sg.left() + 6
                    if y + h > sg.bottom() - 6:
                        y = obj.mapToGlobal(r.topLeft()).y() - h - 5
                    tip.move(x, y)
                    tip.show()
                    tip.raise_()
                    self._tip_anchor = obj
                    t = getattr(self, '_tip_timer', None)
                    if t is not None:
                        t.start(3500)
                    return True
    except Exception:
        pass
    # Hide the custom tooltip when the pointer leaves its anchor widget.
    try:
        tip = getattr(self, '_glass_tip', None)
        anchor = getattr(self, '_tip_anchor', None)
        if tip is not None and anchor is not None and tip.isVisible() and event.type() == event.Type.MouseMove:
            from PySide6.QtGui import QCursor
            from PySide6.QtCore import QRect
            top = anchor.mapToGlobal(anchor.rect().topLeft())
            if not QRect(top, anchor.size()).adjusted(-4, -4, 4, 4).contains(QCursor.pos()):
                tip.hide()
                self._tip_anchor = None
    except Exception:
        pass
    # Hover animation: QMovie runs only while the pointer is over the card.
    try:
        if obj is not None and str(getattr(obj, 'objectName', lambda: '')() or '') == 'card':
            if getattr(self, '_anim_mode', 'hover') == 'hover':
                m = getattr(obj, '_movie', None)
                if event.type() == event.Type.HoverEnter:
                    obj._hovered = True
                    if m is not None:
                        m.start()
                        try:
                            fn = getattr(obj, '_on_anim_frame', None)
                            if fn is not None:
                                fn()
                        except Exception:
                            pass
                elif event.type() == event.Type.HoverLeave:
                    obj._hovered = False
                    if m is not None:
                        m.stop()
                    try:
                        obj._show_static()
                    except Exception:
                        pass
    except Exception:
        pass
    # Always mode: re-evaluate which cards are on screen after scrolling.
    try:
        if getattr(self, '_anim_mode', 'hover') == 'always' and event.type() == event.Type.Scroll:
            t = getattr(self, '_anim_scroll_timer', None)
            if t is None:
                from PySide6.QtCore import QTimer
                t = QTimer(self)
                t.setSingleShot(True)
                t.timeout.connect(self._apply_anim_mode)
                self._anim_scroll_timer = t
            t.start(120)
    except Exception:
        pass
    # Auto-adjust spinbox maxima by available width (main area / buffer pane).
    # (disabled: was causing post-startup freeze)
    # Recalculate once after buffer splitter drag ends (mouse release), not during drag.
    # Enter in the ID field applies, same as the "Применить" button.
    try:
        if (obj is getattr(self, 'download_edit', None)
                and event.type() == event.Type.KeyPress
                and event.key() in (Qt.Key_Return, Qt.Key_Enter)
                and not (event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier | Qt.AltModifier))):
            if hasattr(self, 'download_emojis_from_input'):
                self.download_emojis_from_input()
            return True
    except Exception:
        pass
    try:
        if event.type() == event.Type.MouseButtonPress:
            self._splitter_dragging = True
        if event.type() == event.Type.MouseButtonRelease:
            self._splitter_dragging = False
            fn = getattr(self, '_refresh_cols_on_splitter_release', None)
            if fn is not None:
                fn()
        if event.type() == event.Type.MouseMove and getattr(self, '_splitter_dragging', False):
            if hasattr(self, '_refresh_column_maxima'):
                self._refresh_column_maxima()
        if event.type() == event.Type.Resize and obj is getattr(self, 'buffer_widget', None):
            fn = getattr(self, '_refresh_cols_on_splitter_release', None)
            if fn is not None:
                fn()
    except Exception:
        pass
    # Delete button: white icon on red background while hovered.
    # Background is set via app stylesheet (property), not inline stylesheet,
    # so QToolTip keeps the same background everywhere.
    try:
        if obj is not None and hasattr(obj, 'objectName') and str(obj.objectName() or '') == 'dangerIcon':
            if event.type() == event.Type.HoverEnter:
                obj.setIcon(obj.property('iconHover'))
                obj.setProperty('hover', True)
                obj.style().unpolish(obj); obj.style().polish(obj)
            elif event.type() == event.Type.HoverLeave:
                obj.setIcon(obj.property('iconNormal'))
                obj.setProperty('hover', False)
                obj.style().unpolish(obj); obj.style().polish(obj)
    except Exception:
        pass

    session = getattr(self, '_drag_session', None)
    if session:
        if event.type() == event.Type.MouseMove:
            self._update_card_drag(event.globalPosition().toPoint())
            return True
        if event.type() == event.Type.MouseButtonRelease:
            if event.button() == Qt.LeftButton:
                self._finish_card_drag(event.globalPosition().toPoint())
                return True
        if event.type() == event.Type.KeyPress and event.key() == Qt.Key_Escape:
            self._cancel_card_drag()
            try:
                _app = QApplication.instance()
                if _app is not None:
                    _app.installEventFilter(self)
            except Exception:
                pass
            return True
    try:
        if event.type() == event.Type.Wheel and (event.modifiers() & Qt.ControlModifier):
            delta = 0
            try:
                delta = int(event.angleDelta().y())
            except Exception:
                delta = 0
            if delta == 0:
                try:
                    delta = int(event.pixelDelta().y())
                except Exception:
                    delta = 0
            if delta != 0:
                step = 1 if delta > 0 else -1
                pos = None
                try:
                    pos = event.globalPosition().toPoint()
                except Exception:
                    pos = None
                w = QApplication.widgetAt(pos) if pos is not None else None
                target = None
                cur = w
                buf = getattr(self, 'buffer_widget', None)
                while cur is not None:
                    if buf is not None and cur is buf:
                        target = 'buffer'
                        break
                    try:
                        if buf is not None and hasattr(buf, 'grid') and cur is buf.grid:
                            target = 'buffer'
                            break
                    except Exception:
                        pass
                    # Generic grid detection (covers cards inside group/buffer grids)
                    try:
                        zid = getattr(cur, 'zone_id', None)
                        if zid is not None:
                            if str(zid) == 'buffer':
                                target = 'buffer'
                            else:
                                target = 'main'
                            break
                    except Exception:
                        pass
                    if cur is getattr(self, 'scroll', None) or cur is getattr(self, 'groups_host', None):
                        target = 'main'
                        break
                    try:
                        if hasattr(self, 'group_widgets') and cur in list(getattr(self, 'group_widgets', {}).values()):
                            target = 'main'
                            break
                    except Exception:
                        pass
                    try:
                        parent = cur.parentWidget()
                    except Exception:
                        parent = None
                    cur = parent
                if target == 'buffer':
                    slider = getattr(self, 'buffer_slider', None)
                    if slider is not None:
                        new_val = max(int(slider.minimum()), min(int(slider.maximum()), int(slider.value()) + step))
                        if new_val != int(slider.value()):
                            slider.setValue(new_val)
                        return True
                elif target == 'main':
                    slider = getattr(self, 'slider', None)
                    if slider is not None:
                        new_val = max(int(slider.minimum()), min(int(slider.maximum()), int(slider.value()) + step))
                        if new_val != int(slider.value()):
                            slider.setValue(new_val)
                        return True
        if event.type() == event.Type.KeyPress and event.key() == Qt.Key_F and (event.modifiers() & Qt.ControlModifier):
            try:
                from PySide6.QtWidgets import QInputDialog
                query, ok = _is_ru = str(getattr(self, '_lang', 'ru')).lower().startswith('ru')
                _title = self._t('find_title') if hasattr(self, '_t') else ('\u041f\u043e\u0438\u0441\u043a \u043f\u043e \u0438\u043c\u0435\u043d\u0438' if _is_ru else 'Find by name')
                _prompt = self._t('find_prompt') if hasattr(self, '_t') else ('\u0418\u043c\u044f \u043a\u0430\u0440\u0442\u043e\u0447\u043a\u0438:' if _is_ru else 'Card name:')
                query, ok = QInputDialog.getText(self, _title, _prompt)
            except Exception:
                query, ok = ('', False)
            if ok:
                q = (query or '').strip().lower()
                matches = 0
                try:
                    def _clear_card_style(c):
                        try:
                            c._apply_selected_style(False)
                        except Exception:
                            try:
                                c.setProperty('selected', False)
                                c.setStyleSheet('')
                                c.style().unpolish(c); c.style().polish(c); c.update()
                            except Exception:
                                pass
                        else:
                            try:
                                c.style().unpolish(c); c.style().polish(c); c.update()
                            except Exception:
                                pass

                    def _select_card_style(c):
                        try:
                            c.setProperty('selected', True)
                            c.setStyleSheet("QFrame#card{border: 2px solid #5865f2; border-radius: 6px; background: rgba(88, 101, 242, 0.18);}")
                            c.style().unpolish(c); c.style().polish(c); c.update()
                        except Exception:
                            pass

                    def _card_name(c):
                        name = ''
                        try:
                            name = (getattr(getattr(getattr(c, 'cell', None), 'tag', None), 'name', '') or '').strip()
                        except Exception:
                            name = ''
                        if not name:
                            try:
                                img = getattr(getattr(c, 'cell', None), 'image', None)
                                if img:
                                    from pathlib import Path as _Path
                                    name = _Path(img).stem
                            except Exception:
                                name = ''
                        return name or ''

                    # Clear previous selection visuals on all cards in all grids.
                    for gw in list(getattr(self, 'group_widgets', {}).values()):
                        try:
                            for c in list(getattr(getattr(gw, 'grid', None), 'cards', [])):
                                _clear_card_style(c)
                        except Exception:
                            pass
                    bw = getattr(self, 'buffer_widget', None)
                    if bw is not None:
                        try:
                            for c in list(getattr(getattr(bw, 'grid', None), 'cards', [])):
                                _clear_card_style(c)
                        except Exception:
                            pass

                    new_selected = set()
                    if q:
                        def _apply_match(c):
                            nonlocal matches
                            try:
                                idx = getattr(getattr(c, 'cell', None), 'index', None)
                            except Exception:
                                idx = None
                            nm = _card_name(c)
                            if nm.lower().find(q) != -1:
                                if idx is not None:
                                    new_selected.add(idx)
                                matches += 1
                                _select_card_style(c)

                        for gw in list(getattr(self, 'group_widgets', {}).values()):
                            try:
                                for c in list(getattr(getattr(gw, 'grid', None), 'cards', [])):
                                    _apply_match(c)
                            except Exception:
                                pass
                        if bw is not None:
                            try:
                                for c in list(getattr(getattr(bw, 'grid', None), 'cards', [])):
                                    _apply_match(c)
                            except Exception:
                                pass

                    try:
                        self._selected_cells = set(new_selected)
                    except Exception:
                        pass
                    try:
                        self.status.showMessage("Найдено карточек: " + str(matches))
                    except Exception:
                        pass
                except Exception as e:
                    try:
                        self.status.showMessage("Ошибка поиска: " + str(e))
                    except Exception:
                        pass
            return True
    except Exception:
        pass
    try:
        if event.type() == event.Type.KeyPress and event.key() == Qt.Key_S and (event.modifiers() & Qt.ControlModifier):
            try:
                if hasattr(self, '_save_session'):
                    self._save_session(reason='manual', show_status=True)
                else:
                    groups = [{"id": g.id, "name": g.name, "items": list(g.items), "collapsed": bool(getattr(g, "collapsed", False))} for g in self.groups]
                    if getattr(self, '_buffer_visible', True):
                        sizes = self.workspace.sizes()
                        if len(sizes) == 2 and sizes[1] > 0:
                            self._buffer_width = sizes[1]
                    data = storage.session_snapshot(
                        files=[],
                        tags_text="",
                        cells=[self.cells[i].to_dict() for i in sorted(self.cells)],
                        groups=groups,
                        buffer=self.buffer_items,
                        columns_slider=self.slider.value(),
                        buffer_columns=self.buffer_slider.value(),
                        buffer_visible=self._buffer_visible,
                        buffer_width=self._buffer_width,
                        source_mode="download",
                        archive_path="",
                        last_archive_import="",
                    )
                    err = storage.save_json(storage.session_path(), data)
                    if err:
                        self.status.showMessage("Не удалось сохранить сессию: " + str(err))
                    else:
                        try:
                            import datetime as _dt_save
                            _ts = _dt_save.datetime.now().strftime('%H:%M:%S')
                        except Exception:
                            _ts = ''
                        _msg = "Сессия сохранена (Ctrl+S)"
                        if _ts:
                            _msg = _msg + " " + _ts
                        self.status.showMessage(_msg)
                    try:
                        if hasattr(self, '_reset_autosave_timer'):
                            self._reset_autosave_timer()
                    except Exception:
                        pass
            except Exception as e:
                try:
                    self.status.showMessage("Не удалось сохранить сессию: " + str(e))
                except Exception:
                    pass
            return True
    except Exception:
        pass
    return super(MainWindow, self).eventFilter(obj, event)
'''

BUILD_UI_SRC = r'''
def _build_ui(self):
    central = QWidget()
    self.setCentralWidget(central)
    root = QVBoxLayout(central)
    root.setContentsMargins(8, 8, 8, 4)
    root.setSpacing(8)

    self.download_source = QFrame()
    self.download_source.setObjectName("sourcePanel")
    self.download_source.setProperty("mode", "download")
    dl_layout = QVBoxLayout(self.download_source)
    dl_layout.setContentsMargins(10, 10, 10, 10)
    dl_layout.setSpacing(9)

    dl_row = QHBoxLayout()
    dl_row.setSpacing(9)

    # Left: textbox (height matched to right 3-button column)
    left_col = QVBoxLayout()
    left_col.setSpacing(6)
    self.download_edit = QPlainTextEdit()
    self.download_edit.installEventFilter(self)
    self.download_edit.setPlaceholderText("<:name:id> или <a:name:id>")
    self.download_edit.setMinimumHeight(0)
    self.download_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    left_col.addWidget(self.download_edit)
    left_col.setAlignment(Qt.AlignTop)
    dl_row.addLayout(left_col, 1)

    # Right: 3 vertical buttons, same width fitted to widest text
    right_col = QVBoxLayout()
    right_col.setSpacing(6)
    self.download_clear_btn = QPushButton("Стереть")
    self.download_clear_btn.clicked.connect(lambda: self.download_edit.setPlainText(""))
    self.clear_list_btn = self.download_clear_btn
    right_col.addWidget(self.download_clear_btn)

    self.open_downloads_btn = QPushButton("Открыть папку")
    self.open_downloads_btn.clicked.connect(self._open_downloads_folder)
    right_col.addWidget(self.open_downloads_btn)

    self.clear_cache_btn = QPushButton("Удалить файлы")
    self.clear_cache_btn.setObjectName("danger")
    self.clear_cache_btn.clicked.connect(self._clear_download_cache)
    right_col.addWidget(self.clear_cache_btn)

    side_buttons = [self.download_clear_btn, self.open_downloads_btn, self.clear_cache_btn]
    def _maxw_pair(btn, texts):
        m = btn.sizeHint().width()
        oldt = btn.text()
        for tx in texts:
            btn.setText(tx)
            m = max(m, btn.sizeHint().width())
        btn.setText(oldt)
        return m
    maxw = max(_maxw_pair(self.download_clear_btn, ['\u0421\u0442\u0435\u0440\u0435\u0442\u044c','Clear']),
               _maxw_pair(self.open_downloads_btn, ['\u041e\u0442\u043a\u0440\u044b\u0442\u044c \u043f\u0430\u043f\u043a\u0443','Open folder']),
               _maxw_pair(self.clear_cache_btn, ['\u0423\u0434\u0430\u043b\u0438\u0442\u044c \u0444\u0430\u0439\u043b\u044b','Delete files']))
    btn_h = max(b.sizeHint().height() for b in side_buttons)
    for b in side_buttons:
        b.setFixedWidth(maxw + 12)
        b.setFixedHeight(btn_h)
    # Make textbox height match total height of the 3-button column
    spacing = right_col.spacing()
    total_h = btn_h * 3 + spacing * 2
    self.download_edit.setFixedHeight(total_h)
    right_col.setAlignment(Qt.AlignTop)
    dl_row.addLayout(right_col, 0)
    dl_layout.addLayout(dl_row)

    # Apply + size + status on one row (status to the right of size control)
    apply_row = QHBoxLayout()
    apply_row.setSpacing(8)
    self.download_btn = QPushButton("Применить")
    self.download_btn.setObjectName("primary")
    self.download_btn.clicked.connect(self.download_emojis_from_input)
    apply_row.addWidget(self.download_btn)
    size_label = QLabel("Размер:")
    self._size_label = size_label
    self.size_label = size_label
    apply_row.addWidget(size_label)
    self.download_size = QSpinBox()
    self.download_size.setRange(16, 512)
    self.download_size.setValue(32)
    self.download_size.setSingleStep(16)
    apply_row.addWidget(self.download_size)
    self.anim_mode_btn = QPushButton()
    self.anim_mode_btn.setObjectName("animToggle")
    self.anim_mode_btn.setFixedSize(26, 24)
    self.anim_mode_btn.setFlat(True)
    self.anim_mode_btn.clicked.connect(self._cycle_anim_mode)
    apply_row.addWidget(self.anim_mode_btn)
    self.download_status = QLabel("Ожидание")
    self.download_status.setObjectName("muted")
    self.download_status.setWordWrap(False)
    apply_row.addWidget(self.download_status, 1)
    self.download_status.setText('')
    dl_layout.addLayout(apply_row)

    self.download_progress = QProgressBar()
    self.download_progress.setRange(0, 100)
    self.download_progress.setValue(0)
    self.download_progress.setTextVisible(True)
    self.download_progress.setFormat("Готово")
    self.download_progress.hide()
    dl_layout.addWidget(self.download_progress)
    root.addWidget(self.download_source)

    slider_row = QHBoxLayout()
    slider_row.setSpacing(8)
    self.slider = QSpinBox()
    self.slider.setObjectName("mainColumns")
    self.slider.setRange(8, 40)
    self.slider.setValue(16)
    self.slider.valueChanged.connect(self._on_slider)
    self._cells_label = QLabel("Ячеек в строке:")
    self.slider_label = self._cells_label
    slider_row.addWidget(self._cells_label)
    slider_row.addWidget(self.slider)
    slider_row.addStretch(1)
    self.add_group_btn = QPushButton("Добавить группу")
    self.add_group_btn.clicked.connect(self.add_group)
    slider_row.addWidget(self.add_group_btn)
    self.toggle_buffer = QPushButton("Скрыть буфер")
    self.toggle_buffer.clicked.connect(self._toggle_buffer)
    slider_row.addWidget(self.toggle_buffer)

    # Fix widths so language switch doesn't resize buttons
    try:
        def _maxw(btn, texts):
            m = btn.sizeHint().width()
            oldt = btn.text()
            for tx in texts:
                btn.setText(tx)
                m = max(m, btn.sizeHint().width())
            btn.setText(oldt)
            return m + 12
        if hasattr(self,'download_btn') and self.download_btn:
            self.download_btn.setFixedWidth(_maxw(self.download_btn, ['\u041f\u0440\u0438\u043c\u0435\u043d\u0438\u0442\u044c','Apply']))
        if hasattr(self,'add_group_btn') and self.add_group_btn:
            self.add_group_btn.setFixedWidth(_maxw(self.add_group_btn, ['Добавить группу','Add group']))
        if hasattr(self,'toggle_buffer') and self.toggle_buffer:
            self.toggle_buffer.setFixedWidth(_maxw(self.toggle_buffer, ['Скрыть буфер','Show buffer','Показать буфер','Hide buffer']))
        for _bn in ('download_clear_btn','open_downloads_btn','clear_cache_btn'):
            _b=getattr(self,_bn,None)
            if _b:
                pass
    except Exception:
        pass
    root.addLayout(slider_row)

    self.scroll = QScrollArea()
    self.scroll.setObjectName("mainScroll")
    self.scroll.setWidgetResizable(True)
    self.scroll.setFrameShape(QFrame.StyledPanel)
    self.scroll.setMinimumWidth(320)
    self.groups_host = QWidget()
    self.groups_layout = QVBoxLayout(self.groups_host)
    self.groups_layout.setContentsMargins(0, 0, 0, 0)
    self.groups_layout.setSpacing(8)
    self.groups_layout.addStretch(1)
    self.scroll.setWidget(self.groups_host)

    self.buffer_widget = BufferWidget(8, self)
    self.buffer_widget.setObjectName("bufferPane")
    self.buffer_widget.setMinimumWidth(86)
    try:
        self.buffer_widget.installEventFilter(self)
    except Exception:
        pass
    try:
        # Don't force grid min wider than viewport; reserve scrollbar to avoid horizontal overflow.
        if hasattr(self.buffer_widget, 'grid') and self.buffer_widget.grid is not None:
            self.buffer_widget.grid.setMinimumWidth(50)
    except Exception:
        pass
    try:
        from PySide6.QtWidgets import QLabel as _QLabel, QScrollArea as _QSA
        from PySide6.QtCore import Qt as _QtH
        for _lbl in self.buffer_widget.findChildren(_QLabel):
            _txt = str(_lbl.text() or '')
            if _txt.startswith('Колонки буфера') or _txt.startswith('Buffer columns'):
                self._buffer_columns_text_label = _lbl
                self._buffer_columns_text_full = _txt
            if 'никогда не попадают' in _txt or 'never' in _txt:
                _lbl.hide()
        for _sa in self.buffer_widget.findChildren(_QSA):
            _sa.setHorizontalScrollBarPolicy(_QtH.ScrollBarAlwaysOff)
            if 'bufferScroll' in str(_sa.objectName() or ''):
                self._buffer_scroll = _sa
    except Exception:
        pass
    self.buffer_widget.drop_request.connect(self.handle_drop)
    # Replace buffer QSlider with QSpinBox (textbox with arrows), keep reference name.
    try:
        old_slider = self.buffer_widget.columns_slider
        spin = QSpinBox(self.buffer_widget)
        spin.setObjectName("bufferColumns")
        spin.setRange(1, 40)
        spin.setValue(int(old_slider.value()))
        # find the layout that actually owns the slider (may be nested)
        from PySide6.QtWidgets import QLayout
        def _find_owner(lay):
            if lay is None:
                return None
            for i in range(lay.count()):
                item = lay.itemAt(i)
                w = item.widget()
                if w is old_slider:
                    return (lay, i)
                sub = item.layout()
                if sub is not None:
                    r = _find_owner(sub)
                    if r is not None:
                        return r
            return None
        top = self.buffer_widget.layout()
        found = _find_owner(top)
        if found is not None:
            lay, idx = found
            lay.removeWidget(old_slider)
            lay.insertWidget(idx, spin)
            old_slider.setParent(None)
            self.buffer_widget.columns_slider = spin
            self.buffer_slider = spin
    except Exception:
        pass
    self.buffer_slider = self.buffer_widget.columns_slider
    self.buffer_slider_label = self.buffer_widget.columns_label
    try:
        if self.buffer_slider_label is not None:
            self.buffer_slider_label.hide()
    except Exception:
        pass
    if not hasattr(self, "_buffer_spin_ready"):
        self.buffer_slider.valueChanged.connect(self._on_buffer_slider)
        self._buffer_spin_ready = True

    self.workspace = QSplitter(Qt.Horizontal)
    self.workspace.setObjectName("workspace")
    self.workspace.setChildrenCollapsible(False)
    self.workspace.setHandleWidth(8)
    self.workspace.addWidget(self.scroll)
    # Host the buffer in a container that fills the splitter slot, but keep the
    # buffer itself right-aligned. When its maximumWidth cap is smaller than the
    # slot, Qt otherwise leaves the unused space on the right (dead gutter).
    try:
        from PySide6.QtWidgets import QWidget as _BufferHost, QHBoxLayout as _BufferHostLayout
        self.buffer_host = _BufferHost(self.workspace)
        _host_lay = _BufferHostLayout(self.buffer_host)
        _host_lay.setContentsMargins(0, 0, 0, 0)
        _host_lay.setSpacing(0)
        _host_lay.addWidget(self.buffer_widget, 1)
        self.workspace.addWidget(self.buffer_host)
    except Exception:
        self.workspace.addWidget(self.buffer_widget)
    self.workspace.setStretchFactor(0, 1)
    self.workspace.setStretchFactor(1, 0)
    self.workspace.setSizes([900, 320])
    self.workspace.splitterMoved.connect(self._on_splitter_moved)
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import Qt as _Qt
        def _refresh_cols_on_splitter_release(*_a):
            # Apply directly; the 150ms watchdog is the safety net that also
            # catches programmatic resize and splitter moves.
            try:
                if hasattr(self, '_refresh_column_maxima'):
                    self._refresh_column_maxima()
            except Exception:
                pass
        # Hook splitter handle mouse release (not splitterMoved, which fires during drag).
        try:
            h = self.workspace.handle(1)
            if h is not None:
                h.installEventFilter(self)
                self._splitter_handle = h
        except Exception:
            pass
        self._refresh_cols_on_splitter_release = _refresh_cols_on_splitter_release
    except Exception:
        pass
    root.addWidget(self.workspace, 1)

    self._buffer_visible = True
    self._buffer_width = 320

    self.status = self.statusBar()
    self.status.showMessage("Готово. Вставь ID эмодзи и нажми \"Применить\".")
'''

SET_SQUARE_SRC = r'''
def set_square(self, size: int) -> None:
    self._size = max(16, int(size))
    margin = 2 if self._size < 48 else 3
    show_caption = self._size >= 40
    caption_h = (10 if self._size < 72 else 16) if show_caption else 0
    layout = self.layout()
    if layout is not None:
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(0)
    self.setFixedSize(self._size, self._size)
    self.caption_label.setVisible(show_caption)
    if show_caption:
        self._elide_caption()
    target = QSize(max(1, self._size - margin * 2), max(1, self._size - margin * 2 - caption_h))
    if self._pixmap.isNull():
        self.image_label.setText("?")
    else:
        # Cache on the window object (not on this function: patched functions
        # have no global name). Same image+size is reused by all cards and
        # across column/size changes, avoiding repeated SmoothTransformation.
        win = self.window()
        cache = getattr(win, '_pixmap_cache', None) if win is not None else None
        if cache is None and win is not None:
            cache = {}
            win._pixmap_cache = cache
        key = (str(getattr(getattr(self, 'cell', None), 'image', '') or ''), target.width(), target.height())
        pm = cache.get(key) if cache is not None else None
        if pm is None:
            pm = self._pixmap.scaled(target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            if cache is not None:
                if len(cache) >= 512:
                    cache.clear()
                cache[key] = pm
        self.image_label.setPixmap(pm)
    # Animated cards: create/refresh QMovie after size changes. The guard
    # prevents recursion when _apply_anim_mode restores a static pixmap.
    if str(getattr(getattr(self, 'cell', None), 'image', '') or '').lower().endswith('.gif') and not getattr(self, '_in_anim_apply', False):
        try:
            mode = str(getattr(self.window(), '_anim_mode', 'hover') or 'hover')
        except Exception:
            mode = 'hover'
        if mode not in ('always', 'hover', 'off'):
            mode = 'hover'
        play = bool(getattr(self, '_hovered', False))
        try:
            if mode == 'always' and not self.visibleRegion().isEmpty():
                play = True
        except Exception:
            pass
        try:
            fn = getattr(self, '_apply_anim_mode', None)
            if fn is not None:
                self._in_anim_apply = True
                try:
                    fn(mode, play)
                finally:
                    self._in_anim_apply = False
        except Exception:
            pass
'''


ELIDE_CAPTION_SRC = r'''
def _elide_caption(self) -> None:
    from PySide6.QtGui import QFontMetrics
    # Below ~80px the caption is unreadable anyway; keep the card clean and
    # rely on the tooltip (full tag name) instead.
    if int(getattr(self, '_size', 0)) < 80:
        self.caption_label.setText('')
        self.caption_label.setVisible(False)
        return
    self.caption_label.setVisible(True)
    text = str(getattr(getattr(self, 'cell', None), 'tag', None).caption if getattr(getattr(self, 'cell', None), 'tag', None) is not None else '') or ''
    if text.startswith('<a:'):
        text = text[3:].split(':', 1)[0]
    elif text.startswith(':'):
        text = text[1:]
    text = text.rstrip(':')
    fm = QFontMetrics(self.caption_label.font())
    self.caption_label.setText(fm.elidedText(text, Qt.ElideRight, self._caption_width()))
'''


ON_SLIDER_SRC = r'''
def _on_slider(self, value):
    try:
        lo = int(self.slider.minimum()) if hasattr(self, 'slider') and self.slider is not None else 8
        hi = int(self.slider.maximum()) if hasattr(self, 'slider') and self.slider is not None else 40
    except Exception:
        lo, hi = 8, 40
    value = max(lo, min(hi, int(value)))
    # Slider is now a QSpinBox: it shows its own number. Label is prefix-only.
    try:
        label = self._t('cells_per_row')
    except Exception:
        label = 'Ячеек в строке:'
    try:
        if hasattr(self, '_cells_label') and self._cells_label is not None:
            self._cells_label.setText(label)
        elif hasattr(self, 'slider_label') and self.slider_label is not None:
            self.slider_label.setText(label)
    except Exception:
        pass
    try:
        for gw in self.group_widgets.values():
            gw.grid.set_columns(value)
    except Exception:
        pass
'''

ON_BUFFER_SLIDER_SRC = r'''
def _on_buffer_slider(self, value):
    try:
        value = max(1, int(value))
    except Exception:
        value = 1
    # Max columns depends on current buffer inner width (single source of truth).
    try:
        av = int(self._buffer_available_width()) if hasattr(self, '_buffer_available_width') else 0
        if av >= 40 and hasattr(self, '_buffer_max_cols_for_width'):
            max_cols = int(self._buffer_max_cols_for_width(av))
        elif av > 0:
            # Very narrow buffer: force single column so cards stay >= 40px.
            max_cols = 1
        else:
            # Width unreliable: keep current max, but never widen above current max.
            try:
                max_cols = max(1, int(self.buffer_slider.maximum()))
            except Exception:
                max_cols = 40
        value = min(value, max(1, max_cols))
        if hasattr(self, 'buffer_slider') and self.buffer_slider is not None:
            self.buffer_slider.blockSignals(True)
            self.buffer_slider.setRange(1, max(1, max_cols))
            self.buffer_slider.setValue(value)
            self.buffer_slider.blockSignals(False)
    except Exception:
        pass
    try:
        if hasattr(self, 'buffer_widget') and self.buffer_widget is not None:
            self.buffer_widget.grid.set_columns(value)
    except Exception:
        pass
'''

MAX_BUFFER_WIDTH_SRC = r'''
def _max_buffer_width(self, total_width=None):
    # Keep original window-based limit, but also cap by buffer columns * max card width.
    try:
        total = int(total_width) if total_width is not None else int(self.workspace.width() or 1180)
    except Exception:
        total = 1180
    percentage_max = int(total * 0.6)
    preserve_main = int(total - 320)
    base = max(50, min(percentage_max, preserve_main))
    try:
        cols = 1
        if hasattr(self, 'buffer_slider') and self.buffer_slider is not None:
            cols = max(1, int(self.buffer_slider.value()))
        elif hasattr(self, 'buffer_widget') and getattr(self.buffer_widget, 'grid', None) is not None:
            cols = max(1, int(getattr(self.buffer_widget.grid, 'columns', 1)))
        max_card = 178
        # The invisible cell grid has zero layout margins/spacing; use a fixed
        # reserve instead of reading them, otherwise the buffer cap shrinks
        # and a dead strip appears at the right edge of the window.
        reserve = 24 + 6 * max(0, cols - 1)
        try:
            # scrollbar/frame reserve
            try:
                if hasattr(self.buffer_widget, 'scroll'):
                    scr = self.buffer_widget.scroll
                    reserve += 4
                    try:
                        vsb = scr.verticalScrollBar()
                        if vsb is not None:
                            reserve += int(vsb.sizeHint().width() or 16)
                    except Exception:
                        reserve += 18
            except Exception:
                reserve += 20
        except Exception:
            reserve = 24 + 6 * max(0, cols - 1) + 20
        by_cards = int(cols * max_card + reserve)
        base = min(base, max(50, by_cards))
    except Exception:
        pass
    return int(base)
'''

UPDATE_DYNAMIC_RANGES_SRC = r'''
def _update_dynamic_ranges(self, requested_main=None, requested_buffer=None, preserve_values=False):
    # Keep labels/ranges in sync. Do NOT trigger layout relayout loops here.
    if getattr(self, '_updating_ranges', False):
        return
    self._updating_ranges = True
    try:
        # Labels must remain text labels.
        try:
            if hasattr(self, '_cells_label') and self._cells_label is not None:
                self._cells_label.setText(self._t('cells_per_row'))
        except Exception:
            pass
        try:
            if hasattr(self, '_buffer_cells_label') and self._buffer_cells_label is not None:
                self._buffer_cells_label.setText(self._t('buffer_cells_per_row'))
        except Exception:
            pass

        # Main columns range only (no side effects). Keep fixed 8..40 like UI.
        try:
            sp = getattr(self, 'slider', None)
            if sp is not None and hasattr(sp, 'setRange'):
                main_minimum, main_max = 8, 40
                cur = int(sp.value())
                if requested_main is not None:
                    cur = int(requested_main)
                cur = max(main_minimum, min(main_max, cur))
                sp.blockSignals(True)
                sp.setRange(main_minimum, main_max)
                if int(sp.value()) != cur:
                    sp.setValue(cur)
                sp.blockSignals(False)
                # Session restore sets the spinbox with signals blocked, so the
                # already-built group grids keep an old column count. Apply the
                # published value to them (no recursion: _on_slider is a leaf).
                try:
                    if getattr(self, 'group_widgets', None):
                        self._on_slider(int(sp.value()))
                except Exception:
                    pass
        except Exception:
            pass

        # Buffer columns range only (no side effects / no set_columns / no setSizes).
        # Do not force-clamp value here (would desync spinbox from actual grid); only publish max.
        try:
            bsp = getattr(self, 'buffer_slider', None)
            if bsp is not None and hasattr(bsp, 'setRange'):
                if hasattr(self, '_buffer_max_cols_for_width'):
                    mx = max(1, int(self._buffer_max_cols_for_width()))
                else:
                    mx = 40
                cur = int(bsp.value())
                if requested_buffer is not None:
                    cur = max(1, min(mx, int(requested_buffer)))
                # Keep value within range; actual grid clamping happens in slider/refresh handlers.
                safe_cur = max(1, min(mx, int(cur)))
                bsp.blockSignals(True)
                bsp.setRange(1, mx)
                if int(bsp.value()) != safe_cur:
                    bsp.setValue(safe_cur)
                bsp.blockSignals(False)
        except Exception:
            pass

        # Keep only safe width constraints. The cap lives on the host (the
        # splitter slot) so the buffer fills it completely: no dead strip on
        # either side, and the buffer stays at the right edge at any width.
        try:
            if hasattr(self, 'buffer_widget') and self.buffer_widget is not None:
                try:
                    self.buffer_widget.setMinimumWidth(86)
                except Exception:
                    pass
                # Let the buffer use the whole slot; the host carries the cap.
                try:
                    if int(self.buffer_widget.maximumWidth()) != 16777215:
                        self.buffer_widget.setMaximumWidth(16777215)
                except Exception:
                    pass
            host = getattr(self, 'buffer_host', None)
            if host is not None:
                desired_max = int(self._max_buffer_width()) if getattr(self, '_buffer_visible', False) else 16777215
                try:
                    curmax = int(host.maximumWidth())
                except Exception:
                    curmax = -1
                if curmax != int(desired_max):
                    host.setMaximumWidth(int(desired_max))
        except Exception:
            pass
    finally:
        self._updating_ranges = False
'''

FUNC_REPLACEMENTS = {
    '_on_slider': ON_SLIDER_SRC,
    '_elide_caption': ELIDE_CAPTION_SRC,  # hide tiny captions, strip tag prefix
    'set_square': SET_SQUARE_SRC,  # cache scaled pixmaps on window
    '_on_buffer_slider': ON_BUFFER_SLIDER_SRC,
    '_update_dynamic_ranges': UPDATE_DYNAMIC_RANGES_SRC,
    '_max_buffer_width': MAX_BUFFER_WIDTH_SRC,
    '_build_ui': BUILD_UI_SRC,    # layout: 3 buttons right of textbox, apply under textbox, slider row controls
    'run': RUN_SRC,               # _DownloadWorker.run (parallel)
    '_group_folder': GROUP_FOLDER_SRC,  # group folder named as group name
    '_clear_zones': CLEAR_ZONES_SRC,    # fix phantom windows (no reparent to None)
    'relayout': RELAYOUT_SRC,           # fix phantom windows during relayout
    '_rebuild_zones': REBUILD_ZONES_SRC, # reduce flicker during rebuild
    '__init__': CARDWIDGET_INIT_SRC,    # fix phantom QLabel windows (CardWidget only; no-arg super() breaks)
    'start_card_drag': START_CARD_DRAG_SRC, # multi-select aware drag session
    # '_update_card_drag' intentionally NOT replaced (keep original backup behavior)
    '_finish_card_drag': FINISH_CARD_DRAG_SRC,
    '_commit_card_drop': COMMIT_CARD_DROP_SRC, # multi-card drop commit
    '_insert_index': INSERT_INDEX_SRC,
    'mouseReleaseEvent': MOUSE_RELEASE_SRC, # double-click select / selection-mode click / RMB clear-or-rename
    'open_relink': OPEN_RELINK_RENAME_SRC,  # RMB rename: renames file in group folder only
    'dragEnterEvent': DRAG_ENTER_EVENT_SRC, # DropGrid: accept internal drag or local image files
    'dragMoveEvent': DRAG_MOVE_EVENT_SRC,   # DropGrid: highlight insert pos for internal/file drag
    'dropEvent': DROP_EVENT_SRC,             # DropGrid: internal move or import copied files
    'closeEvent': CLOSE_EVENT_SRC,
    '_apply_card_sizes': APPLY_CARD_SIZES_SRC,
    'set_columns': SET_COLUMNS_SRC,
    '_set_buffer_visible': SET_BUFFER_VISIBLE_SRC,
    '_toggle_buffer': TOGGLE_BUFFER_SRC,
    'add_group': ADD_GROUP_SRC,
    'delete_group': DELETE_GROUP_SRC,
    'reset_all': RESET_ALL_SRC,
    'copy_group': COPY_GROUP_SRC,
    '_open_downloads_folder': OPEN_DOWNLOADS_FOLDER_SRC,
    'open_group_folder': OPEN_GROUP_FOLDER_SRC,
    '_on_download_progress': ON_DOWNLOAD_PROGRESS_SRC,
    '_on_download_thread_finished': ON_DOWNLOAD_THREAD_FINISHED_SRC,
    'eventFilter': EVENT_FILTER_SRC,
}


def patch_exe(base_exe: Path, out_exe: Path, window_title: str | None = None):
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
    main_init_src = MAINWINDOW_INIT_SRC
    if window_title:
        # Only affects this build variant; the default build is unchanged.
        # The title is also re-applied later from the localization dictionary,
        # so both places must be updated.
        main_init_src = main_init_src.replace(
            "self.setWindowTitle('Emoji Sorter')",
            "self.setWindowTitle(%r)" % window_title,
        )
        main_init_src = main_init_src.replace(
            "'window_title': 'Emoji Sorter'",
            "'window_title': %r" % window_title,
        )
    replacements['__main_init__'] = load_replacement_func(main_init_src, '__init__')
    replacements['__dropgrid_init__'] = load_replacement_func(DROPGRID_INIT_SRC, '__init__')
    replacements['__groupwidget_init__'] = load_replacement_func(GROUPWIDGET_INIT_SRC, '__init__')
    replacements['__groupwidget_update_count__'] = load_replacement_func(GROUPWIDGET_UPDATE_COUNT_SRC, 'update_count')
    replacements['__groupwidget_set_collapsed__'] = load_replacement_func(GROUPWIDGET_SET_COLLAPSED_SRC, 'set_collapsed')
    # Make set_collapsed reachable in replace_in_code (its guard lives under
    # `nc.co_name in replacements`, which previously was never true for it).
    replacements['set_collapsed'] = replacements['__groupwidget_set_collapsed__']

    # Style tooltip to match app (frosted-glass backing: translucent surface,
    # thin light border, rounded corners). Qt stylesheets cannot blur the
    # content behind a tooltip, so the glass effect is approximated with
    # alpha compositing. Also add button rules: blue copy, red hover delete.
    const_replacements = dict(CONST_REPLACEMENTS)
    def _style_with_tooltip(text):
        rule = ("\n        QToolTip { background: rgba(46, 50, 58, 210); color: #f2f3f5; "
                "border: 1px solid rgba(255, 255, 255, 38); border-radius: 7px; "
                "padding: 1px 5px; margin: 0px; font-size: 11px; }\n"
                "        QPushButton#primaryIcon { background: #5865f2; border: 1px solid #5865f2; border-radius: 6px; padding: 0px; margin: 0px; }\n"
                "        QPushButton#primaryIcon:hover { background: #4752c4; border: 1px solid #4752c4; }\n"
                "        QPushButton#dangerIcon { padding: 0px; margin: 0px; }\n"
                "        QPushButton#dangerIcon:hover, QPushButton#dangerIcon[hover=\"true\"] { background: #da373c; border: 1px solid #da373c; border-radius: 6px; }\n    ")
        if 'QToolTip' in text:
            return text
        idx = text.rfind('}')
        if idx < 0:
            return text + rule
        return text[:idx + 1] + rule + text[idx + 1:]
    for _c in walk(app):
        for _k in _c.co_consts:
            if isinstance(_k, str) and 'QScrollArea' in _k and len(_k) > 2000:
                const_replacements[_k] = _style_with_tooltip(_k)

    new_app = replace_in_code(app, replacements, const_replacements)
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
    ap.add_argument('--window-title', default=None,
                    help='Override the window title for this build variant only')
    args = ap.parse_args()
    out = patch_exe(Path(args.base), Path(args.out), window_title=args.window_title)
    print(f'Wrote {out} ({out.stat().st_size} bytes)')

if __name__ == '__main__':
    main()
