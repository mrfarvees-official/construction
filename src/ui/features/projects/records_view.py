"""Simple read only tables and audited forms for core construction records."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QComboBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from src.services.auth_service import AuthenticatedUser
from src.services.construction_records_service import ConstructionRecordsService


_LABELS = {"customers": "Customers", "worklocations": "Worklocations", "projects": "Projects"}


class RecordsView(QWidget):
    def __init__(self, actor: AuthenticatedUser, service: ConstructionRecordsService, resource: str) -> None:
        super().__init__()
        self.actor, self.service, self.resource = actor, service, resource
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 32)
        layout.setSpacing(14)
        title = QLabel(_LABELS[resource]); title.setObjectName("heading"); layout.addWidget(title)
        self.table = QTableWidget(); self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        layout.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        self.add = QPushButton("Add " + _LABELS[resource][:-1].lower())
        self.edit = QPushButton("Edit"); self.delete = QPushButton("Delete"); refresh = QPushButton("Refresh")
        for button in (self.add, self.edit, self.delete, refresh): buttons.addWidget(button)
        buttons.addStretch(1); layout.addLayout(buttons)
        self.add.setVisible(self._can("create")); self.edit.setVisible(self._can("update")); self.delete.setVisible(self._can("delete"))
        self.add.clicked.connect(lambda: self._edit())
        self.edit.clicked.connect(lambda: self._edit(self._selected()))
        self.delete.clicked.connect(self._delete); refresh.clicked.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self._update_controls)
        self.refresh()

    def _can(self, action: str) -> bool:
        return self.service.authorization.can(self.actor.roles, self.resource, action, user_id=self.actor.id)

    def refresh(self) -> None:
        try: rows = self.service.list(self.actor, self.resource)
        except Exception as exc: QMessageBox.warning(self, _LABELS[self.resource], str(exc)); rows = []
        columns = {"customers": [("Full name", "full_name"), ("Contact", "contact"), ("Address", "address_line1")], "worklocations": [("Address", "address_line1"), ("Line 2", "address_line2"), ("Line 3", "address_line3"), ("Coordinates", "coordinates")], "projects": [("Project", "name"), ("Type", "project_type"), ("Customer", "customer_name"), ("Worklocation", "location_label"), ("Description", "description")]}[self.resource]
        self._columns = columns
        self.table.setColumnCount(len(columns)); self.table.setHorizontalHeaderLabels([label for label, _ in columns]); self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column_index, (_, key) in enumerate(columns): self.table.setItem(row_index, column_index, QTableWidgetItem(str(row.get(key) or "")))
            self.table.item(row_index, 0).setData(Qt.ItemDataRole.UserRole, row["id"])
        self.table.resizeColumnsToContents(); self.table.horizontalHeader().setStretchLastSection(True)
        self._update_controls()

    def _update_controls(self) -> None:
        selected = self.table.currentRow() >= 0
        self.edit.setEnabled(selected and self._can("update"))
        self.delete.setEnabled(selected and self._can("delete"))

    def _selected(self):
        item = self.table.item(self.table.currentRow(), 0) if self.table.currentRow() >= 0 else None
        if item is None: return None
        record_id = int(item.data(Qt.ItemDataRole.UserRole))
        return next((row for row in self.service.list(self.actor, self.resource) if row["id"] == record_id), None)

    def _edit(self, existing=None) -> None:
        dialog = QDialog(self); dialog.setWindowTitle(("Edit " if existing else "Add ") + _LABELS[self.resource][:-1].lower()); form = QFormLayout(dialog)
        fields = {}
        definitions = {"customers": [("full_name", "Full name"), ("contact", "Contact"), ("address_line1", "Address line 1"), ("address_line2", "Address line 2"), ("address_line3", "Address line 3")], "worklocations": [("coordinates", "Coordinates (optional)"), ("address_line1", "Address line 1"), ("address_line2", "Address line 2"), ("address_line3", "Address line 3")], "projects": [("name", "Project name"), ("project_type", "Type"), ("customer_id", "Customer"), ("worklocation_id", "Worklocation"), ("description", "Description")]}[self.resource]
        for key, label in definitions:
            if key in ("project_type", "customer_id", "worklocation_id"):
                widget = QComboBox()
                if key == "project_type":
                    widget.addItem("New construction", "new_construction")
                    widget.addItem("Renovation", "renovation")
                    if existing is not None:
                        widget.setCurrentIndex(max(widget.findData(existing.get(key)), 0))
                else:
                    table = "customers" if key == "customer_id" else "worklocations"
                    for row in self.service.data.list(table): widget.addItem(row.get("full_name") or row.get("address_line1") or f"#{row['id']}", row["id"])
                if existing is not None:
                    index = widget.findData(existing.get(key)); widget.setCurrentIndex(max(index, 0))
            else:
                widget = QLineEdit(str(existing.get(key, "") if existing else ""))
            fields[key] = widget; form.addRow(label, widget)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted: return
        values = {key: widget.currentData() if isinstance(widget, QComboBox) else widget.text().strip() for key, widget in fields.items()}
        try: self.service.save(self.actor, self.resource, existing["id"] if existing else None, values)
        except Exception as exc: QMessageBox.warning(self, _LABELS[self.resource], str(exc)); return
        self.refresh()

    def _delete(self) -> None:
        row = self._selected()
        if row is None: return
        answer = QMessageBox.question(self, "Delete record", "Delete the selected record?")
        if answer != QMessageBox.StandardButton.Yes: return
        try: self.service.delete(self.actor, self.resource, row["id"])
        except Exception as exc: QMessageBox.warning(self, _LABELS[self.resource], str(exc)); return
        self.refresh()
