"""Policy controlled company user management workspace."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from src.services.auth_service import AuthenticatedUser
from src.services.permission_management_service import PermissionManagementService
from src.services.role_management_service import RoleManagementService
from src.services.user_management_service import UserManagementService
from src.ui.shared.searchable_combo_box import SearchableComboBox


class UserManagementView(QWidget):
    def __init__(self, actor: AuthenticatedUser, service: UserManagementService) -> None:
        super().__init__()
        self.actor = actor
        self.service = service
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 32)
        layout.setSpacing(16)
        heading = QLabel("Users")
        heading.setObjectName("heading")
        subtitle = QLabel("Manage the people who can access this company workspace.")
        subtitle.setObjectName("mutedText")
        layout.addWidget(heading)
        layout.addWidget(subtitle)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        users_page = QWidget()
        users_layout = QVBoxLayout(users_page)
        users_layout.setContentsMargins(0, 12, 0, 0)
        users_layout.setSpacing(12)
        self.tabs.addTab(users_page, "Users")

        self.user_search = QLineEdit()
        self.user_search.setClearButtonEnabled(True)
        self.user_search.setPlaceholderText("Search users by name, email, role, or status")
        self.user_search.textChanged.connect(self._filter_users)
        users_layout.addWidget(self.user_search)
        self.table = _ContentFitTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Name", "Email", "Roles", "Status"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        users_layout.addWidget(self.table, 1)

        controls = QHBoxLayout()
        self.create_button = QPushButton("Create user")
        self.suspend_button = QPushButton("Suspend / reactivate")
        self.edit_button = QPushButton("Edit details")
        self.roles_button = QPushButton("Change roles")
        self.delete_button = QPushButton("Delete user")
        self.permissions_button = QPushButton("Manage permissions")
        self.refresh_button = QPushButton("Refresh")
        for button in (
            self.create_button,
            self.suspend_button,
            self.edit_button,
            self.roles_button,
            self.delete_button,
            self.permissions_button,
            self.refresh_button,
        ):
            controls.addWidget(button)
        controls.addStretch(1)
        users_layout.addLayout(controls)
        self.create_button.setVisible(self._can("create"))
        self.suspend_button.setVisible(self._can("update"))
        self.edit_button.setVisible(self._can("update"))
        self.roles_button.setVisible(self._can("update"))
        self.delete_button.setVisible(self._can("delete"))
        self.permissions_button.setVisible(self._can_permission_management())
        self.create_button.clicked.connect(self._create_user)
        self.suspend_button.clicked.connect(self._toggle_active)
        self.edit_button.clicked.connect(self._edit_details)
        self.roles_button.clicked.connect(self._change_roles)
        self.delete_button.clicked.connect(self._delete_user)
        self.permissions_button.clicked.connect(self._manage_permissions)
        self.refresh_button.clicked.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self._update_controls)
        self.refresh()

        if set(actor.roles).intersection({"admin", "system_developer"}) and service.authorization.can(
            actor.roles, "roles", "view", user_id=actor.id
        ):
            role_service = RoleManagementService(service.data, service.audit, service.authorization)
            self.roles_panel = _RolesPanel(actor, role_service)
            self.tabs.addTab(self.roles_panel, "Roles")

    def _can(self, action: str) -> bool:
        return self.service.authorization.can(
            self.actor.roles, "users", action, user_id=self.actor.id
        )

    def _can_permission_management(self) -> bool:
        return bool(
            set(self.actor.roles).intersection({"admin", "system_developer"})
            and self.service.authorization.can(
                self.actor.roles, "policies", "view", user_id=self.actor.id
            )
        )

    def _manage_permissions(self) -> None:
        if not self._can_permission_management():
            return
        from src.ui.features.users.permission_management_dialog import PermissionManagementDialog

        permissions = PermissionManagementService(
            self.service.data, self.service.audit, self.service.authorization
        )
        dialog = PermissionManagementDialog(self.actor, permissions, self)
        dialog.exec()

    def refresh(self) -> None:
        try:
            users = self.service.list_users(self.actor)
        except Exception as exc:
            self._error(str(exc))
            users = []
        self.table.setRowCount(len(users))
        for row, user in enumerate(users):
            values = (
                user["full_name"],
                user["email"],
                ", ".join(user["roles"]) or "No role",
                "Active" if user["is_active"] else "Suspended",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                item.setData(Qt.ItemDataRole.UserRole, user["id"])
                self.table.setItem(row, column, item)
        self.table.fit_columns()
        self._filter_users(self.user_search.text())
        self._update_controls()

    def _filter_users(self, query: str) -> None:
        needle = query.strip().casefold()
        for row in range(self.table.rowCount()):
            matches = not needle or any(
                needle in (self.table.item(row, column).text().casefold()
                           if self.table.item(row, column) is not None else "")
                for column in range(self.table.columnCount())
            )
            self.table.setRowHidden(row, not matches)

    def _selected(self) -> tuple[int, dict[str, object]] | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        user_id = item.data(Qt.ItemDataRole.UserRole)
        try:
            user = next(user for user in self.service.list_users(self.actor) if user["id"] == user_id)
        except (StopIteration, PermissionError):
            return None
        return int(user_id), user

    def _update_controls(self) -> None:
        has_selection = self.table.currentRow() >= 0
        self.suspend_button.setEnabled(has_selection and self._can("update"))
        self.edit_button.setEnabled(has_selection and self._can("update"))
        self.roles_button.setEnabled(has_selection and self._can("update"))
        self.delete_button.setEnabled(has_selection and self._can("delete"))

    def _create_user(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Create user")
        dialog.setMinimumSize(520, 340)
        dialog.resize(560, 380)
        form = QFormLayout(dialog)
        name = QLineEdit()
        email = QLineEdit()
        password = QLineEdit()
        password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Full name", name)
        form.addRow("Company email", email)
        form.addRow("Initial password", password)
        role = self._role_dropdown("admin")
        form.addRow("Role", role)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Create")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.create_user(
                self.actor,
                email.text(),
                name.text(),
                password.text(),
                [str(role.currentData())] if role.currentData() else [],
            )
        except Exception as exc:
            self._error(str(exc))
            return
        password.clear()
        self.refresh()

    def _toggle_active(self) -> None:
        selected = self._selected()
        if selected is None:
            return
        user_id, user = selected
        active = not bool(user["is_active"])
        operation = "reactivate" if active else "suspend"
        if not _typed_confirmation(
            self,
            f"{operation.title()} user",
            f"You are about to {operation} {user['full_name']} ({user['email']}).",
        ):
            return
        try:
            self.service.set_active(self.actor, user_id, active)
        except Exception as exc:
            self._error(str(exc))
            return
        self.refresh()

    def _change_roles(self) -> None:
        selected = self._selected()
        if selected is None:
            return
        user_id, user = selected
        dialog = QDialog(self)
        dialog.setWindowTitle("Change user roles")
        dialog.setMinimumSize(500, 220)
        dialog.resize(540, 240)
        form = QFormLayout(dialog)
        roles = user.get("roles")
        selected_role = str(roles[0]) if isinstance(roles, (list, tuple)) and roles else ""
        role = self._role_dropdown(selected_role)
        form.addRow("Role", role)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.set_roles(
                self.actor,
                user_id,
                [str(role.currentData())] if role.currentData() else [],
            )
        except Exception as exc:
            self._error(str(exc))
            return
        self.refresh()

    def _edit_details(self) -> None:
        selected = self._selected()
        if selected is None:
            return
        user_id, user = selected
        dialog = QDialog(self)
        dialog.setWindowTitle("Edit user details")
        dialog.setMinimumSize(520, 220)
        dialog.resize(560, 250)
        form = QFormLayout(dialog)
        name = QLineEdit(str(user["full_name"]))
        email = QLineEdit(str(user["email"]))
        form.addRow("Full name", name)
        form.addRow("Company email", email)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.update_details(self.actor, user_id, email.text(), name.text())
        except Exception as exc:
            self._error(str(exc))
            return
        self.refresh()

    def _delete_user(self) -> None:
        selected = self._selected()
        if selected is None:
            return
        user_id, user = selected
        if not _typed_confirmation(
            self,
            "Delete user",
            f"Delete {user['full_name']} ({user['email']})? This cannot be undone.",
        ):
            return
        try:
            self.service.delete_user(self.actor, user_id)
        except Exception as exc:
            self._error(str(exc))
            return
        self.refresh()

    def _role_dropdown(self, selected: str) -> QComboBox:
        dropdown = SearchableComboBox()
        subjects = self.service.data.list("subjects", {"subject_type": "role"})
        for row in subjects:
            if row.get("enabled", True):
                role = row["subject_key"]
                dropdown.addItem(role.replace("_", " ").title(), role)
        index = dropdown.findData(selected)
        dropdown.setCurrentIndex(index if index >= 0 else 0)
        return dropdown

    def _error(self, message: str) -> None:
        if message.startswith("You do not have permission"):
            return
        QMessageBox.warning(self, "User management", message)


class _RolesPanel(QWidget):
    def __init__(self, actor: AuthenticatedUser, service: RoleManagementService) -> None:
        super().__init__()
        self.actor = actor
        self.service = service
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(12)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Search roles by name, type, users, or policies")
        self.search.textChanged.connect(self._filter_roles)
        layout.addWidget(self.search)
        hint = QLabel(
            "Built-in roles cannot be changed. Custom roles start with no permissions until policies are assigned."
        )
        hint.setObjectName("mutedText")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.table = _ContentFitTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Role", "Type", "Assigned users", "Policies"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        layout.addWidget(self.table, 1)
        controls = QHBoxLayout()
        self.create_button = QPushButton("Create role")
        self.edit_button = QPushButton("Rename role")
        self.delete_button = QPushButton("Delete role")
        self.refresh_button = QPushButton("Refresh")
        controls.addWidget(self.create_button)
        controls.addWidget(self.edit_button)
        controls.addWidget(self.delete_button)
        controls.addWidget(self.refresh_button)
        controls.addStretch(1)
        layout.addLayout(controls)
        self.create_button.setVisible(self._can("create"))
        self.edit_button.setVisible(self._can("update"))
        self.delete_button.setVisible(self._can("delete"))
        self.create_button.clicked.connect(self._create)
        self.edit_button.clicked.connect(self._rename)
        self.delete_button.clicked.connect(self._delete)
        self.refresh_button.clicked.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self._update_controls)
        self.refresh()

    def _can(self, action: str) -> bool:
        return self.service.authorization.can(
            self.actor.roles, "roles", action, user_id=self.actor.id
        )

    def refresh(self) -> None:
        try:
            roles = self.service.list_roles(self.actor)
        except Exception as exc:
            self._error(exc)
            roles = []
        self.table.setRowCount(len(roles))
        for index, role in enumerate(roles):
            values = (
                role["role_key"],
                "Built-in" if role["built_in"] else "Custom",
                str(role["assigned_users"]),
                str(role["policy_count"]),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                item.setData(Qt.ItemDataRole.UserRole, role["id"])
                item.setData(Qt.ItemDataRole.UserRole + 1, role["built_in"])
                self.table.setItem(index, column, item)
        self.table.fit_columns()
        self._filter_roles(self.search.text())
        self._update_controls()

    def _filter_roles(self, query: str) -> None:
        needle = query.strip().casefold()
        for row in range(self.table.rowCount()):
            matches = not needle or any(
                needle in (self.table.item(row, column).text().casefold()
                           if self.table.item(row, column) is not None else "")
                for column in range(self.table.columnCount())
            )
            self.table.setRowHidden(row, not matches)

    def _selected(self) -> tuple[int, bool] | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        return int(item.data(Qt.ItemDataRole.UserRole)), bool(
            item.data(Qt.ItemDataRole.UserRole + 1)
        )

    def _update_controls(self) -> None:
        selected = self._selected()
        editable = selected is not None and not selected[1]
        self.edit_button.setEnabled(editable and self._can("update"))
        self.delete_button.setEnabled(editable and self._can("delete"))

    def _role_dialog(self, title: str, initial: str = "") -> str | None:
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setMinimumSize(500, 220)
        dialog.resize(540, 240)
        form = QFormLayout(dialog)
        key = QLineEdit(initial)
        key.setPlaceholderText("e.g. project_manager")
        form.addRow("Role name", key)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        if title == "Create role":
            buttons.button(QDialogButtonBox.StandardButton.Save).setText("Create")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        return key.text() if dialog.exec() == QDialog.DialogCode.Accepted else None

    def _create(self) -> None:
        role_key = self._role_dialog("Create role")
        if role_key is None:
            return
        try:
            self.service.create_role(self.actor, role_key)
        except Exception as exc:
            self._error(exc)
            return
        self.refresh()


    def _rename(self) -> None:
        selected = self._selected()
        if selected is None or selected[1]:
            return
        role_id = selected[0]
        item = self.table.item(self.table.currentRow(), 0)
        if item is None:
            return
        current = item.text()
        role_key = self._role_dialog("Rename role", current)
        if role_key is None:
            return
        try:
            self.service.rename_role(self.actor, role_id, role_key)
        except Exception as exc:
            self._error(exc)
            return
        self.refresh()


    def _delete(self) -> None:
        selected = self._selected()
        if selected is None or selected[1]:
            return
        role_id = selected[0]
        item = self.table.item(self.table.currentRow(), 0)
        if item is None:
            return
        role_name = item.text()
        if not _typed_confirmation(
            self, "Delete role", f"Delete the custom role {role_name}?"
        ):
            return
        try:
            self.service.delete_role(self.actor, role_id)
        except Exception as exc:
            self._error(exc)
            return
        self.refresh()

    def _error(self, error: Exception) -> None:
        if isinstance(error, PermissionError):
            return
        QMessageBox.warning(self, "Role management", str(error))


class _ContentFitTableWidget(QTableWidget):
    """Keep full cell contents visible and share any spare viewport width."""

    def __init__(self, rows: int, columns: int, parent: QWidget | None = None) -> None:
        super().__init__(rows, columns, parent)
        self.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.setItemDelegate(_ReadOnlyItemDelegate(self))
        self.setWordWrap(False)
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        app = QApplication.instance()
        row_height = app.property("ui_table_row_height") if app is not None else None
        self.verticalHeader().setDefaultSectionSize(row_height if isinstance(row_height, int) else 40)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit_columns()

    def fit_columns(self) -> None:
        if self.columnCount() == 0:
            return
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.resizeColumnsToContents()
        widths = [self.columnWidth(column) for column in range(self.columnCount())]
        content_width = sum(widths)
        available_width = self.viewport().width()
        if content_width >= available_width or not widths:
            return
        extra_width = available_width - content_width
        weight_total = sum(widths)
        distributed = 0
        for column, width in enumerate(widths):
            extra = (
                extra_width - distributed
                if column == len(widths) - 1
                else round(extra_width * width / weight_total)
            )
            self.setColumnWidth(column, width + extra)
            distributed += extra


class _ReadOnlyItemDelegate(QStyledItemDelegate):
    """Never create an inline editor for table cells."""

    def createEditor(self, parent, option, index):
        return None


def _typed_confirmation(parent: QWidget, title: str, message: str) -> bool:
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setMinimumSize(500, 240)
    dialog.resize(540, 260)
    layout = QVBoxLayout(dialog)
    prompt = QLabel(f"{message}\n\nType confirm to continue.")
    prompt.setWordWrap(True)
    layout.addWidget(prompt)
    confirmation = QLineEdit()
    confirmation.setPlaceholderText("Type confirm")
    layout.addWidget(confirmation)
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    confirm_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
    confirm_button.setText("Confirm")
    confirm_button.setEnabled(False)
    confirmation.textChanged.connect(
        lambda text: confirm_button.setEnabled(text.strip().casefold() == "confirm")
    )
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    return dialog.exec() == QDialog.DialogCode.Accepted
