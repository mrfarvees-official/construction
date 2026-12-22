"""Friendly, form based PBAC permission editor."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.services.auth_service import AuthenticatedUser
from src.services.permission_management_service import PermissionManagementService
from src.ui.features.users.user_management_view import (
    _ContentFitTableWidget,
    _typed_confirmation,
)
from src.ui.shared.searchable_combo_box import SearchableComboBox


class PermissionManagementDialog(QDialog):
    """Manage allowed or blocked actions for one person or group at a time."""

    def __init__(self, actor: AuthenticatedUser, service: PermissionManagementService, parent=None):
        super().__init__(parent)
        self.actor = actor
        self.service = service
        self._policies: list[dict[str, Any]] = []
        self._editing_policy_id: int | None = None
        self.setWindowTitle("Permission management")
        self.setMinimumSize(760, 560)
        self.resize(940, 720)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        subject_form = QFormLayout()
        self.subject_combo = SearchableComboBox()
        subject_form.addRow("Apply permissions to", self.subject_combo)
        layout.addLayout(subject_form)

        self.policy_search = QLineEdit()
        self.policy_search.setClearButtonEnabled(True)
        self.policy_search.setPlaceholderText("Search permissions by area, activity, access, or condition")
        self.policy_search.textChanged.connect(self._filter_policies)
        layout.addWidget(self.policy_search)
        self.policy_table = _ContentFitTableWidget(0, 4)
        self.policy_table.setHorizontalHeaderLabels(
            ["Area", "Activity", "Access", "When"]
        )
        self.policy_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.policy_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.policy_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.policy_table.setShowGrid(True)
        self.policy_table.setAlternatingRowColors(True)
        self.policy_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        layout.addWidget(self.policy_table, 2)

        policy_controls = QHBoxLayout()
        self.add_button = QPushButton("Add permission")
        self.edit_button = QPushButton("Change permission")
        self.withdraw_button = QPushButton("Withdraw permission")
        for button in (self.add_button, self.edit_button, self.withdraw_button):
            policy_controls.addWidget(button)
        policy_controls.addStretch(1)
        layout.addLayout(policy_controls)

        self.editor = QGroupBox("Permission details")
        editor_layout = QVBoxLayout(self.editor)
        policy_form = QFormLayout()
        self.resource_combo = SearchableComboBox()
        self.resource_combo.addItem("All areas", "*")
        for key, label in service.resource_options():
            self.resource_combo.addItem(label, key)
        self.action_combo = SearchableComboBox()
        self.action_combo.addItem("All activities", "*")
        for key, label in service.action_options():
            self.action_combo.addItem(label, key)
        self.effect_combo = SearchableComboBox()
        self.effect_combo.addItem("Grant access", "allow")
        self.effect_combo.addItem("Block access", "deny")
        policy_form.addRow("Area", self.resource_combo)
        policy_form.addRow("Activity", self.action_combo)
        policy_form.addRow("Decision", self.effect_combo)
        editor_layout.addLayout(policy_form)

        condition_heading = QHBoxLayout()
        condition_label = QLabel("Conditions")
        condition_label.setObjectName("formHeading")
        add_condition_button = QPushButton("Add condition")
        condition_heading.addWidget(condition_label)
        condition_heading.addStretch(1)
        condition_heading.addWidget(add_condition_button)
        editor_layout.addLayout(condition_heading)
        condition_hint = QLabel("Every condition must match. Leave empty to apply every time.")
        condition_hint.setObjectName("mutedText")
        condition_hint.setWordWrap(True)
        editor_layout.addWidget(condition_hint)

        self.condition_scroll = QScrollArea()
        self.condition_scroll.setWidgetResizable(True)
        self.condition_scroll.setMinimumHeight(90)
        self.condition_scroll.setMaximumHeight(190)
        self.condition_container = QWidget()
        self.condition_layout = QVBoxLayout(self.condition_container)
        self.condition_layout.setContentsMargins(0, 0, 0, 0)
        self.condition_layout.setSpacing(8)
        self.condition_layout.addStretch(1)
        self.condition_scroll.setWidget(self.condition_container)
        editor_layout.addWidget(self.condition_scroll)

        editor_buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        editor_buttons.accepted.connect(self._save)
        editor_buttons.rejected.connect(self._hide_editor)
        editor_layout.addWidget(editor_buttons)
        layout.addWidget(self.editor, 2)
        self.editor.hide()

        self.subject_combo.currentIndexChanged.connect(self._refresh_policies)
        self.policy_table.itemSelectionChanged.connect(self._update_controls)
        self.add_button.clicked.connect(self._add)
        self.edit_button.clicked.connect(self._edit)
        self.withdraw_button.clicked.connect(self._withdraw)
        add_condition_button.clicked.connect(lambda: self._add_condition())

        self.add_button.setVisible(self._can("create"))
        self.edit_button.setVisible(self._can("update"))
        self.withdraw_button.setVisible(self._can("delete"))
        self._load_subjects()

    def _can(self, action: str) -> bool:
        return self.service.authorization.can(
            self.actor.roles, "policies", action, user_id=self.actor.id
        )

    def _load_subjects(self) -> None:
        try:
            subjects = self.service.list_subjects(self.actor)
        except PermissionError:
            self.reject()
            return
        except Exception as exc:
            self._error(exc)
            self.reject()
            return
        for subject in subjects:
            self.subject_combo.addItem(
                subject["label"], (subject["type"], subject["key"])
            )
        if not subjects:
            self.subject_combo.setEnabled(False)
            self.add_button.setEnabled(False)
        else:
            self._refresh_policies()

    def _subject(self) -> tuple[str, str] | None:
        value = self.subject_combo.currentData()
        return value if isinstance(value, tuple) and len(value) == 2 else None

    def _refresh_policies(self) -> None:
        subject = self._subject()
        if subject is None:
            self._policies = []
            self.policy_table.setRowCount(0)
            return
        try:
            self._policies = self.service.list_policies(self.actor, *subject)
        except PermissionError:
            self._policies = []
        except Exception as exc:
            self._policies = []
            self._error(exc)
        labels = {
            key: label
            for key, label in self.service.resource_options() + self.service.action_options()
        }
        self.policy_table.setRowCount(len(self._policies))
        for row, policy in enumerate(self._policies):
            values = (
                "All areas"
                if policy["resource_key"] == "*"
                else labels.get(
                    policy["resource_key"],
                    policy["resource_key"].replace("_", " ").title(),
                ),
                "All activities"
                if policy["action_key"] == "*"
                else labels.get(
                    policy["action_key"],
                    policy["action_key"].replace("_", " ").title(),
                ),
                "Granted" if policy["effect"] == "allow" else "Blocked",
                policy["condition_summary"],
            )
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                item.setData(Qt.ItemDataRole.UserRole, policy["id"])
                item.setData(Qt.ItemDataRole.UserRole + 1, policy["editable_conditions"])
                self.policy_table.setItem(row, column, item)
        self.policy_table.fit_columns()
        self._filter_policies(self.policy_search.text())
        self._update_controls()

    def _filter_policies(self, query: str) -> None:
        needle = query.strip().casefold()
        for row in range(self.policy_table.rowCount()):
            matches = not needle or any(
                needle in (self.policy_table.item(row, column).text().casefold()
                           if self.policy_table.item(row, column) is not None else "")
                for column in range(self.policy_table.columnCount())
            )
            self.policy_table.setRowHidden(row, not matches)

    def _update_controls(self) -> None:
        row = self.policy_table.currentRow()
        selected = self._policies[row] if 0 <= row < len(self._policies) else None
        subject = self._subject()
        protected = bool(
            selected and subject and subject[0] == "role" and subject[1] in {"admin", "system_developer"}
        )
        self.edit_button.setEnabled(selected is not None and not protected and self._can("update"))
        self.withdraw_button.setEnabled(selected is not None and not protected and self._can("delete"))

    def _add(self) -> None:
        self._editing_policy_id = None
        self.resource_combo.setCurrentIndex(0)
        self.action_combo.setCurrentIndex(0)
        self.effect_combo.setCurrentIndex(0)
        self._clear_conditions()
        self.editor.show()

    def _edit(self) -> None:
        row = self.policy_table.currentRow()
        if row < 0 or row >= len(self._policies):
            return
        policy = self._policies[row]
        if not policy["editable_conditions"]:
            QMessageBox.information(
                self,
                "Permission details",
                "This permission includes a condition that cannot be changed with the available choices.",
            )
            return
        self._editing_policy_id = policy["id"]
        self._select_data(self.resource_combo, policy["resource_key"])
        self._select_data(self.action_combo, policy["action_key"])
        self._select_data(self.effect_combo, policy["effect"])
        self._clear_conditions()
        for condition in policy["condition_forms"]:
            if condition is not None:
                self._add_condition(condition)
        self.editor.show()

    def _save(self) -> None:
        subject = self._subject()
        if subject is None:
            return
        conditions = [row.value() for row in self._condition_rows()]
        try:
            self.service.save_policy(
                self.actor,
                *subject,
                str(self.resource_combo.currentData()),
                str(self.action_combo.currentData()),
                str(self.effect_combo.currentData()),
                conditions,
                self._editing_policy_id,
            )
        except PermissionError:
            self._hide_editor()
            return
        except Exception as exc:
            self._error(exc)
            return
        self._hide_editor()
        self._refresh_policies()

    def _withdraw(self) -> None:
        row = self.policy_table.currentRow()
        if row < 0 or row >= len(self._policies):
            return
        policy = self._policies[row]
        if not _typed_confirmation(
            self,
            "Withdraw permission",
            "This removes the selected permission. Type confirm to continue.",
        ):
            return
        try:
            self.service.withdraw_policy(self.actor, policy["id"])
        except PermissionError:
            return
        except Exception as exc:
            self._error(exc)
            return
        self._refresh_policies()

    def _add_condition(self, condition: dict[str, str] | None = None) -> None:
        row = _ConditionRow(self.service.condition_options(), condition)
        self.condition_layout.insertWidget(self.condition_layout.count() - 1, row)
        row.remove_requested.connect(lambda: self._remove_condition(row))

    def _condition_rows(self) -> list[_ConditionRow]:
        return [
            item.widget()
            for index in range(self.condition_layout.count() - 1)
            if isinstance((item := self.condition_layout.itemAt(index)).widget(), _ConditionRow)
        ]

    def _remove_condition(self, row: _ConditionRow) -> None:
        self.condition_layout.removeWidget(row)
        row.deleteLater()

    def _clear_conditions(self) -> None:
        for row in self._condition_rows():
            self._remove_condition(row)

    def _hide_editor(self) -> None:
        self.editor.hide()
        self._editing_policy_id = None

    def _error(self, error: Exception) -> None:
        if not isinstance(error, PermissionError):
            QMessageBox.warning(self, "Permission management", str(error))

    @staticmethod
    def _select_data(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)


class _ConditionRow(QWidget):
    remove_requested = Signal()

    def __init__(
        self,
        choices: dict[str, tuple[str, list[tuple[str, Any]]]],
        initial: dict[str, str] | None = None,
    ) -> None:
        super().__init__()
        self.choices = choices
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.field = SearchableComboBox()
        self.field.addItems(list(choices))
        self.operator = SearchableComboBox()
        self.operator.addItem("is", "is")
        self.operator.addItem("is not", "is_not")
        self.value_combo = SearchableComboBox()
        self.remove_button = QPushButton("Remove")
        layout.addWidget(self.field, 2)
        layout.addWidget(self.operator, 1)
        layout.addWidget(self.value_combo, 2)
        layout.addWidget(self.remove_button)
        self.field.currentTextChanged.connect(self._update_values)
        self.remove_button.clicked.connect(self.remove_requested.emit)
        self._update_values(self.field.currentText())
        if initial:
            self.field.setCurrentText(initial["field"])
            self._select_data(self.operator, initial["operator"])
            self._select_data(self.value_combo, initial["value"])
        else:
            self._update_values(self.field.currentText())

    def _update_values(self, field: str) -> None:
        if field not in self.choices:
            self.value_combo.clear()
            return
        selected = self.value_combo.currentData()
        self.value_combo.clear()
        _, options = self.choices[field]
        for label, value in options:
            self.value_combo.addItem(label, str(value))
        self._select_data(self.value_combo, str(selected) if selected is not None else "")

    def value(self) -> dict[str, str]:
        return {
            "field": self.field.currentText(),
            "operator": str(self.operator.currentData()),
            "value": str(self.value_combo.currentData()),
        }

    @staticmethod
    def _select_data(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)
