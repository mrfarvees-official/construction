"""Searchable dropdowns for dialogs with long option lists."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QCompleter


class SearchableComboBox(QComboBox):
    """A dropdown that filters options as the user types and rejects free text."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.lineEdit().setPlaceholderText("Type to search options")
        completer = QCompleter(self.model(), self)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.setCompleter(completer)
        self.view().setMinimumWidth(self.width())

    def currentData(self, role=Qt.ItemDataRole.UserRole):
        index = self.currentIndex()
        if index < 0 or self.currentText().casefold() != self.itemText(index).casefold():
            return None
        return super().currentData(role)

    def showPopup(self) -> None:
        self.view().setMinimumWidth(self.width())
        super().showPopup()
