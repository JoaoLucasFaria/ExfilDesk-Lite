"""Bind clickable table headers to an existing sort selector."""

from PySide6.QtCore import Qt


def bind_sort_header(table, combo, columns):
    """Map each column to its first and second sort option data."""
    header = table.horizontalHeader()
    header.setProperty("role", "sortableHeader")
    header.setSectionsClickable(True)
    labels = [table.horizontalHeaderItem(column).text() for column in range(len(columns))]

    def update_indicator():
        selection = combo.currentData()
        active = False
        for column, options in enumerate(columns):
            order = next((direction for option, direction in options if selection == option), None)
            label = labels[column]
            if order is not None:
                active = True
                header.setSortIndicator(column, order)
                label += " ↑" if order == Qt.SortOrder.AscendingOrder else " ↓"
            table.horizontalHeaderItem(column).setText(label)
        header.setSortIndicatorShown(active)

    def change_sort(column):
        first, second = columns[column]
        option = second if combo.currentData() == first[0] else first
        combo.setCurrentIndex(combo.findData(option[0]))

    combo.currentIndexChanged.connect(update_indicator)
    header.sectionClicked.connect(change_sort)
    update_indicator()
