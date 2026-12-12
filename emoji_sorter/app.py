"""Discord Emoji Sorter - PySide6 UI (reconstructed)."""

import os
import re
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QEasingCurve, QMimeData, QObject, QPoint, QRect, QSize, Qt, QThread, Signal, QTimer, QPropertyAnimation
from PySide6.QtGui import QColor, QDrag, QFontMetrics, QIcon, QImageReader, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSlider, QSpinBox, QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from . import slicing, storage
from .models import BUFFER_ID, Cell, GridInfo, GridOverride, Group, Tag
from .tags import group_copy_text, parse_one, parse_tags

MIME_CELL = "application/x-emoji-sorter-cell"


def _path_key(path: str) -> str:
    """Единый ключ для настроек одного скриншота."""
    return os.path.realpath(os.path.expanduser(os.fspath(path)))


def _app_icon_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(here)
    return os.path.join(project_root, "assets", "icon.png")


STYLES = {
    "dark": """
    QWidget { background: #2b2d31; color: #f2f3f5; font-family: 'Segoe UI', Arial, sans-serif; font-size: 13px; }
    QFrame#sourcePanel { background: #313338; border: 1px solid #46484d; border-radius: 10px; }
    QFrame#group { background: #313338; border: 1px solid #46484d; border-radius: 10px; }
    QFrame#bufferPane { background: #2f3136; border: 1px dashed #6b6f78; border-radius: 10px; }
    QFrame#card { background: #1e1f22; border: 1px solid #3f4147; border-radius: 8px; }
    QFrame#card:hover { border: 1px solid #7289da; }
    QFrame#dropgrid { background: transparent; }
    QLabel#muted { color: #b5bac1; }
    QLabel#cardCaption { color: #dbdee1; font-size: 10px; }
    QLineEdit, QPlainTextEdit, QSpinBox { background: #1e1f22; border: 1px solid #3f4147; border-radius: 6px; padding: 6px; color: #f2f3f5; }
    QPushButton { background: #4e5058; color: white; border: none; border-radius: 6px; padding: 7px 12px; }
    QPushButton:hover { background: #5a5d66; }
    QPushButton#primary { background: #5865f2; font-weight: 600; }
    QPushButton#primary:hover { background: #4752c4; }
    QPushButton#danger { background: #4e5058; }
    QProgressBar { background: #1e1f22; border: 1px solid #3f4147; border-radius: 6px; text-align: center; }
    QProgressBar::chunk { background: #5865f2; border-radius: 6px; }
    QScrollArea { background: transparent; border: none; }
    """,
    "light": """
    QWidget { background: #f2f3f5; color: #1e1f22; font-family: 'Segoe UI', Arial, sans-serif; font-size: 13px; }
    QFrame#sourcePanel, QFrame#group { background: #ffffff; border: 1px solid #d8dbe0; border-radius: 10px; }
    QFrame#bufferPane { background: #f8f9fb; border: 1px dashed #aeb4be; border-radius: 10px; }
    QFrame#card { background: #ffffff; border: 1px solid #d8dbe0; border-radius: 8px; }
    QFrame#dropgrid { background: transparent; }
    QLabel#muted { color: #5d6168; }
    QLineEdit, QPlainTextEdit, QSpinBox { background: #ffffff; border: 1px solid #cfd3da; border-radius: 6px; padding: 6px; color: #1e1f22; }
    QPushButton { background: #e3e5e8; color: #1e1f22; border: none; border-radius: 6px; padding: 7px 12px; }
    QPushButton#primary { background: #5865f2; color: white; font-weight: 600; }
    QPushButton#danger { background: #e3e5e8; }
    QProgressBar { background: #ffffff; border: 1px solid #cfd3da; border-radius: 6px; text-align: center; }
    QProgressBar::chunk { background: #5865f2; border-radius: 6px; }
    QScrollArea { background: transparent; border: none; }
    """,
}

class CardWidget(QFrame):
    """Квадратная карточка: изображение, подпись :name:."""

    clicked = Signal(int)

    def __init__(self, cell: Cell, size: int = 96, show_name: bool = True, parent=None):
        super().__init__(parent)
        self.cell = cell
        self.setObjectName("card")
        self.setCursor(Qt.OpenHandCursor)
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
        self.image_label = QLabel()
        self.image_label.setObjectName("cardImage")
        self.image_label.setAlignment(Qt.AlignCenter)
        self.caption_label = QLabel(cell.tag.caption)
        self.caption_label.setObjectName("cardCaption")
        self.caption_label.setAlignment(Qt.AlignCenter)
        self.caption_label.setVisible(self._show_name)
        lay.addWidget(self.image_label, 1)
        lay.addWidget(self.caption_label, 0)

        self._pixmap = self._load_pixmap(cell.image)
        self.set_square(size)

    @staticmethod
    def _load_pixmap(path: str) -> QPixmap:
        if not path or not os.path.exists(path):
            return QPixmap()
        try:
            reader = QImageReader(path)
            size = reader.size()
            if size.isValid():
                w, h = size.width(), size.height()
                max_side = max(w, h)
                if max_side > 192:
                    if w >= h:
                        target = QSize(192, max(1, int(h * 192 / w)))
                    else:
                        target = QSize(max(1, int(w * 192 / h)), 192)
                    reader.setScaledSize(target)
            img = reader.read()
            if not img.isNull():
                return QPixmap.fromImage(img)
        except Exception:
            pass
        return QPixmap(path)

    def _caption_width(self) -> int:
        margin = 2 if self._size < 48 else 3
        return max(8, self._size - margin * 2)

    def _elide_caption(self) -> None:
        fm = QFontMetrics(self.caption_label.font())
        text = fm.elidedText(self.cell.tag.caption, Qt.ElideRight, self._caption_width())
        self.caption_label.setText(text)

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
        target = QSize(
            max(1, self._size - margin * 2),
            max(1, self._size - margin * 2 - caption_h),
        )
        if self._pixmap.isNull():
            self.image_label.setText("?")
        else:
            self.image_label.setPixmap(
                self._pixmap.scaled(target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )

    def set_number_visible(self, visible: bool) -> None:
        self._number_visible = bool(visible)

    def refresh_tag(self) -> None:
        self._elide_caption()
        self.setToolTip("%s\n%s" % (self.cell.tag.caption, self.cell.tag.full))

    def mousePressEvent(self, event):
        self._drag_start = event.position().toPoint()
        self._moved = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_start is None or not (event.buttons() & Qt.LeftButton):
            return
        if (event.position().toPoint() - self._drag_start).manhattanLength() < 9:
            return
        self._moved = True
        win = self.window()
        if hasattr(win, "start_card_drag"):
            self._drag_start = None
            win.start_card_drag(self, event.globalPosition().toPoint())
            return
        mime = QMimeData()
        mime.setData(MIME_CELL, str(self.cell.index).encode("ascii"))
        mime.setText(str(self.cell.index))
        drag = QDrag(self)
        drag.setMimeData(mime)
        if not self._pixmap.isNull():
            pix = self._pixmap.scaled(48, 48, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            drag.setPixmap(pix)
            drag.setHotSpot(QPoint(pix.width() // 2, pix.height() // 2))
        else:
            drag.setHotSpot(event.position().toPoint())
        drag.exec(Qt.MoveAction)
        self._drag_start = None

    def mouseReleaseEvent(self, event):
        if not self._moved:
            self.clicked.emit(self.cell.index)
        self._drag_start = None
        super().mouseReleaseEvent(event)


class DropGrid(QFrame):
    """Сетка карточек. Поддерживает вставку в любую позицию и подсветку цели."""

    drop_request = Signal(int, str, int)  # индекс ячейки, зона, позиция вставки

    def __init__(self, zone_id: str, columns: int, parent=None):
        super().__init__(parent)
        self.zone_id = zone_id
        self.columns = columns
        self.cards: List[CardWidget] = []
        self._last_size = 0
        self._last_spacing = -1
        self._placeholder = None
        self._placeholder_index = None
        self.setObjectName("dropgrid")
        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
        self.layout_ = QGridLayout(self)
        self._apply_spacing_for_size(96)

    @staticmethod
    def _spacing_for_size(size: int) -> int:
        return max(2, min(6, max(16, int(size)) // 10))

    def _apply_spacing_for_size(self, size: int) -> int:
        spacing = self._spacing_for_size(size)
        if spacing != self._last_spacing:
            self._last_spacing = spacing
            self.layout_.setContentsMargins(spacing, spacing, spacing, spacing)
            self.layout_.setSpacing(spacing)
        return spacing

    def relayout(self) -> None:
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
                    w.setParent(None)
                continue
            i += 1
        for idx, widget in enumerate(items):
            self.layout_.addWidget(widget, idx // self.columns, idx % self.columns)
        self.layout_.invalidate()

    def show_placeholder(self, pos: int, size: int) -> None:
        index = max(0, min(int(pos), len(self.cards)))
        size = max(16, int(size))
        ph = self._placeholder
        if ph is not None and self._placeholder_index == index and ph.size() == QSize(size, size) and ph.isVisible():
            return
        if ph is None:
            ph = QFrame(self)
            ph.setObjectName("dropPlaceholder")
            ph.setStyleSheet("QFrame#dropPlaceholder { border: 2px dashed #5865f2; border-radius: 8px; background: rgba(88,101,242,0.18); }")
            ph.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self._placeholder = ph
        self._placeholder_index = index
        ph.setFixedSize(size, size)
        ph.show()
        self.relayout()

    def hide_placeholder(self) -> None:
        ph = self._placeholder
        self._placeholder = None
        self._placeholder_index = None
        if ph is not None:
            self.layout_.removeWidget(ph)
            ph.hide()
            ph.deleteLater()
        self.relayout()

    def _apply_card_sizes(self) -> None:
        if getattr(self, "_applying_card_sizes", False):
            return
        if not self.cards or self.width() <= 0:
            return
        cols = max(1, self.columns)

        def compute_size(spacing: int) -> int:
            margins = spacing * 2
            available = self.width() - margins - spacing * (cols - 1)
            return max(16, min(180, available // cols))

        self._applying_card_sizes = True
        try:
            spacing = self.layout_.spacing()
            size = compute_size(spacing)
            desired_spacing = self._spacing_for_size(size)
            if desired_spacing != spacing:
                spacing = self._apply_spacing_for_size(size)
                size = compute_size(spacing)

            if size == self._last_size and spacing == self._last_spacing:
                return

            size_changed = size != self._last_size
            self._last_size = size
            self._apply_spacing_for_size(size)
            if size_changed:
                for card in self.cards:
                    card.set_square(size)
            self.layout_.activate()
        finally:
            self._applying_card_sizes = False

    def set_columns(self, n: int) -> None:
        new_columns = max(1, int(n))
        if new_columns == self.columns:
            return
        self.columns = new_columns
        self._last_size = 0
        self.relayout()
        self._apply_card_sizes()

    def take_widget(self, card: CardWidget) -> None:
        if card in self.cards:
            self.cards.remove(card)
            self.relayout()

    def insert_widget(self, card: CardWidget, pos: int) -> None:
        pos = max(0, min(pos, len(self.cards)))
        self.cards.insert(pos, card)
        card.set_number_visible(False)
        if self._last_size > 0:
            card.set_square(self._last_size)
        self.relayout()

    def add_cards_bulk(self, cards: List[CardWidget]) -> None:
        if not cards:
            return
        self.cards.extend(cards)
        for card in cards:
            card.set_number_visible(False)
            if self._last_size > 0:
                card.set_square(self._last_size)
        self.relayout()

    def indices(self) -> List[int]:
        return [c.cell.index for c in self.cards]

    def clear_highlight(self) -> None:
        for c in self.cards:
            c.setProperty("insertBefore", False)
            c.style().unpolish(c)
            c.style().polish(c)

    def _insert_index(self, pos) -> int:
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
        row = int(y_rel // step_y) if y_rel >= 0 else 0
        row = max(0, min(row, total_rows - 1))
        within_row = y_rel - row * step_y
        if 0 <= within_row <= card_h:
            pass
        else:
            if within_row < 0:
                row = max(0, row - 1)
            else:
                row = min(total_rows - 1, row)

        x_rel = pos.x() - left
        col = int(x_rel // step_x) if x_rel >= 0 else 0
        col = max(0, min(col, cols - 1))
        cell_left = left + col * step_x
        insert_col = col + 1 if (pos.x() - cell_left) > (card_w // 2) else col

        row_start = row * cols
        row_len = min(cols, len(self.cards) - row_start)
        insert_col = max(0, min(insert_col, row_len))
        return row_start + insert_col

    def _mime_index(self, mime: QMimeData) -> Optional[int]:
        if not mime.hasFormat(MIME_CELL):
            return None
        try:
            return int(bytes(mime.data(MIME_CELL)).decode("ascii"))
        except (ValueError, UnicodeDecodeError):
            return None

    def dragEnterEvent(self, event):
        if self._mime_index(event.mimeData()) is not None:
            event.acceptProposedAction()
            self.setProperty("dropTarget", True)
            self.style().unpolish(self)
            self.style().polish(self)

    def dragMoveEvent(self, event):
        if self._mime_index(event.mimeData()) is None:
            return
        event.acceptProposedAction()
        idx = self._insert_index(event.position().toPoint())
        self.clear_highlight()
        if idx < len(self.cards):
            c = self.cards[idx]
            c.setProperty("insertBefore", True)
            c.style().unpolish(c)
            c.style().polish(c)

    def dragLeaveEvent(self, event):
        self.setProperty("dropTarget", False)
        self.style().unpolish(self)
        self.style().polish(self)
        self.clear_highlight()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        idx = self._mime_index(event.mimeData())
        if idx is None:
            return
        pos = self._insert_index(event.position().toPoint())
        event.acceptProposedAction()
        self.setProperty("dropTarget", False)
        self.style().unpolish(self)
        self.style().polish(self)
        self.clear_highlight()
        self.drop_request.emit(idx, self.zone_id, pos)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_card_sizes()


class GroupWidget(QFrame):
    copy_clicked = Signal(str)
    delete_clicked = Signal(str)
    name_changed = Signal(str, str)
    drop_request = Signal(int, str, int)
    relink = Signal(int)
    collapsed_changed = Signal(str, bool)
    rename_clicked = Signal(str)
    open_folder_clicked = Signal(str)

    def __init__(self, group: Group, columns: int, parent=None):
        super().__init__(parent)
        self.group = group
        self.setObjectName("group")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        head = QHBoxLayout()
        head.setContentsMargins(8, 6, 8, 4)
        head.setSpacing(9)

        left = QVBoxLayout()
        left.setSpacing(4)
        self.name_edit = QLineEdit(group.name)
        self.name_edit.setObjectName("groupName")
        self.name_edit.setFixedWidth(180)
        self.name_edit.textChanged.connect(lambda t: self.name_changed.emit(group.id, t))
        left.addWidget(self.name_edit)

        bottom_left = QHBoxLayout()
        bottom_left.setSpacing(8)
        self.open_folder_btn = QPushButton("Открыть папку")
        self.open_folder_btn.clicked.connect(lambda: self.open_folder_clicked.emit(group.id))
        bottom_left.addWidget(self.open_folder_btn)
        self.count_label = QLabel()
        self.count_label.setObjectName("muted")
        bottom_left.addWidget(self.count_label)
        bottom_left.addStretch(1)
        left.addLayout(bottom_left)

        head.addLayout(left)
        head.addStretch(1)

        btns = QVBoxLayout()
        btns.setSpacing(6)
        row1 = QHBoxLayout()
        row1.setSpacing(8)
        copy = QPushButton("⧉ Копировать")
        copy.setObjectName("primary")
        copy.clicked.connect(lambda: self.copy_clicked.emit(group.id))
        delete = QPushButton("Удалить")
        delete.setObjectName("danger")
        delete.clicked.connect(lambda: self.delete_clicked.emit(group.id))
        row1.addWidget(copy)
        row1.addWidget(delete)
        btns.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self.rename_btn = QPushButton("Переименовать")
        self.rename_btn.clicked.connect(lambda: self.rename_clicked.emit(group.id))
        self.toggle_btn = QPushButton()
        self.toggle_btn.clicked.connect(self._toggle_collapsed)
        row2.addWidget(self.rename_btn)
        row2.addWidget(self.toggle_btn)
        btns.addLayout(row2)

        head.addLayout(btns)

        copy_w = max(copy.sizeHint().width(), self.rename_btn.sizeHint().width()) + 8
        del_w = max(delete.sizeHint().width(), self.toggle_btn.sizeHint().width()) + 8
        copy.setFixedWidth(copy_w)
        self.rename_btn.setFixedWidth(copy_w)
        delete.setFixedWidth(del_w)
        self.toggle_btn.setFixedWidth(del_w)

        outer.addLayout(head)
        self.grid = DropGrid(group.id, columns, self)
        self.grid.setObjectName("groupGrid")
        self.grid.drop_request.connect(self.drop_request)
        outer.addWidget(self.grid)
        self.update_count()
        self.set_collapsed(bool(getattr(group, "collapsed", False)))

    def update_count(self) -> None:
        suffix = " (скрыта)" if bool(getattr(self.group, "collapsed", False)) else ""
        self.count_label.setText("%d шт.%s" % (len(self.grid.cards), suffix))

    def _toggle_collapsed(self) -> None:
        self.set_collapsed(not bool(getattr(self.group, "collapsed", False)))
        self.collapsed_changed.emit(self.group.id, bool(self.group.collapsed))

    def set_collapsed(self, collapsed: bool) -> None:
        self.group.collapsed = bool(collapsed)
        self.grid.setVisible(not self.group.collapsed)
        self.toggle_btn.setText("Показать" if self.group.collapsed else "Скрыть")
        self.update_count()


class BufferWidget(QFrame):
    drop_request = Signal(int, str, int)
    relink = Signal(int)

    def __init__(self, columns: int, parent=None):
        super().__init__(parent)
        self.setObjectName("buffer")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(2)
        head = QHBoxLayout()
        head.setContentsMargins(6, 2, 6, 2)
        head.setSpacing(9)
        title = QLabel("Буфер")
        note = QLabel("эмодзи отсюда никогда не попадают в текст копирования")
        note.setObjectName("muted")
        self.count_label = QLabel("0 в буфере")
        self.count_label.setObjectName("muted")
        head.addWidget(title)
        head.addWidget(note)
        head.addStretch(1)
        head.addWidget(self.count_label)
        outer.addLayout(head)

        slider_row = QHBoxLayout()
        slider_row.setContentsMargins(6, 2, 6, 2)
        slider_row.addWidget(QLabel("Колонки буфера"))
        self.columns_slider = QSlider(Qt.Horizontal)
        self.columns_slider.setRange(1, 40)
        self.columns_slider.setValue(max(1, int(columns)))
        slider_row.addWidget(self.columns_slider, 1)
        self.columns_label = QLabel(str(self.columns_slider.value()))
        slider_row.addWidget(self.columns_label)
        outer.addLayout(slider_row)

        self.grid = DropGrid(BUFFER_ID, max(1, int(columns)), self)
        self.grid.setObjectName("bufferGrid")
        self.grid.drop_request.connect(self.drop_request)
        outer.addWidget(self.grid)

    def update_count(self) -> None:
        self.count_label.setText("%d в буфере" % len(self.grid.cards))


class _DownloadWorker(QObject):
    progress = Signal(int, int, int)  # done, total, errors
    finished = Signal(list, list)     # results, errors

    def __init__(self, tags: List[Tag], size: int, out_dir: str):
        super().__init__()
        self.tags = tags
        self.size = size
        self.out_dir = out_dir

    def _make_ssl_context(self):
        import ssl
        # 1) try certifi (best for PyInstaller frozen exe)
        try:
            import certifi
            return ssl.create_default_context(cafile=certifi.where())
        except Exception:
            pass
        # 2) system default
        try:
            return ssl.create_default_context()
        except Exception:
            pass
        # 3) last resort: unverified (public CDN images only)
        try:
            ctx = ssl._create_unverified_context()
            return ctx
        except Exception:
            return None

    def _fetch(self, url: str, ctx) -> bytes:
        import urllib.request
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
            return resp.read()

    def run(self):
        import concurrent.futures

        total = len(self.tags)
        results = []
        errors = []
        done = 0
        err_count = 0
        ctx = self._make_ssl_context()

        def download_one(index: int, tag):
            try:
                ext = "gif" if tag.kind == "animated" else "webp"
                url = f"https://cdn.discordapp.com/emojis/{tag.id}.{ext}?size={self.size}&quality=lossless"
                name = f"{tag.id}_{self.size}.{ext}"
                out_path = os.path.join(self.out_dir, name)
                data = self._fetch(url, ctx)
                if not data:
                    raise RuntimeError("empty response")
                with open(out_path, "wb") as f:
                    f.write(data)
                return {"index": index, "tag": tag, "image": out_path}
            except Exception as e:
                # fallback png for static
                try:
                    if tag.kind != "animated":
                        url2 = f"https://cdn.discordapp.com/emojis/{tag.id}.png?size={self.size}&quality=lossless"
                        name2 = f"{tag.id}_{self.size}.png"
                        out_path2 = os.path.join(self.out_dir, name2)
                        data = self._fetch(url2, ctx)
                        if not data:
                            raise RuntimeError("empty response")
                        with open(out_path2, "wb") as f:
                            f.write(data)
                        return {"index": index, "tag": tag, "image": out_path2}
                    return {"index": index, "error": f"{tag.id}: {e}"}
                except Exception as e2:
                    return {"index": index, "error": f"{tag.id}: {e2}"}

        max_workers = min(6, max(2, total)) if total else 1
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
            futures = [ex.submit(download_one, i, tag) for i, tag in enumerate(self.tags)]
            for fut in concurrent.futures.as_completed(futures):
                try:
                    res = fut.result()
                except Exception as e:
                    res = {"index": -1, "error": str(e)}
                if res and res.get("error"):
                    err_count += 1
                    errors.append(res["error"])
                elif res and res.get("image"):
                    results.append(res)
                else:
                    err_count += 1
                    errors.append(str(res))
                done += 1
                self.progress.emit(done, total, err_count)

        results.sort(key=lambda x: x.get("index", 0))
        self.finished.emit(results, errors)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Discord Emoji Sorter")
        self.resize(1280, 760)

        self.cells: Dict[int, Cell] = {}
        self.groups: List[Group] = []
        self.buffer_items: List[int] = []
        self.tags: List[Tag] = []
        self.group_widgets: Dict[str, GroupWidget] = {}
        self._group_counter = 0
        self._download_thread = None
        self._download_worker = None
        self._drag_session = None
        self.files = []
        self.overrides = {}
        self.thresholds = {}
        self._tags_text = ""

        self._build_ui()
        self._apply_system_theme()
        self._restore_state()
        if not self.groups:
            self.groups = [Group(self._next_group_id(), "Группа 1", [])]
            self._rebuild_zones()

    def _next_group_id(self) -> str:
        self._group_counter += 1
        return f"g{self._group_counter}"

    def _build_ui(self) -> None:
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
        self.download_edit = QPlainTextEdit()
        self.download_edit.setPlaceholderText("<:name:id> или <a:name:id>")
        self.download_edit.setMinimumHeight(0)
        self.download_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        dl_row.addWidget(self.download_edit, 1)
        side = QVBoxLayout()
        side.setSpacing(6)
        size_row = QHBoxLayout()
        size_row.addWidget(QLabel("Размер"))
        self.download_size = QSpinBox()
        self.download_size.setRange(16, 512)
        self.download_size.setValue(32)
        self.download_size.setSingleStep(16)
        size_row.addWidget(self.download_size)
        side.addLayout(size_row)
        self.download_btn = QPushButton("Применить")
        self.download_btn.setObjectName("primary")
        self.download_btn.clicked.connect(self.download_emojis_from_input)
        side.addWidget(self.download_btn)
        self.download_clear_btn = QPushButton("Очистить список")
        self.download_clear_btn.clicked.connect(lambda: self.download_edit.setPlainText(""))
        side.addWidget(self.download_clear_btn)
        add_group_btn = QPushButton("Добавить группу")
        add_group_btn.clicked.connect(self.add_group)
        side.addWidget(add_group_btn)
        self.toggle_buffer = QPushButton("Скрыть буфер")
        self.toggle_buffer.clicked.connect(self._toggle_buffer)
        side.addWidget(self.toggle_buffer)
        side_buttons = [self.download_btn, self.download_clear_btn, add_group_btn, self.toggle_buffer]
        base_width = self.download_clear_btn.sizeHint().width()
        target_width = base_width + 8
        for btn in side_buttons:
            btn.setFixedWidth(target_width)
        dl_row.addLayout(side)
        dl_layout.addLayout(dl_row)
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(9)
        self.open_downloads_btn = QPushButton("Открыть папку")
        self.open_downloads_btn.clicked.connect(self._open_downloads_folder)
        bottom_row.addWidget(self.open_downloads_btn)
        self.clear_cache_btn = QPushButton("Очистить")
        self.clear_cache_btn.setObjectName("danger")
        self.clear_cache_btn.clicked.connect(self._clear_download_cache)
        bottom_row.addWidget(self.clear_cache_btn)
        self.download_status = QLabel("")
        self.download_status.setObjectName("muted")
        self.download_status.setWordWrap(True)
        bottom_row.addWidget(self.download_status, 1)
        dl_layout.addLayout(bottom_row)
        self.download_progress = QProgressBar()
        self.download_progress.setRange(0, 100)
        self.download_progress.setValue(0)
        self.download_progress.setTextVisible(True)
        self.download_progress.setFormat("Ожидание")
        self.download_progress.hide()
        dl_layout.addWidget(self.download_progress)
        root.addWidget(self.download_source)

        slider_row = QHBoxLayout()
        slider_row.addWidget(QLabel("Клеток в строке"))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(8, 40)
        self.slider.setMinimumWidth(320)
        self.slider.setValue(16)
        self.slider.valueChanged.connect(self._on_slider)
        slider_row.addWidget(self.slider, 3)
        self.slider_label = QLabel(str(self.slider.value()))
        slider_row.addWidget(self.slider_label)
        note = QLabel("Перетаскивай эмодзи между группами и буфером")
        note.setObjectName("muted")
        slider_row.addWidget(note)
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
        self.buffer_widget.setMinimumWidth(50)
        self.buffer_widget.drop_request.connect(self.handle_drop)
        self.buffer_slider = self.buffer_widget.columns_slider
        self.buffer_slider_label = self.buffer_widget.columns_label
        self.buffer_slider.valueChanged.connect(self._on_buffer_slider)

        self.workspace = QSplitter(Qt.Horizontal)
        self.workspace.setObjectName("workspace")
        self.workspace.setChildrenCollapsible(False)
        self.workspace.setHandleWidth(8)
        self.workspace.addWidget(self.scroll)
        self.workspace.addWidget(self.buffer_widget)
        self.workspace.setStretchFactor(0, 1)
        self.workspace.setStretchFactor(1, 0)
        self.workspace.setSizes([900, 320])
        self.workspace.splitterMoved.connect(self._on_splitter_moved)
        root.addWidget(self.workspace, 1)

        self._buffer_visible = True
        self._buffer_width = 320

        self.status = self.statusBar()
        self.status.showMessage("Готово. Вставь ID эмодзи и нажми \"Применить\".")

    def _apply_system_theme(self) -> None:
        app = QApplication.instance()
        if not app:
            return
        try:
            scheme = app.styleHints().colorScheme()
            dark = scheme == Qt.ColorScheme.Dark
        except Exception:
            palette = app.palette()
            dark = palette.color(QPalette.Window).lightness() < 128
        app.setStyleSheet(STYLES["dark" if dark else "light"])

    def _open_downloads_folder(self) -> None:
        out_dir = storage.cache_dir() / "downloads"
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
            os.startfile(str(out_dir))
        except Exception as e:
            QMessageBox.warning(self, "Папка загрузок", f"Не удалось открыть папку:\n{out_dir}\n\n{e}")

    def _clear_download_cache(self) -> None:
        if getattr(self, "_download_thread", None) is not None:
            self.status.showMessage("Дождитесь завершения скачивания")
            return
        reply = QMessageBox.question(
            self,
            "Очистить кэш",
            "Удалить скачанные файлы кэша и все карточки/группы?\nЭто действие нельзя отменить.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        self.cells = {}
        self.tags = []
        self.groups = [Group(self._next_group_id(), "Группа 1", [])]
        self.buffer_items = []
        self._rebuild_zones()

        out_dir = storage.cache_dir() / "downloads"
        errors = []
        if out_dir.exists():
            for item in out_dir.iterdir():
                try:
                    if item.is_file() or item.is_symlink():
                        item.unlink()
                    elif item.is_dir():
                        shutil.rmtree(item)
                except Exception as e:
                    errors.append(f"{item.name}: {e}")

        if hasattr(self, "download_progress"):
            self.download_progress.hide()
            self.download_progress.setValue(0)
            self.download_progress.setFormat("Ожидание")

        msg = "Кэш и карточки очищены"
        if errors:
            msg += f" (ошибок: {len(errors)})"
        if hasattr(self, "download_status"):
            self.download_status.setText(msg)
        self.status.showMessage(msg)

    def download_emojis_from_input(self) -> None:
        if getattr(self, "_download_thread", None) is not None:
            self.status.showMessage("Скачивание уже выполняется")
            return

        text = self.download_edit.toPlainText().strip() if hasattr(self, "download_edit") else ""
        if not text:
            self.status.showMessage("Ошибка: вставьте ID или теги эмодзи")
            return

        tags: List[Tag] = []
        seen_ids = set()

        for m in re.finditer(r"<(a?):([A-Za-z0-9_~]+):(\d+)>", text):
            animated = bool(m.group(1))
            name = m.group(2)
            eid = m.group(3)
            if eid in seen_ids:
                continue
            seen_ids.add(eid)
            kind = "animated" if animated else "custom"
            full = ("<a:%s:%s>" if animated else "<:%s:%s>") % (name, eid)
            tags.append(Tag(raw=m.group(0), kind=kind, name=name, id=eid, full=full))

        for m in re.finditer(r"/emojis/(\d+)", text):
            eid = m.group(1)
            if eid in seen_ids:
                continue
            seen_ids.add(eid)
            name = f"emoji_{eid}"
            full = f"<:{name}:{eid}>"
            tags.append(Tag(raw=eid, kind="custom", name=name, id=eid, full=full))

        for m in re.finditer(r"(?<!\d)(\d{15,25})(?!\d)", text):
            eid = m.group(1)
            if eid in seen_ids:
                continue
            seen_ids.add(eid)
            name = f"emoji_{eid}"
            full = f"<:{name}:{eid}>"
            tags.append(Tag(raw=eid, kind="custom", name=name, id=eid, full=full))

        if not tags:
            self.status.showMessage("Ошибка: не найдено ни одного ID/тега")
            return

        size = 32
        if hasattr(self, "download_size"):
            try:
                size = int(self.download_size.value())
            except Exception:
                size = 32
        size = max(16, min(512, size))

        out_dir = storage.cache_dir() / "downloads"
        out_dir.mkdir(parents=True, exist_ok=True)

        self._download_total = len(tags)
        self._download_errors_count = 0
        if hasattr(self, "download_progress"):
            self.download_progress.setRange(0, len(tags))
            self.download_progress.setValue(0)
            self.download_progress.setFormat("Скачивание: %v / %m")
            self.download_progress.show()
        if hasattr(self, "download_btn"):
            self.download_btn.setEnabled(False)
        if hasattr(self, "download_status"):
            self.download_status.setText(f"Скачивание: 0 / {len(tags)}")
        self.status.showMessage(f"Скачивание эмодзи: 0 / {len(tags)}")

        thread = QThread(self)
        worker = _DownloadWorker(tags, size, os.fspath(out_dir))
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_download_progress)
        worker.finished.connect(self._on_download_finished)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_download_thread_finished)
        self._download_thread = thread
        self._download_worker = worker
        thread.start()

    def _on_download_progress(self, done: int, total: int, errors: int) -> None:
        self._download_errors_count = errors
        if hasattr(self, "download_progress"):
            self.download_progress.setRange(0, max(1, total))
            self.download_progress.setValue(done)
            self.download_progress.setFormat(f"Скачивание: {done} / {total} (ошибок: {errors})")
        if hasattr(self, "download_status"):
            self.download_status.setText(f"Скачивание: {done} / {total} (ошибок: {errors})")
        self.status.showMessage(f"Скачивание эмодзи: {done} / {total}")

    def _on_download_thread_finished(self) -> None:
        self._download_thread = None
        self._download_worker = None
        if hasattr(self, "download_btn"):
            self.download_btn.setEnabled(True)

    def _on_download_finished(self, results: list, errors: list) -> None:
        if not results:
            msg = "Ошибка загрузки: " + ("; ".join(errors[:3]) if errors else "не удалось скачать")
            if hasattr(self, "download_status"):
                self.download_status.setText(msg)
            if hasattr(self, "download_progress"):
                self.download_progress.setRange(0, 1)
                self.download_progress.setValue(0)
                self.download_progress.setFormat("Ошибка")
            self.status.showMessage(msg)
            return

        if hasattr(self, "download_status"):
            self.download_status.setText(f"Скачано: {len(results)}. Обработка...")
        if hasattr(self, "download_progress"):
            total = len(results) + len(errors)
            self.download_progress.setRange(0, max(1, total))
            self.download_progress.setValue(max(0, total - 1))
            self.download_progress.setFormat("Обработка...")
        self.status.showMessage("Обработка скачанных эмодзи...")
        QTimer.singleShot(0, lambda r=list(results), e=list(errors): self._apply_download_results(r, e))

    def _apply_download_results(self, results: list, errors: list) -> None:
        new_cells: List[Cell] = []
        start_index = len(self.cells)
        for i, item in enumerate(results):
            tag = item["tag"]
            cell = Cell(
                index=start_index + i,
                image=item["image"],
                tag=tag,
                source="download",
                row=0,
                col=start_index + i,
            )
            self.cells[cell.index] = cell
            new_cells.append(cell)

        group_name = f"Скачано {len(self.groups) + 1}"
        new_group = Group(self._next_group_id(), group_name, [c.index for c in new_cells])
        self.groups.append(new_group)
        if new_cells:
            self.tags.extend(c.tag for c in new_cells)
        self._rebuild_zones()

        msg = f"Скачано: {len(new_cells)}"
        if errors:
            msg += f", ошибок: {len(errors)}"
        if hasattr(self, "download_progress"):
            total = len(results) + len(errors)
            self.download_progress.setRange(0, max(1, total))
            self.download_progress.setValue(total)
            self.download_progress.setFormat("Готово")
        if hasattr(self, "download_status"):
            self.download_status.setText(msg + (" — " + "; ".join(errors[:2]) if errors else ""))
        self.status.showMessage(msg)

    # ---------------- groups / buffer ----------------
    def add_group(self) -> None:
        name = f"Группа {len(self.groups) + 1}"
        self.groups.append(Group(self._next_group_id(), name, []))
        self._rebuild_zones()

    def _on_group_name(self, group_id: str, name: str) -> None:
        for g in self.groups:
            if g.id == group_id:
                g.name = name
                return

    def delete_group(self, group_id: str) -> None:
        group = None
        for g in self.groups:
            if g.id == group_id:
                group = g
                break
        if group is None:
            return
        # move items to buffer
        self.buffer_items.extend(group.items)
        self.groups = [g for g in self.groups if g.id != group_id]
        if not self.groups:
            self.groups = [Group(self._next_group_id(), "Группа 1", [])]
        self._rebuild_zones()

    def copy_group(self, group_id: str) -> None:
        group = None
        for g in self.groups:
            if g.id == group_id:
                group = g
                break
        if group is None:
            return
        text = group_copy_text(self.cells, group.items)
        if not text:
            self.status.showMessage("В группе нет эмодзи для копирования")
            return
        QApplication.clipboard().setText(text)
        self.status.showMessage("Скопировано в буфер обмена")

    def _group_folder(self, group_id: str) -> Path:
        name = str(group_id)
        for g in self.groups:
            if g.id == group_id:
                name = (g.name or group_id).strip()
                break
        safe = re.sub(r'[<>:"/\\|?*]+', '_', name).strip().strip('.')
        if not safe:
            safe = str(group_id)
        # avoid collisions between different groups with same name
        for g in self.groups:
            if g.id != group_id:
                other = re.sub(r'[<>:"/\\|?*]+', '_', (g.name or g.id).strip()).strip().strip('.') or str(g.id)
                if other.lower() == safe.lower():
                    safe = f"{safe}_{group_id}"
                    break
        return storage.cache_dir() / "groups" / safe

    def open_group_folder(self, group_id: str) -> None:
        folder = self._group_folder(group_id)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))
        except Exception as e:
            QMessageBox.warning(self, "Папка группы", f"Не удалось открыть папку:\n{folder}\n\n{e}")

    def _rename_template_apply(self, template: str, index: int, name: str) -> str:
        def repl(m):
            width = len(m.group(1))
            return str(index).zfill(width)
        out = re.sub(r"\((N+)\)", repl, template)
        out = out.replace("[name]", name)
        return out

    def rename_group(self, group_id: str) -> None:
        group = None
        for g in self.groups:
            if g.id == group_id:
                group = g
                break
        if group is None:
            return
        items = [i for i in group.items if i in self.cells]
        if not items:
            self.status.showMessage("В группе нет эмодзи для переименования")
            return

        dlg = QDialog(self)
        dlg.setWindowTitle("Переименовать эмодзи в группе")
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Шаблон имени"))
        edit = QLineEdit("(N)_[name]")
        lay.addWidget(edit)
        hint = QLabel("Токены: (N) / (NN) / (NNN) — номер по порядку (с 1), [name] — текущее имя (на карточке).")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        lay.addWidget(hint)
        preview = QLabel()
        preview.setWordWrap(True)
        preview.setStyleSheet("font-family: Consolas, monospace;")
        lay.addWidget(preview)

        def refresh_preview():
            lines = []
            for n, idx in enumerate(items[:5], start=1):
                cell = self.cells[idx]
                base = (cell.tag.name or (os.path.splitext(os.path.basename(cell.image))[0] if cell.image else "")).strip()
                new_name = self._rename_template_apply(edit.text().strip() or "[name]", n, base)
                lines.append(f"{base} -> {new_name}")
            if len(items) > 5:
                lines.append(f"... и ещё {len(items)-5}")
            preview.setText("Предпросмотр:\n" + "\n".join(lines))
        edit.textChanged.connect(refresh_preview)
        refresh_preview()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Переименовать")
        buttons.button(QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)

        if dlg.exec() != QDialog.Accepted:
            return
        template = edit.text().strip()
        if not template:
            self.status.showMessage("Шаблон пустой")
            return

        folder = self._group_folder(group_id)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            QMessageBox.warning(self, "Переименовать", f"Не удалось создать папку:\n{folder}\n\n{e}")
            return

        errors = []
        renamed = 0
        for n, idx in enumerate(items, start=1):
            cell = self.cells.get(idx)
            if not cell or not cell.image:
                continue
            src = Path(cell.image)
            if not src.exists():
                errors.append(f"Нет файла: {src.name}")
                continue
            ext = src.suffix or ".png"
            base_name = (cell.tag.name or src.stem).strip()
            new_base = self._rename_template_apply(template, n, base_name)
            new_base = re.sub(r'[<>:"/\\|?*]+', '_', new_base).strip().strip('.')
            if not new_base:
                new_base = f"emoji_{n}"
            dst = folder / (new_base + ext)
            if dst.exists() and dst.resolve() != src.resolve():
                k = 2
                while True:
                    cand = folder / f"{new_base}_{k}{ext}"
                    if not cand.exists():
                        dst = cand
                        break
                    k += 1
            try:
                if src.resolve() != dst.resolve():
                    shutil.copy2(str(src), str(dst))
                cell.image = str(dst)
                old_tag = cell.tag
                new_name = dst.stem
                if old_tag.id:
                    if old_tag.kind == "animated":
                        full = f"<a:{new_name}:{old_tag.id}>"
                    else:
                        full = f"<:{new_name}:{old_tag.id}>"
                    cell.tag = Tag(raw=full, kind=old_tag.kind, name=new_name, full=full, id=old_tag.id)
                else:
                    cell.tag = Tag(raw=new_name, kind=old_tag.kind, name=new_name, full=new_name, id="")
                renamed += 1
            except Exception as e:
                errors.append(f"{src.name}: {e}")

        self._rebuild_zones()
        msg = f"Переименовано: {renamed}"
        if errors:
            msg += f", ошибок: {len(errors)}"
            QMessageBox.warning(self, "Переименовать", msg + "\n\n" + "\n".join(errors[:8]))
        self.status.showMessage(msg)

    def _clear_zones(self) -> None:
        for gw in self.group_widgets.values():
            self.groups_layout.removeWidget(gw)
            gw.hide()
            gw.setParent(None)
            gw.deleteLater()
        self.group_widgets.clear()
        if self.buffer_widget is not None:
            root = self.buffer_widget.grid
            while root.cards:
                c = root.cards.pop()
                c.hide()
                c.setParent(None)
                c.deleteLater()
            self.buffer_widget.update_count()

    def _rebuild_zones(self) -> None:
        self.setUpdatesEnabled(False)
        try:
            self._clear_zones()
            for group in self.groups:
                gw = GroupWidget(group, self.slider.value(), self.groups_host)
                cards: List[CardWidget] = []
                for i in group.items:
                    if i in self.cells:
                        card = CardWidget(self.cells[i], 96, show_name=True, parent=gw.grid)
                        card.clicked.connect(self.open_relink)
                        cards.append(card)
                if cards:
                    gw.grid.add_cards_bulk(cards)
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
            buffer_cards: List[CardWidget] = []
            for i in self.buffer_items:
                if i in self.cells:
                    card = CardWidget(self.cells[i], 96, show_name=True, parent=self.buffer_widget.grid)
                    card.set_number_visible(False)
                    card.clicked.connect(self.open_relink)
                    buffer_cards.append(card)
            if buffer_cards:
                self.buffer_widget.grid.add_cards_bulk(buffer_cards)
            self.buffer_widget.update_count()
            self._on_slider(self.slider.value())
            self._on_buffer_slider(self.buffer_slider.value())
        finally:
            self.setUpdatesEnabled(True)

    def _find_card(self, index: int) -> Optional[CardWidget]:
        for gw in self.group_widgets.values():
            for c in gw.grid.cards:
                if c.cell.index == index:
                    return c
        if self.buffer_widget:
            for c in self.buffer_widget.grid.cards:
                if c.cell.index == index:
                    return c
        return None

    def _grid_for_zone(self, zone: str) -> Optional[DropGrid]:
        if zone == BUFFER_ID:
            return self.buffer_widget.grid if self.buffer_widget else None
        gw = self.group_widgets.get(zone)
        return gw.grid if gw else None

    # ---------------- manual drag ----------------
    def start_card_drag(self, card: CardWidget, global_pos: QPoint) -> None:
        if getattr(self, "_drag_session", None):
            return
        source_grid = None
        for grid in [self.buffer_widget.grid] if self.buffer_widget else []:
            if card in grid.cards:
                source_grid = grid
                break
        if source_grid is None:
            for gw in self.group_widgets.values():
                if card in gw.grid.cards:
                    source_grid = gw.grid
                    break
        if source_grid is None:
            return
        source_index = source_grid.cards.index(card)
        source_zone = source_grid.zone_id
        source_pos = card.mapTo(self, QPoint(0, 0))
        size = card.size()

        source_grid.take_widget(card)
        card.setParent(self)
        card.setFixedSize(size)
        card.move(source_pos)
        card.raise_()
        card.show()
        card.setProperty("dragging", True)
        card.style().unpolish(card)
        card.style().polish(card)

        self._drag_session = {
            "card": card,
            "source_grid": source_grid,
            "source_zone": source_zone,
            "source_index": source_index,
            "source_pos": source_pos,
            "offset": global_pos - card.mapToGlobal(QPoint(0, 0)),
            "target_grid": source_grid,
            "target_pos": source_index,
            "size": size,
        }
        source_grid.show_placeholder(source_index, size.width())
        self._update_card_drag(global_pos)
        QApplication.instance().installEventFilter(self)

    def _drag_target_grid(self, global_pos: QPoint) -> Optional[DropGrid]:
        widget = QApplication.widgetAt(global_pos)
        while widget is not None:
            if isinstance(widget, DropGrid):
                return widget
            widget = widget.parentWidget()
        for gw in self.group_widgets.values():
            rect = QRect(gw.grid.mapToGlobal(QPoint(0, 0)), gw.grid.size())
            if rect.adjusted(-8, -8, 8, 8).contains(global_pos):
                return gw.grid
        if self.buffer_widget and self.buffer_widget.isVisible():
            rect = QRect(self.buffer_widget.grid.mapToGlobal(QPoint(0, 0)), self.buffer_widget.grid.size())
            if rect.adjusted(-8, -8, 8, 8).contains(global_pos):
                return self.buffer_widget.grid
        return None

    def _grid_card_size(self, grid: DropGrid) -> int:
        if grid and grid.cards:
            return max(16, grid.cards[0].width())
        if grid and getattr(grid, "_last_size", 0) > 0:
            return max(16, int(grid._last_size))
        return 96

    def _update_card_drag(self, global_pos: QPoint) -> None:
        session = getattr(self, "_drag_session", None)
        if not session:
            return
        card = session["card"]
        new_pos = self.mapFromGlobal(global_pos - session["offset"])
        card.move(new_pos)
        card.raise_()

        target_grid = self._drag_target_grid(global_pos)
        if target_grid is None:
            return
        local = target_grid.mapFromGlobal(global_pos)
        pos = target_grid._insert_index(local)
        size = self._grid_card_size(target_grid)
        if session["target_grid"] is not target_grid:
            old = session["target_grid"]
            if old is not None:
                old.hide_placeholder()
            target_grid.show_placeholder(pos, size)
        else:
            target_grid.show_placeholder(pos, size)
        session["target_grid"] = target_grid
        session["target_pos"] = pos

    def _finish_card_drag(self, global_pos: QPoint) -> None:
        session = getattr(self, "_drag_session", None)
        if not session:
            return
        try:
            QApplication.instance().removeEventFilter(self)
        except Exception:
            pass
        card = session["card"]
        source_grid = session["source_grid"]
        target_grid = self._drag_target_grid(global_pos) or session.get("target_grid") or source_grid
        local = target_grid.mapFromGlobal(global_pos)
        target_pos = target_grid._insert_index(local) if self._drag_target_grid(global_pos) else session.get("target_pos", session.get("source_index", 0))
        for gw in self.group_widgets.values():
            gw.grid.hide_placeholder()
        if self.buffer_widget:
            self.buffer_widget.grid.hide_placeholder()

        card.setProperty("dragging", False)
        card.style().unpolish(card)
        card.style().polish(card)
        self._drag_session = None
        self._commit_card_drop(card, source_grid, target_grid, target_pos)

    def _cancel_card_drag(self) -> None:
        session = getattr(self, "_drag_session", None)
        if not session:
            return
        try:
            QApplication.instance().removeEventFilter(self)
        except Exception:
            pass
        card = session["card"]
        source_grid = session["source_grid"]
        source_index = session["source_index"]
        for gw in self.group_widgets.values():
            gw.grid.hide_placeholder()
        if self.buffer_widget:
            self.buffer_widget.grid.hide_placeholder()
        card.setProperty("dragging", False)
        card.style().unpolish(card)
        card.style().polish(card)
        self._drag_session = None
        self._commit_card_drop(card, source_grid, source_grid, source_index)

    def _commit_card_drop(self, card: CardWidget, source_grid: DropGrid, target_grid: DropGrid, pos: int) -> None:
        target_pos = max(0, min(pos, len(target_grid.cards)))
        card.setParent(target_grid)
        target_grid.insert_widget(card, target_pos)
        cell_index = card.cell.index
        for g in self.groups:
            if cell_index in g.items:
                g.items.remove(cell_index)
        if cell_index in self.buffer_items:
            self.buffer_items.remove(cell_index)
        if target_grid.zone_id == BUFFER_ID:
            self.buffer_items.insert(min(target_pos, len(self.buffer_items)), cell_index)
            card.set_number_visible(False)
        else:
            for g in self.groups:
                if g.id == target_grid.zone_id:
                    g.items.insert(min(target_pos, len(g.items)), cell_index)
                    break
            card.set_number_visible(False)
        for gw in self.group_widgets.values():
            gw.update_count()
        if self.buffer_widget:
            self.buffer_widget.update_count()
        self.status.showMessage("Перемещено")

    def eventFilter(self, obj, event):
        session = getattr(self, "_drag_session", None)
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
                return True
        return super().eventFilter(obj, event)

    def handle_drop(self, cell_index: int, zone: str, pos: int) -> None:
        # Fallback for old DnD path
        card = self._find_card(cell_index)
        target_grid = self._grid_for_zone(zone)
        if card is None or target_grid is None:
            return
        source_grid = None
        if self.buffer_widget and card in self.buffer_widget.grid.cards:
            source_grid = self.buffer_widget.grid
        if source_grid is None:
            for gw in self.group_widgets.values():
                if card in gw.grid.cards:
                    source_grid = gw.grid
                    break
        if source_grid is None:
            return
        if source_grid is target_grid:
            source_index = source_grid.cards.index(card)
            if source_index < pos:
                pos -= 1
            if source_index == pos:
                return
        source_grid.take_widget(card)
        target_grid.insert_widget(card, pos)
        # update model
        for g in self.groups:
            if cell_index in g.items:
                g.items.remove(cell_index)
        if cell_index in self.buffer_items:
            self.buffer_items.remove(cell_index)
        if zone == BUFFER_ID:
            self.buffer_items.insert(min(pos, len(self.buffer_items)), cell_index)
        else:
            for g in self.groups:
                if g.id == zone:
                    g.items.insert(min(pos, len(g.items)), cell_index)
                    break
        for gw in self.group_widgets.values():
            gw.update_count()
        if self.buffer_widget:
            self.buffer_widget.update_count()

    def open_relink(self, cell_index: int) -> None:
        # simple relink: allow editing tag text
        cell = self.cells.get(cell_index)
        if not cell:
            return
        text, ok = QFileDialog.getOpenFileName(self, "Выбрать изображение", os.path.dirname(cell.image or ""), "Images (*.png *.webp *.gif *.jpg *.jpeg)")
        if not ok:
            return
        cell.image = text
        card = self._find_card(cell_index)
        if card:
            card._pixmap = QPixmap(text)
            card.set_square(card._size)

    # ---------------- sliders / layout ----------------
    def _on_slider(self, value: int) -> None:
        value = max(8, min(40, int(value)))
        self.slider_label.setText(str(value))
        for gw in self.group_widgets.values():
            gw.grid.set_columns(value)

    def _on_buffer_slider(self, value: int) -> None:
        value = max(1, int(value))
        self.buffer_slider_label.setText(str(value))
        if self.buffer_widget:
            self.buffer_widget.grid.set_columns(value)

    def _toggle_buffer(self) -> None:
        self._set_buffer_visible(not self._buffer_visible)

    def _set_buffer_visible(self, visible: bool, preserve_width: bool = False) -> None:
        visible = bool(visible)
        already = hasattr(self, "_buffer_visible") and self._buffer_visible == visible
        if already:
            if visible and preserve_width and hasattr(self, "_buffer_width"):
                total = max(1, self.workspace.width())
                buffer_width = max(50, min(self._max_buffer_width(total), int(self._buffer_width)))
                self.workspace.setSizes([max(320, total - buffer_width), buffer_width])
            self._update_dynamic_ranges(preserve_values=True)
            self._refresh_card_sizes()
            return
        if not visible and getattr(self, "_buffer_visible", True) and not preserve_width:
            sizes = self.workspace.sizes()
            if len(sizes) == 2 and sizes[1] > 0:
                self._buffer_width = sizes[1]
        self._buffer_visible = visible
        self.buffer_widget.setVisible(visible)
        self.toggle_buffer.setText("Скрыть буфер" if visible else "Показать буфер")
        if hasattr(self, "_buffer_width"):
            total = max(1, self.workspace.width())
            if visible:
                buffer_width = max(50, min(self._max_buffer_width(total), int(self._buffer_width)))
                self.workspace.setSizes([max(320, total - buffer_width), buffer_width])
            else:
                self.workspace.setSizes([total, 0])
        self._update_dynamic_ranges(preserve_values=True)
        self._refresh_card_sizes()

    def _max_buffer_width(self, total_width: int | None = None) -> int:
        total = int(total_width if total_width is not None else self.workspace.width() or 1180)
        percentage_max = int(total * 0.60)
        preserve_main = total - 320
        return max(50, min(percentage_max, preserve_main))

    @staticmethod
    def _max_columns_for_width(available_width: int, minimum: int = 8) -> int:
        width = max(0, int(available_width))
        gap = 6
        cell_min = 32
        padding = 12
        return max(minimum, int((width - padding + gap) // (cell_min + gap))) if width else minimum

    def _update_dynamic_ranges(self, requested_main=None, requested_buffer=None, preserve_values: bool = False) -> None:
        main_minimum = 8
        main_hard_max = 40
        buffer_minimum = 1
        if not hasattr(self, "scroll"):
            return

        main_max = main_hard_max
        main_source = int(self.slider.value() if requested_main is None else requested_main)
        main_current = max(main_minimum, min(main_max, main_source))
        old_main = (self.slider.minimum(), self.slider.maximum(), self.slider.value())
        new_main = (main_minimum, main_max, main_current)
        if old_main != new_main:
            self.slider.blockSignals(True)
            self.slider.setRange(main_minimum, main_max)
            self.slider.setValue(main_current)
            self.slider.blockSignals(False)
            self.slider_label.setText(str(main_current))
            if old_main[2] != main_current:
                self._on_slider(main_current)
        else:
            if self.slider_label.text() != str(main_current):
                self.slider_label.setText(str(main_current))

        if self._buffer_visible:
            buffer_width = self.buffer_widget.grid.width() or max(0, self.buffer_widget.width() - 12)
            buffer_max = max(buffer_minimum, self._max_columns_for_width(buffer_width, buffer_minimum))
        elif requested_buffer is not None:
            pane_width = max(50, int(self._buffer_width or 320))
            buffer_max = max(buffer_minimum, self._max_columns_for_width(max(0, pane_width - 12), buffer_minimum))
        else:
            buffer_max = max(buffer_minimum, int(self.buffer_slider.maximum()))
        buffer_source = int(self.buffer_slider.value() if requested_buffer is None else requested_buffer)
        buffer_current = max(buffer_minimum, min(buffer_max, buffer_source))
        old_buf = (self.buffer_slider.minimum(), self.buffer_slider.maximum(), self.buffer_slider.value())
        new_buf = (buffer_minimum, buffer_max, buffer_current)
        if old_buf != new_buf:
            self.buffer_slider.blockSignals(True)
            self.buffer_slider.setRange(buffer_minimum, buffer_max)
            self.buffer_slider.setValue(buffer_current)
            self.buffer_slider.blockSignals(False)
            self.buffer_slider_label.setText(str(buffer_current))
            if old_buf[2] != buffer_current:
                self._on_buffer_slider(buffer_current)
        else:
            if self.buffer_slider_label.text() != str(buffer_current):
                self.buffer_slider_label.setText(str(buffer_current))

        if hasattr(self, "buffer_widget") and self.buffer_widget is not None:
            desired_max = self._max_buffer_width() if self._buffer_visible else 16777215
            if self.buffer_widget.maximumWidth() != desired_max:
                self.buffer_widget.setMaximumWidth(desired_max)

    def _refresh_card_sizes(self) -> None:
        for gw in self.group_widgets.values():
            gw.grid._apply_card_sizes()
        if self.buffer_widget and hasattr(self.buffer_widget, "grid"):
            self.buffer_widget.grid._apply_card_sizes()

    def _on_splitter_moved(self, _pos: int, _index: int) -> None:
        if self._buffer_visible:
            sizes = self.workspace.sizes()
            if len(sizes) == 2 and sizes[1] > 0:
                self._buffer_width = sizes[1]
        self._update_dynamic_ranges(preserve_values=True)
        self._refresh_card_sizes()

    def resizeEvent(self, event):  # type: ignore[override]
        super().resizeEvent(event)
        if not hasattr(self, "workspace"):
            return
        timer = getattr(self, "_resize_timer", None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(30)
            timer.timeout.connect(self._on_resize_debounced)
            self._resize_timer = timer
        timer.start(30)

    def _on_resize_debounced(self) -> None:
        if hasattr(self, "workspace"):
            self._update_dynamic_ranges(preserve_values=True)
            self._refresh_card_sizes()

    # ---------------- state ----------------
    def _restore_state(self) -> None:
        data, err = storage.load_json(storage.session_path())
        if err or not data:
            return
        try:
            self._buffer_visible = bool(data.get("buffer_visible", True))
            self._buffer_width = max(50, int(data.get("buffer_width", 320)))
            self.slider.setValue(max(8, min(40, int(data.get("columns_slider", self.slider.value())))))
            self.buffer_slider.setValue(max(1, int(data.get("buffer_columns", self.buffer_slider.value()))))

            self.cells = {}
            for cd in data.get("cells", []):
                try:
                    cell = Cell.from_dict(cd)
                    self.cells[int(cell.index)] = cell
                except Exception:
                    continue
            self.tags = [c.tag for c in self.cells.values()]

            groups = []
            for g in data.get("groups", []):
                groups.append(Group(
                    str(g.get("id", self._next_group_id())),
                    g.get("name", "Группа"),
                    [int(i) for i in g.get("items", [])],
                    bool(g.get("collapsed", False)),
                ))
            if not groups:
                groups = [Group(self._next_group_id(), "Группа 1", list(self.cells.keys()))]
            self.groups = groups
            self._group_counter = max([self._group_counter] + [int(g.id[1:]) for g in self.groups if g.id.startswith("g") and g.id[1:].isdigit()])
            self.buffer_items = [int(i) for i in data.get("buffer", [])]

            self._rebuild_zones()
            self._set_buffer_visible(self._buffer_visible, preserve_width=True)
            QTimer.singleShot(0, lambda: self._update_dynamic_ranges(preserve_values=True))
            self.status.showMessage(f"Сессия восстановлена: {len(self.cells)} эмодзи")
        except Exception as e:
            self.status.showMessage("Не удалось восстановить сессию: " + str(e))

    def closeEvent(self, event):
        try:
            files = []
            groups = [{"id": g.id, "name": g.name, "items": list(g.items), "collapsed": bool(getattr(g, "collapsed", False))} for g in self.groups]
            if self._buffer_visible:
                sizes = self.workspace.sizes()
                if len(sizes) == 2 and sizes[1] > 0:
                    self._buffer_width = sizes[1]
            data = storage.session_snapshot(
                files=files,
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
                self.status.showMessage("Не удалось сохранить сессию: " + err)
        except Exception:
            pass
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    icon_path = _app_icon_path()
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    window = MainWindow()
    if os.path.exists(icon_path):
        window.setWindowIcon(QIcon(icon_path))
    window.show()
    return app.exec()
