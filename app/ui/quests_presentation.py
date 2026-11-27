"""Desktop-only list rows and responsive layout for Quests."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QSplitter, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from app.ui import desktop_theme as theme


QUEST_ROW_DETAILS = Qt.ItemDataRole.UserRole + 1


class QuestRowDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(0, 60)

    def paint(self, painter, option, index):
        row = QStyleOptionViewItem(option)
        self.initStyleOption(row, index)
        name = row.text
        row.text = ""
        row.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, row, painter, row.widget)
        details = index.data(QUEST_ROW_DETAILS)
        if details is None:
            return
        trader, status, progress, pinned = details
        bounds = row.rect.adjusted(11, 3, -10, -3)
        painter.save()
        painter.setClipRect(row.rect)
        if row.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(row.rect.adjusted(2, 2, -2, -2), QColor(theme.OLIVE_DARK))
            painter.fillRect(row.rect.left(), row.rect.top() + 4, 3, row.rect.height() - 8, QColor(theme.OLIVE))

        if pinned:
            painter.setPen(QColor(theme.OLIVE))
            painter.drawText(bounds, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, "Pinned")

        font = QFont(row.font)
        font.setPixelSize(14)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(theme.TEXT))
        title_width = bounds.width() - (48 if pinned else 0)
        painter.drawText(bounds.x(), bounds.y() + 14,
                         painter.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, title_width))

        font.setPixelSize(12)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(theme.MUTED))
        for offset, line in ((32, f"{trader} \u00b7 {status}"), (48, progress)):
            painter.drawText(bounds.x(), bounds.y() + offset,
                             painter.fontMetrics().elidedText(line, Qt.TextElideMode.ElideRight, bounds.width()))
        painter.restore()


class QuestBrowserSplitter(QSplitter):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = event.size().width() < 760
        direction = Qt.Orientation.Vertical if compact else Qt.Orientation.Horizontal
        if self.orientation() != direction:
            self.setOrientation(direction)
            self.setSizes([110, 290] if compact else [325, 650])
