"""Administrator settings for business input verification rules."""

from __future__ import annotations

import json
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.infrastructure.database.business.base import BusinessBase
from src.services.auth_service import AuthenticatedUser
from src.services.business_data_verification_service import (
    RULE_TYPES,
    BusinessDataVerificationService,
)
from src.services.data_controller import DataController
from src.ui.features.users.user_management_view import (
    _ContentFitTableWidget,
    _typed_confirmation,
)
from src.ui.shared.searchable_combo_box import SearchableComboBox

_RESOURCES = {
    "users": "Users",
    "user_roles": "User roles",
    "subjects": "People and groups",
    "policies": "Permissions",
    "conditions": "Permission conditions",
    "resources": "System areas",
    "actions": "Activities",
    "audit_logs": "Audit history",
    "company_profiles": "Company information",
    "verifications": "Verification rules",
    "projects": "Projects",
    "work_orders": "Work orders",
    "schedule": "Schedule",
    "team": "Team",
    "reports": "Reports",
}
_RULE_LABELS = {
    "required": "Required",
    "regex": "Matches a pattern",
    "email": "Email address",
    "url": "Website address",
    "min_length": "Minimum text length",
    "max_length": "Maximum text length",
    "one_of": "One of these values",
    "number_min": "Minimum number",
    "number_max": "Maximum number",
    "integer": "Whole number",
}


class VerificationSettingsView(QWidget):
    def __init__(
        self,
        actor: AuthenticatedUser,
        data: DataController,
        service: BusinessDataVerificationService,
    ) -> None:
        super().__init__()
        self.actor = actor
        self.data = data
        self.service = service
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(12)
        intro = QLabel(
            "Set checks for business data fields. Active rules are always evaluated; "
            "enforced failures block the save, while advisory failures are recorded in diagnostics."
        )
        intro.setObjectName("mutedText")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Search verification rules by area, field, check, or message")
        self.search.textChanged.connect(self._filter_rules)
        layout.addWidget(self.search)
        self.table = _ContentFitTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Area", "Field", "Check", "Setting", "Failure message", "Mode"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table, 1)
        controls = QHBoxLayout()
        self.add_button = QPushButton("Add check")
        self.edit_button = QPushButton("Change check")
        self.delete_button = QPushButton("Delete check")
        self.refresh_button = QPushButton("Refresh")
        for button in (self.add_button, self.edit_button, self.delete_button, self.refresh_button):
            controls.addWidget(button)
        controls.addStretch(1)
        layout.addLayout(controls)
        self.add_button.clicked.connect(self._add)
        self.edit_button.clicked.connect(self._edit)
        self.delete_button.clicked.connect(self._delete)
        self.refresh_button.clicked.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self._update_controls)
        self.refresh()

    def refresh(self) -> None:
        try:
            rules = self.service.list_rules(self.actor)
        except PermissionError:
            self.setEnabled(False)
            return
        except Exception as exc:
            QMessageBox.warning(self, "Verification settings", str(exc))
            return
        self.table.setRowCount(len(rules))
        for row, rule in enumerate(rules):
            values = (
                _RESOURCES.get(rule["resource_key"], rule["resource_key"].replace("_", " ").title()),
                rule["field_key"].replace("_", " ").title(),
                _RULE_LABELS.get(rule["rule_type"], rule["rule_type"].replace("_", " ").title()),
                self._display_value(rule),
                rule["failure_message"],
                "Enforced" if rule["enforced"] else "Advisory",
            )
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, rule["id"])
                self.table.setItem(row, column, item)
        self.table.fit_columns()
        self._filter_rules(self.search.text())
        self._update_controls()

    def _filter_rules(self, query: str) -> None:
        needle = query.strip().casefold()
        for row in range(self.table.rowCount()):
            matches = not needle or any(
                needle in (self.table.item(row, column).text().casefold()
                           if self.table.item(row, column) is not None else "")
                for column in range(self.table.columnCount())
            )
            self.table.setRowHidden(row, not matches)

    def _selected(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        rule_id = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        try:
            rules = self.service.list_rules(self.actor)
        except PermissionError:
            return None
        return next((rule for rule in rules if rule["id"] == rule_id), None)

    def _update_controls(self) -> None:
        selected = self.table.currentRow() >= 0 and self.isEnabled()
        self.edit_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)

    def _add(self) -> None:
        self._open_editor()

    def _edit(self) -> None:
        rule = self._selected()
        if rule is not None:
            self._open_editor(rule)

    def _delete(self) -> None:
        rule = self._selected()
        if rule is None:
            return
        if not _typed_confirmation(
            self,
            "Delete verification check",
            f"Delete the check for {rule['field_key'].replace('_', ' ')}? Type confirm to continue.",
        ):
            return
        try:
            self.service.delete_rule(self.actor, rule["id"])
        except PermissionError:
            return
        except Exception as exc:
            QMessageBox.warning(self, "Verification settings", str(exc))
            return
        self.refresh()

    def _open_editor(self, rule: dict | None = None) -> None:
        dialog = _VerificationRuleDialog(self, rule)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.save_rule(self.actor, **dialog.values(), rule_id=rule["id"] if rule else None)
        except PermissionError:
            return
        except Exception as exc:
            QMessageBox.warning(self, "Verification settings", str(exc))
            return
        self.refresh()

    @staticmethod
    def _display_value(rule: dict) -> str:
        value = rule.get("rule_value")
        if value is None:
            return "—"
        if rule["rule_type"] == "one_of":
            try:
                return ", ".join(str(item) for item in json.loads(value))
            except (TypeError, ValueError):
                pass
        return str(value)


class _VerificationRuleDialog(QDialog):
    def __init__(self, parent: QWidget, rule: dict | None = None) -> None:
        super().__init__(parent)
        self.rule = rule
        self.setWindowTitle("Change verification check" if rule else "Add verification check")
        self.setMinimumSize(560, 440)
        self.resize(640, 540)
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        form = QFormLayout(content)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.resource = SearchableComboBox()
        for key, label in _RESOURCES.items():
            self.resource.addItem(label, key)
        self.field = SearchableComboBox()
        self.rule_type = SearchableComboBox()
        for key in sorted(RULE_TYPES, key=lambda value: _RULE_LABELS[value]):
            self.rule_type.addItem(_RULE_LABELS[key], key)
        self.rule_value = QLineEdit()
        self.rule_value.setPlaceholderText("A pattern, limit, or allowed values")
        self.failure_message = QLineEdit()
        self.failure_message.setPlaceholderText("Explain what the person should correct")
        self.enforced = QCheckBox("Block the save when this check fails")
        self.enabled = QCheckBox("Check this field")
        self.enforced.setChecked(True)
        self.enabled.setChecked(True)
        form.addRow("Business area", self.resource)
        form.addRow("Field", self.field)
        form.addRow("Check type", self.rule_type)
        form.addRow("Check setting", self.rule_value)
        form.addRow("Failure message", self.failure_message)
        form.addRow("Enforcement", self.enforced)
        form.addRow("Availability", self.enabled)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self.resource.currentIndexChanged.connect(self._load_fields)
        self.rule_type.currentIndexChanged.connect(self._update_value_state)

        if rule:
            self._select(self.resource, rule["resource_key"])
            self._load_fields()
            self.field.setCurrentText(rule["field_key"])
            self._select(self.rule_type, rule["rule_type"])
            self.rule_value.setText(rule.get("rule_value") or "")
            self.failure_message.setText(rule["failure_message"])
            self.enforced.setChecked(bool(rule["enforced"]))
            self.enabled.setChecked(bool(rule["enabled"]))
        else:
            self._load_fields()
            self.failure_message.setText("The value is not valid.")
        self._update_value_state()

    def _load_fields(self) -> None:
        current = self.field.currentText()
        self.field.clear()
        key = self.resource.currentData()
        if not isinstance(key, str):
            key = self.resource.currentText().strip().casefold().replace(" ", "_")
        table = BusinessBase.metadata.tables.get(key)
        if table is not None:
            for column in table.columns:
                field_key = column.name
                self.field.addItem(field_key.replace("_", " ").title(), field_key)
        if key == "users":
            self.field.addItem("Password", "password")
        self.field.setCurrentText(current)

    def _update_value_state(self) -> None:
        needs_value = self.rule_type.currentData() in {
            "regex", "min_length", "max_length", "one_of", "number_min", "number_max"
        }
        self.rule_value.setEnabled(needs_value)
        self.rule_value.setPlaceholderText(
            "Comma-separated allowed values" if self.rule_type.currentData() == "one_of"
            else "Regular expression" if self.rule_type.currentData() == "regex"
            else "Enter a limit" if needs_value
            else "This check has no setting"
        )

    def values(self) -> dict:
        resource_key = self.resource.currentData()
        if not isinstance(resource_key, str):
            resource_key = self.resource.currentText().strip().casefold().replace(" ", "_")
        field_key = self.field.currentData()
        if not isinstance(field_key, str):
            field_key = self.field.currentText().strip().casefold().replace(" ", "_")
        return {
            "resource_key": resource_key,
            "field_key": field_key,
            "rule_type": str(self.rule_type.currentData()),
            "rule_value": self.rule_value.text() or None,
            "failure_message": self.failure_message.text(),
            "enforced": self.enforced.isChecked(),
            "enabled": self.enabled.isChecked(),
        }

    @staticmethod
    def _select(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)
        else:
            combo.setCurrentText(value.replace("_", " ").title())
