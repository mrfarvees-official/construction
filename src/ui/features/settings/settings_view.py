"""Settings scope selector and grouped local settings forms."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping
from pathlib import Path

from keyring.errors import KeyringError
from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFontComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError

from src.core.exceptions import ConfigurationError
from src.core.local_settings import LOCAL_SETTINGS
from src.core.operating_mode import OperatingMode
from src.core.paths import AppPaths
from src.infrastructure.database.providers import ConnectionSpec
from src.services.audit_log_service import AuditLoggingError, AuditLogService
from src.services.auth_service import AuthenticatedUser
from src.services.authorization_service import AuthorizationService
from src.services.business_data_verification_service import BusinessDataVerificationService
from src.services.configuration_service import ConfigurationService
from src.services.database_switch_service import DatabaseSwitchService
from src.services.data_controller import DataController
from src.ui.features.settings.verification_settings import VerificationSettingsView
from src.ui.shared.theme_manager import ThemeManager

logger = logging.getLogger(__name__)

_DATABASE_BACKENDS = (
    ("SQLite", "sqlite"),
    ("PostgreSQL", "postgresql"),
    ("MySQL", "mysql"),
    ("MariaDB", "mariadb"),
    ("SQL Server", "sqlserver"),
    ("Microsoft Access", "access"),
)
_DEFAULT_DATABASE_PORTS = {
    "postgresql": 5432,
    "mysql": 3306,
    "mariadb": 3306,
    "sqlserver": 1433,
}


class SettingsView(QWidget):
    """Top-level Local, Cloud, and Appearance settings tabs."""

    def __init__(
        self,
        configuration_service: ConfigurationService,
        audit_log: AuditLogService,
        theme_manager: ThemeManager | None = None,
        *,
        actor: AuthenticatedUser | None = None,
        business_data: DataController | None = None,
        authorization: AuthorizationService | None = None,
    ) -> None:
        super().__init__()
        self.theme_manager = theme_manager or ThemeManager(configuration_service)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 32)
        layout.setSpacing(18)

        title = QLabel("Settings")
        title.setObjectName("heading")
        subtitle = QLabel("Manage preferences and connection settings for this workspace.")
        subtitle.setObjectName("mutedText")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        self.settings_tabs = QTabWidget()
        self.settings_tabs.setDocumentMode(True)
        self.local_settings = LocalSettingsView(
            configuration_service,
            audit_log,
            actor=actor,
            business_data=business_data,
            authorization=authorization,
        )
        self.cloud_settings = _CloudSettingsView()
        self.appearance_settings = _AppearanceSettings(
            configuration_service,
            audit_log,
            self.theme_manager,
        )
        self.settings_tabs.addTab(self.local_settings, "Local")
        self.settings_tabs.addTab(self.cloud_settings, "Cloud")
        self.settings_tabs.addTab(self.appearance_settings, "Appearance")
        layout.addWidget(self.settings_tabs, 1)

        mode = configuration_service.get_application_configuration().mode
        if mode in {OperatingMode.CLIENT, OperatingMode.CLOUD}:
            self.settings_tabs.setCurrentWidget(self.cloud_settings)


class LocalSettingsView(QWidget):
    """Horizontally-tabbed groups of locally stored application settings."""

    def __init__(
        self,
        configuration_service: ConfigurationService,
        audit_log: AuditLogService,
        *,
        actor: AuthenticatedUser | None = None,
        business_data: DataController | None = None,
        authorization: AuthorizationService | None = None,
    ) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.general_tab = _GeneralSettings(configuration_service, audit_log)
        self.database_tab = _DatabaseSettings(configuration_service, audit_log)
        self.host_tab = _HostSettings(configuration_service, audit_log)
        self.client_tab = _ClientSettings(configuration_service, audit_log)
        self.tabs.addTab(self.general_tab, "General")
        self.tabs.addTab(self.database_tab, "Database")
        self.tabs.addTab(self.host_tab, "Host")
        self.tabs.addTab(self.client_tab, "Client")
        if (
            actor is not None
            and business_data is not None
            and authorization is not None
            and set(actor.roles).intersection({"admin", "system_developer"})
            and authorization.can(actor.roles, "verifications", "view", user_id=actor.id)
        ):
            verification_service = BusinessDataVerificationService(
                business_data, audit_log, authorization
            )
            self.verification_tab = VerificationSettingsView(
                actor, business_data, verification_service
            )
            self.tabs.addTab(self.verification_tab, "Verification")
        layout.addWidget(self.tabs)


class _SettingsForm(QWidget):
    def __init__(
        self,
        configuration_service: ConfigurationService,
        audit_log: AuditLogService,
        section_name: str,
    ) -> None:
        super().__init__()
        self.configuration_service = configuration_service
        self.audit_log = audit_log
        self.section_name = section_name

        outer = QVBoxLayout(self)
        outer.setProperty("uiSpacingRole", "section")
        outer.setContentsMargins(0, 16, 0, 0)
        outer.setSpacing(int(configuration_service.get_setting("ui.layout.section_spacing_px") or 14))

        self.card = QFrame()
        self.card.setObjectName("settingsCard")
        self.card_layout = QVBoxLayout(self.card)
        self.card_layout.setProperty("uiSpacingRole", "section")
        self.card_layout.setContentsMargins(24, 22, 24, 22)
        self.card_layout.setSpacing(int(configuration_service.get_setting("ui.layout.section_spacing_px") or 14))
        self.card_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.scroll_area = QScrollArea()
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_area.setWidget(self.card)
        outer.addWidget(self.scroll_area, 1)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setObjectName("mutedText")
        outer.addWidget(self.status)

    def add_heading(self, title: str, description: str) -> None:
        heading = QLabel(title)
        heading.setObjectName("formHeading")
        note = QLabel(description)
        note.setObjectName("mutedText")
        note.setObjectName("formNote")
        note.setWordWrap(True)
        self.card_layout.addWidget(heading)
        self.card_layout.addWidget(note)

    def add_form(self) -> QFormLayout:
        form = QFormLayout()
        form.setProperty("uiSpacingRole", "form-row")
        form.setHorizontalSpacing(28)
        form.setVerticalSpacing(int(self.configuration_service.get_setting("ui.layout.form_row_spacing_px") or 10))
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.card_layout.addLayout(form)
        return form

    def add_save_button(self, callback: Callable[[], None]) -> None:
        row = QHBoxLayout()
        row.addStretch(1)
        button = QPushButton("Save changes")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setProperty("primary", True)
        button.clicked.connect(callback)
        row.addWidget(button)
        self.card_layout.addStretch(1)
        self.card_layout.addLayout(row)

    def setting(self, key: str, default: object) -> object:
        value = self.configuration_service.get_setting(key)
        return default if value is None else value

    def save(
        self,
        record_id: str,
        before: Mapping[str, object],
        after: Mapping[str, object],
        operation: Callable[[], None],
    ) -> bool:
        try:
            with self.audit_log.track(
                resource="settings",
                action="update",
                record_id=record_id,
                before=dict(before),
            ) as event:
                operation()
                event.after = dict(after)
        except AuditLoggingError as exc:
            self.status.setText(f"Settings changed, but audit logging failed: {exc}")
            self.status.setProperty("status", "error")
        except ConfigurationError as exc:
            self.status.setText(str(exc))
            self.status.setProperty("status", "error")
        except SQLAlchemyError:
            logger.exception("Could not save the %s settings.", self.section_name)
            self.status.setText(
                "Settings could not be saved. Check the local and business databases."
            )
            self.status.setProperty("status", "error")
        else:
            self.status.setText("Settings saved.")
            self.status.setProperty("status", "success")
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)
            return True
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        return False


class _GeneralSettings(_SettingsForm):
    def __init__(
        self,
        configuration_service: ConfigurationService,
        audit_log: AuditLogService,
    ) -> None:
        super().__init__(configuration_service, audit_log, "general")
        self.add_heading(
            "General preferences",
            "Control the language and behavior of the application.",
        )
        form = self.add_form()

        self.language = QComboBox()
        self.language.addItem("English", "en")
        self.start_maximized = QCheckBox("Open the application maximized")
        self.confirm_destructive = QCheckBox("Confirm destructive actions")
        form.addRow("Language", self.language)
        form.addRow("", self.start_maximized)
        form.addRow("", self.confirm_destructive)

        _set_combo_value(self.language, self.setting("ui.language", "en"))
        self.start_maximized.setChecked(bool(self.setting("ui.start_maximized", False)))
        self.confirm_destructive.setChecked(
            bool(self.setting("ui.confirm_destructive_actions", True))
        )
        self.add_save_button(self._save)

    def _save(self) -> None:
        values = {
            "ui.language": self.language.currentData(),
            "ui.start_maximized": self.start_maximized.isChecked(),
            "ui.confirm_destructive_actions": self.confirm_destructive.isChecked(),
        }
        before = {
            key: self.setting(key, default)
            for key, default in {
                "ui.language": "en",
                "ui.start_maximized": False,
                "ui.confirm_destructive_actions": True,
            }.items()
        }
        self.save(
            "general",
            before,
            values,
            lambda: self.configuration_service.set_settings(values),
        )


class _AppearanceSettings(_SettingsForm):
    _COLORS = (
        ("Accent", "accent"),
        ("Page background", "background"),
        ("Panel background", "surface"),
        ("Primary text", "text"),
        ("Secondary text", "muted_text"),
        ("Borders", "border"),
        ("Hover background", "hover"),
        ("Hover text", "hover_text"),
    )

    def __init__(
        self,
        configuration_service: ConfigurationService,
        audit_log: AuditLogService,
        theme_manager: ThemeManager,
    ) -> None:
        super().__init__(configuration_service, audit_log, "appearance")
        self.theme_manager = theme_manager
        self.add_heading(
            "Appearance",
            "Choose a theme, colors, and fonts. Font-size limits adapt to your window and display.",
        )
        form = QGridLayout()
        form.setProperty("uiSpacingRole", "form-row")
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(int(self.configuration_service.get_setting("ui.layout.form_row_spacing_px") or 10))
        form.setColumnMinimumWidth(0, 120)
        form.setColumnMinimumWidth(2, 120)
        form.setColumnStretch(1, 1)
        form.setColumnStretch(3, 1)
        self.form_layout = form
        self.card_layout.addLayout(form)

        def add_pair(row: int, column: int, label_text: str, field: QWidget) -> None:
            label = QLabel(label_text)
            form.addWidget(label, row, column * 2)
            form.addWidget(field, row, column * 2 + 1)

        self.theme = QComboBox()
        self.theme.addItem("System default", "system")
        self.theme.addItem("Light", "light")
        self.theme.addItem("Dark", "dark")
        _set_combo_value(self.theme, self.setting("ui.theme", "system"))
        self.font_family = QFontComboBox()
        stored_family = self.setting("ui.font.family", "Segoe UI")
        if isinstance(stored_family, str):
            self.font_family.setCurrentFont(QFont(stored_family))
        self.font_size = QSpinBox()
        self.font_size.setSuffix(" pt")
        stored_size = self.setting("ui.font.size", 10)
        self._saved_font_size = (
            stored_size
            if isinstance(stored_size, int) and not isinstance(stored_size, bool)
            else 10
        )
        self._font_size_user_changed = False
        self._font_window: QWidget | None = None
        minimum_size, maximum_size = theme_manager.font_size_limits(self.window())
        self.font_size.setRange(minimum_size, maximum_size)
        self.font_size.setValue(min(maximum_size, max(minimum_size, self._saved_font_size)))
        self.font_size.valueChanged.connect(self._mark_font_size_changed)

        def make_weight_control(key: str, default: int) -> QComboBox:
            control = QComboBox()
            for label, weight in (
                ("Regular", 400),
                ("Medium", 500),
                ("Semibold", 600),
                ("Bold", 700),
                ("Extra bold", 800),
            ):
                control.addItem(label, weight)
            _set_combo_value(control, self.setting(key, default))
            return control

        self.font_weight = make_weight_control("ui.font.weight", 400)
        self.font_italic = QCheckBox("Italic")
        self.font_italic.setChecked(self.setting("ui.font.italic", False) is True)
        self.hover_font_weight = make_weight_control("ui.font.hover.weight", 600)
        self.hover_font_italic = QCheckBox("Italic")
        self.hover_font_italic.setChecked(self.setting("ui.font.hover.italic", False) is True)

        self.corner_radius = QSpinBox()
        self.corner_radius.setRange(0, 32)
        self.corner_radius.setSuffix(" px")
        self.corner_radius.setValue(self.setting("ui.style.corner_radius_px", 8))
        self.common_margin = QSpinBox()
        self.common_margin.setRange(0, 32)
        self.common_margin.setSuffix(" px")
        self.common_margin.setValue(self.setting("ui.layout.margin_px", 1))
        self.common_padding = QSpinBox()
        self.common_padding.setRange(0, 32)
        self.common_padding.setSuffix(" px")
        self.common_padding.setValue(self.setting("ui.layout.padding_px", 8))
        self.common_spacing = QSpinBox()
        self.common_spacing.setRange(0, 32)
        self.common_spacing.setSuffix(" px")
        self.common_spacing.setValue(self.setting("ui.layout.spacing_px", 4))
        self.sidebar_spacing = self._spin_setting("ui.layout.sidebar_spacing_px", 2)
        self.sidebar_item_height = self._spin_setting("ui.layout.sidebar_item_height_px", 34)
        self.form_row_spacing = self._spin_setting("ui.layout.form_row_spacing_px", 10)
        self.section_spacing = self._spin_setting("ui.layout.section_spacing_px", 14)
        self.dialog_spacing = self._spin_setting("ui.layout.dialog_spacing_px", 12)
        self.input_height = self._spin_setting("ui.component.input_height_px", 38)
        self.input_padding = self._spin_setting("ui.component.input_padding_px", 8)
        self.button_height = self._spin_setting("ui.component.button_height_px", 36)
        self.table_row_height = self._spin_setting("ui.component.table_row_height_px", 40)

        self.color_fields: dict[str, QLineEdit] = {}
        color_rows: dict[str, QWidget] = {}
        selected_theme = self.theme.currentData()
        self._previous_theme = selected_theme if isinstance(selected_theme, str) else "system"
        defaults = theme_manager.default_colors(self._previous_theme)
        saved_colors = theme_manager.saved_colors(self._previous_theme)
        for _, name in self._COLORS:
            stored_value = saved_colors[name]
            default = defaults[name]
            line_edit = QLineEdit(str(stored_value if stored_value is not None else default))
            line_edit.setMaxLength(7)
            line_edit.setPlaceholderText("#RRGGBB")
            choose_button = QPushButton("Choose...")
            choose_button.clicked.connect(self._color_picker_slot(line_edit))
            color_row = QHBoxLayout()
            color_row_widget = QWidget()
            color_row.setContentsMargins(0, 0, 0, 0)
            color_row_widget.setLayout(color_row)
            color_row.addWidget(line_edit, 1)
            color_row.addWidget(choose_button)
            color_rows[name] = color_row_widget
            self.color_fields[name] = line_edit

        add_pair(0, 0, "Theme", self.theme)
        add_pair(0, 1, "Font family", self.font_family)
        add_pair(1, 0, "Font size", self.font_size)
        add_pair(1, 1, "Accent", color_rows["accent"])
        add_pair(2, 0, "Page background", color_rows["background"])
        add_pair(2, 1, "Panel background", color_rows["surface"])
        add_pair(3, 0, "Primary text", color_rows["text"])
        add_pair(3, 1, "Secondary text", color_rows["muted_text"])
        add_pair(4, 0, "Borders", color_rows["border"])
        add_pair(4, 1, "Hover background", color_rows["hover"])
        add_pair(5, 0, "Hover text", color_rows["hover_text"])
        add_pair(5, 1, "Font weight", self.font_weight)
        add_pair(6, 0, "Font style", self.font_italic)
        add_pair(6, 1, "Hover font weight", self.hover_font_weight)
        add_pair(7, 0, "Hover font style", self.hover_font_italic)
        add_pair(7, 1, "Corner radius", self.corner_radius)
        add_pair(8, 0, "Common margin", self.common_margin)
        add_pair(8, 1, "Common padding", self.common_padding)
        add_pair(9, 0, "Common spacing", self.common_spacing)
        add_pair(9, 1, "Sidebar item spacing", self.sidebar_spacing)
        add_pair(10, 0, "Sidebar item height", self.sidebar_item_height)
        add_pair(10, 1, "Form row spacing", self.form_row_spacing)
        add_pair(11, 0, "Section spacing", self.section_spacing)
        add_pair(11, 1, "Dialog spacing", self.dialog_spacing)
        add_pair(12, 0, "Input height", self.input_height)
        add_pair(12, 1, "Input padding", self.input_padding)
        add_pair(13, 0, "Button height", self.button_height)
        add_pair(13, 1, "Table row height", self.table_row_height)
        self.theme.currentIndexChanged.connect(self._theme_changed)
        self.settings_table = QTableWidget(0, 3)
        self.settings_table.setHorizontalHeaderLabels(["Setting", "Default", "Current"])
        self.settings_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.settings_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.settings_table.setMaximumHeight(260)
        self.card_layout.addWidget(self.settings_table)
        self._refresh_settings_table()
        action_row = QHBoxLayout()
        self.reset_button = QPushButton("Reset to defaults")
        self.reset_button.clicked.connect(self._reset_defaults)
        action_row.addWidget(self.reset_button)
        action_row.addStretch(1)
        save_button = QPushButton("Save changes")
        save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        save_button.setProperty("primary", True)
        save_button.clicked.connect(self._save)
        action_row.addWidget(save_button)
        self.card_layout.addLayout(action_row)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        window = self.window()
        if self._font_window is not window:
            if self._font_window is not None:
                self._font_window.removeEventFilter(self)
            self._font_window = window
            window.installEventFilter(self)
        self._update_font_size_limits()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self._font_window and event.type() in {
            QEvent.Type.Move,
            QEvent.Type.Resize,
            QEvent.Type.ScreenChangeInternal,
        }:
            QTimer.singleShot(0, self._update_font_size_limits)
        return super().eventFilter(watched, event)

    def _mark_font_size_changed(self) -> None:
        self._font_size_user_changed = True

    def _spin_setting(self, key: str, default: int) -> QSpinBox:
        control = QSpinBox()
        control.setRange(0, 64)
        control.setSuffix(" px")
        control.setValue(self.setting(key, default))
        return control

    def _appearance_defaults(self, theme: str = "system") -> dict[str, object]:
        defaults = {
            key: value
            for key, (value, _) in LOCAL_SETTINGS.items()
            if key.startswith(("ui.font.", "ui.style.", "ui.layout.", "ui.component."))
        }
        defaults["ui.theme"] = theme
        theme_colors = self.theme_manager.default_colors(theme)
        for name, value in theme_colors.items():
            if name == "border":
                defaults[f"ui.colors.border.{theme}"] = value
            else:
                defaults[f"ui.colors.{name}"] = value
        for border_theme in ("system", "light", "dark"):
            defaults[f"ui.colors.border.{border_theme}"] = self.theme_manager.default_colors(
                border_theme
            )["border"]
        return defaults

    def _refresh_settings_table(self) -> None:
        theme = str(self.theme.currentData() or "system")
        defaults = self._appearance_defaults(theme)
        labels = {
            "ui.theme": "Theme", "ui.font.family": "Font family", "ui.font.size": "Font size",
            "ui.font.weight": "Font weight", "ui.font.italic": "Italic font",
            "ui.font.hover.weight": "Hover font weight", "ui.font.hover.italic": "Italic hover font",
            "ui.style.corner_radius_px": "Corner radius", "ui.layout.margin_px": "Control margin",
            "ui.layout.padding_px": "Control padding", "ui.layout.spacing_px": "Common spacing",
            "ui.layout.sidebar_spacing_px": "Sidebar item spacing", "ui.layout.sidebar_item_height_px": "Sidebar item height",
            "ui.layout.form_row_spacing_px": "Form row spacing", "ui.layout.section_spacing_px": "Section spacing",
            "ui.layout.dialog_spacing_px": "Dialog spacing", "ui.component.input_height_px": "Input height",
            "ui.component.input_padding_px": "Input padding",
            "ui.component.button_height_px": "Button height", "ui.component.table_row_height_px": "Table row height",
            "ui.colors.accent": "Accent", "ui.colors.background": "Page background",
            "ui.colors.surface": "Panel background", "ui.colors.text": "Primary text",
            "ui.colors.muted_text": "Secondary text", "ui.colors.hover": "Hover background",
            "ui.colors.hover_text": "Hover text",
        }
        theme = self.theme.currentData() or "system"
        for border_theme in ("system", "light", "dark"):
            labels[f"ui.colors.border.{border_theme}"] = f"Border ({border_theme.title()} theme)"
        rows = [(key, label) for key, label in labels.items()]
        self.settings_table.setRowCount(len(rows))
        for row, (key, label) in enumerate(rows):
            default = defaults.get(key, defaults.get("ui.colors.border.system", ""))
            current = self.configuration_service.get_setting(key)
            if key.startswith("ui.colors.border."):
                current_theme = key.rsplit(".", 1)[1]
                current = self.theme_manager.saved_colors(current_theme)["border"]
            if current is None:
                current = default
            if key.startswith("ui.font.") and key.endswith("italic"):
                default = "Yes" if default else "No"
                current = "Yes" if current else "No"
            for column, value in enumerate((label, default, current)):
                item = QTableWidgetItem(str(value))
                self.settings_table.setItem(row, column, item)
        self.settings_table.resizeColumnsToContents()
        self.settings_table.horizontalHeader().setStretchLastSection(True)

    def _reset_defaults(self) -> None:
        defaults = self._appearance_defaults("system")
        self.theme.setCurrentIndex(self.theme.findData("system"))
        self.font_family.setCurrentFont(QFont(str(defaults["ui.font.family"])))
        _set_combo_value(self.font_weight, defaults["ui.font.weight"])
        _set_combo_value(self.hover_font_weight, defaults["ui.font.hover.weight"])
        self.font_italic.setChecked(bool(defaults["ui.font.italic"]))
        self.hover_font_italic.setChecked(bool(defaults["ui.font.hover.italic"]))
        for key, control in (
            ("ui.font.size", self.font_size), ("ui.style.corner_radius_px", self.corner_radius),
            ("ui.layout.margin_px", self.common_margin), ("ui.layout.padding_px", self.common_padding),
            ("ui.layout.spacing_px", self.common_spacing), ("ui.layout.sidebar_spacing_px", self.sidebar_spacing),
            ("ui.layout.sidebar_item_height_px", self.sidebar_item_height), ("ui.layout.form_row_spacing_px", self.form_row_spacing),
            ("ui.layout.section_spacing_px", self.section_spacing), ("ui.layout.dialog_spacing_px", self.dialog_spacing),
            ("ui.component.input_height_px", self.input_height), ("ui.component.button_height_px", self.button_height),
            ("ui.component.input_padding_px", self.input_padding),
            ("ui.component.table_row_height_px", self.table_row_height),
        ):
            control.setValue(int(defaults[key]))
        for name, value in self.theme_manager.default_colors("system").items():
            self.color_fields[name].setText(value)
        self._font_size_user_changed = False
        self._reset_to_defaults = True
        self._save()

    def _update_font_size_limits(self) -> None:
        window = self._font_window or self.window()
        minimum_size, maximum_size = self.theme_manager.font_size_limits(window)
        effective_size = self.theme_manager.apply_for_window(window)
        was_blocked = self.font_size.blockSignals(True)
        self.font_size.setRange(minimum_size, maximum_size)
        if not self._font_size_user_changed:
            self.font_size.setValue(effective_size)
        self.font_size.blockSignals(was_blocked)

    def _theme_changed(self) -> None:
        selected = self.theme.currentData()
        if not isinstance(selected, str):
            return
        previous_defaults = self.theme_manager.default_colors(self._previous_theme)
        selected_defaults = self.theme_manager.default_colors(selected)
        for _, name in self._COLORS:
            field = self.color_fields[name]
            if QColor(field.text()).name() == QColor(previous_defaults[name]).name():
                field.setText(selected_defaults[name])
        self.color_fields["border"].setText(
            self.theme_manager.saved_colors(selected)["border"]
        )
        self._previous_theme = selected
        self._refresh_settings_table()

    def _choose_color(self, field: QLineEdit) -> None:
        selected = QColorDialog.getColor(QColor(field.text()), self)
        if selected.isValid():
            field.setText(selected.name())

    def _color_picker_slot(self, field: QLineEdit) -> Callable[[], None]:
        return lambda: self._choose_color(field)

    def _save(self) -> None:
        colors = {name: field.text().strip() for name, field in self.color_fields.items()}
        invalid = [
            name
            for name, value in colors.items()
            if re.fullmatch(r"#[0-9A-Fa-f]{6}", value) is None
        ]
        if invalid:
            self.status.setText(f"Enter #RRGGBB color values for: {', '.join(invalid)}.")
            self.status.setProperty("status", "error")
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)
            return
        colors = {name: QColor(value).name() for name, value in colors.items()}

        selected_font_size = self.font_size.value()
        values: dict[str, object] = {
            "ui.theme": self.theme.currentData(),
            "ui.font.family": self.font_family.currentFont().family(),
            "ui.font.size": selected_font_size,
            "ui.font.weight": self.font_weight.currentData(),
            "ui.font.italic": self.font_italic.isChecked(),
            "ui.font.hover.weight": self.hover_font_weight.currentData(),
            "ui.font.hover.italic": self.hover_font_italic.isChecked(),
            "ui.style.corner_radius_px": self.corner_radius.value(),
            "ui.layout.margin_px": self.common_margin.value(),
            "ui.layout.padding_px": self.common_padding.value(),
            "ui.layout.spacing_px": self.common_spacing.value(),
            "ui.layout.sidebar_spacing_px": self.sidebar_spacing.value(),
            "ui.layout.sidebar_item_height_px": self.sidebar_item_height.value(),
            "ui.layout.form_row_spacing_px": self.form_row_spacing.value(),
            "ui.layout.section_spacing_px": self.section_spacing.value(),
            "ui.layout.dialog_spacing_px": self.dialog_spacing.value(),
            "ui.component.input_height_px": self.input_height.value(),
            "ui.component.input_padding_px": self.input_padding.value(),
            "ui.component.button_height_px": self.button_height.value(),
            "ui.component.table_row_height_px": self.table_row_height.value(),
            **{f"ui.colors.{name}": value for name, value in colors.items() if name != "border"},
        }
        selected_theme = str(values["ui.theme"])
        values[f"ui.colors.border.{selected_theme}"] = colors["border"]
        if getattr(self, "_reset_to_defaults", False):
            values.update(
                {
                    f"ui.colors.border.{theme}": self.theme_manager.default_colors(theme)["border"]
                    for theme in ("system", "light", "dark")
                }
            )
        before = {
            "theme": self.setting("ui.theme", "system"),
            "font_family": self.setting("ui.font.family", "Segoe UI"),
            "font_size": self.setting("ui.font.size", 10),
            "font_weight": self.setting("ui.font.weight", 400),
            "font_italic": self.setting("ui.font.italic", False),
            "hover_font_weight": self.setting("ui.font.hover.weight", 600),
            "hover_font_italic": self.setting("ui.font.hover.italic", False),
            "corner_radius": self.setting("ui.style.corner_radius_px", 8),
            "common_margin": self.setting("ui.layout.margin_px", 1),
            "common_padding": self.setting("ui.layout.padding_px", 8),
            "common_spacing": self.setting("ui.layout.spacing_px", 4),
            "sidebar_spacing": self.setting("ui.layout.sidebar_spacing_px", 2),
            "sidebar_item_height": self.setting("ui.layout.sidebar_item_height_px", 34),
            "form_row_spacing": self.setting("ui.layout.form_row_spacing_px", 10),
            "section_spacing": self.setting("ui.layout.section_spacing_px", 14),
            "dialog_spacing": self.setting("ui.layout.dialog_spacing_px", 12),
            "input_height": self.setting("ui.component.input_height_px", 38),
            "input_padding": self.setting("ui.component.input_padding_px", 8),
            "button_height": self.setting("ui.component.button_height_px", 36),
            "table_row_height": self.setting("ui.component.table_row_height_px", 40),
            **{
                f"color_{name}": self.setting(
                    f"ui.colors.{name}.{selected_theme}" if name == "border" else f"ui.colors.{name}",
                    self.theme_manager.default_colors(
                        selected_theme
                    )[name],
                )
                for _, name in self._COLORS
            },
            **{
                f"border_{theme}": self.configuration_service.get_setting(
                    f"ui.colors.border.{theme}"
                )
                for theme in ("system", "light", "dark")
            },
        }
        after = {
            "theme": values["ui.theme"],
            "font_family": values["ui.font.family"],
            "font_size": values["ui.font.size"],
            "font_weight": values["ui.font.weight"],
            "font_italic": values["ui.font.italic"],
            "hover_font_weight": values["ui.font.hover.weight"],
            "hover_font_italic": values["ui.font.hover.italic"],
            "corner_radius": values["ui.style.corner_radius_px"],
            "common_margin": values["ui.layout.margin_px"],
            "common_padding": values["ui.layout.padding_px"],
            "common_spacing": values["ui.layout.spacing_px"],
            "sidebar_spacing": values["ui.layout.sidebar_spacing_px"],
            "sidebar_item_height": values["ui.layout.sidebar_item_height_px"],
            "form_row_spacing": values["ui.layout.form_row_spacing_px"],
            "section_spacing": values["ui.layout.section_spacing_px"],
            "dialog_spacing": values["ui.layout.dialog_spacing_px"],
            "input_height": values["ui.component.input_height_px"],
            "input_padding": values["ui.component.input_padding_px"],
            "button_height": values["ui.component.button_height_px"],
            "table_row_height": values["ui.component.table_row_height_px"],
            **{f"color_{name}": value for name, value in colors.items()},
            **{
                f"border_{theme}": values[f"ui.colors.border.{theme}"]
                for theme in ("system", "light", "dark")
                if f"ui.colors.border.{theme}" in values
            },
        }
        saved = self.save(
            "appearance",
            before,
            after,
            lambda: self.configuration_service.set_settings(values),
        )
        persisted = all(
            self.configuration_service.get_setting(key) == value for key, value in values.items()
        )
        if saved or persisted:
            self._reset_to_defaults = False
            self._saved_font_size = selected_font_size
            self._font_size_user_changed = False
            self.theme_manager.apply(
                str(values["ui.theme"]),
                colors,
                values["ui.font.family"],
                values["ui.font.size"],
                self.window(),
            )
            self._refresh_settings_table()


class _DatabaseSettings(_SettingsForm):
    def __init__(
        self,
        configuration_service: ConfigurationService,
        audit_log: AuditLogService,
    ) -> None:
        super().__init__(configuration_service, audit_log, "database")
        self.add_heading(
            "Business database",
            "Configure a local SQLite file or a server database. Passwords are stored in the "
            "operating system credential manager. Connection changes take effect after restarting "
            "the application.",
        )
        form = QGridLayout()
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(14)
        form.setColumnStretch(0, 1)
        form.setColumnStretch(1, 1)
        self.form_layout = form
        self.card_layout.addLayout(form)

        self.backend = QComboBox()
        for label, key in _DATABASE_BACKENDS:
            self.backend.addItem(label, key)
        current_backend = self.configuration_service.get_setting("database.backend") or "sqlite"
        _set_combo_value(self.backend, current_backend)
        self.backend.setMinimumWidth(180)
        backend_field = QWidget()
        backend_layout = QVBoxLayout(backend_field)
        backend_layout.setContentsMargins(0, 0, 0, 0)
        backend_layout.setSpacing(6)
        backend_layout.addWidget(QLabel("Database type"))
        backend_layout.addWidget(self.backend)
        form.addWidget(backend_field, 0, 0, 1, 2)
        connection_mode = self.configuration_service.get_setting("database.connection_mode")
        structured_connection = connection_mode == "fields"
        current_url = self.configuration_service.get_setting("database.url")
        legacy_url = None
        if isinstance(current_url, str) and not structured_connection:
            try:
                legacy_url = make_url(current_url)
            except ArgumentError:
                self.status.setText(
                    "The saved connection URL is invalid. Enter the connection details below."
                )
                self.status.setProperty("status", "error")
        legacy_access_options: dict[str, str] = {}
        if legacy_url is not None and current_backend == "access":
            odbc_connection = legacy_url.query.get("odbc_connect")
            if isinstance(odbc_connection, str):
                legacy_access_options = _parse_odbc_connection_string(odbc_connection)
        self._legacy_password = (
            legacy_url.password
            if legacy_url is not None and legacy_url.password
            else legacy_access_options.get("PWD")
        )
        self._password_configured = self.configuration_service.get_setting(
            "database.password_configured"
        ) is True or bool(self._legacy_password)
        password_reference = self.configuration_service.get_setting("database.password_reference")
        if not isinstance(password_reference, str) or not password_reference.strip():
            password_reference = "business-database"
        self._password_reference: str = password_reference

        self.sqlite_file = QLineEdit()
        self.sqlite_file.setPlaceholderText("business.db")
        self.sqlite_browse = QPushButton("Browse...")
        self.sqlite_browse.clicked.connect(self._browse_sqlite_file)
        sqlite_file_row = QWidget()
        sqlite_file_layout = QHBoxLayout(sqlite_file_row)
        sqlite_file_layout.setContentsMargins(0, 0, 0, 0)
        sqlite_file_layout.setSpacing(12)
        sqlite_file_layout.addWidget(self.sqlite_file, 1)
        sqlite_file_layout.addWidget(self.sqlite_browse)
        sqlite_form = QGridLayout()
        sqlite_form.setContentsMargins(0, 0, 0, 0)
        sqlite_form.setVerticalSpacing(6)
        sqlite_form.addWidget(QLabel("Database file"), 0, 0, 1, 2)
        sqlite_form.addWidget(sqlite_file_row, 1, 0, 1, 2)
        sqlite_form.setColumnStretch(0, 1)
        sqlite_form.setColumnStretch(1, 1)
        self.sqlite_fields = QWidget()
        self.sqlite_fields.setLayout(sqlite_form)
        form.addWidget(self.sqlite_fields, 1, 0, 1, 2)

        saved_name = self.configuration_service.get_setting("database.name")
        current_name = (
            saved_name
            if structured_connection and isinstance(saved_name, str)
            else legacy_url.database
            if legacy_url is not None
            else saved_name
        )
        self.sqlite_file.setText(
            str(current_name) if isinstance(current_name, str) else "business.db"
        )

        self.server_fields = QWidget()
        server_form = QGridLayout(self.server_fields)
        server_form.setContentsMargins(0, 0, 0, 0)
        server_form.setHorizontalSpacing(24)
        server_form.setVerticalSpacing(6)
        server_form.setColumnStretch(0, 1)
        server_form.setColumnStretch(1, 1)
        server_form.setColumnMinimumWidth(0, 150)
        server_form.setColumnMinimumWidth(1, 150)
        self.host = QLineEdit()
        saved_host = self.configuration_service.get_setting("database.host")
        current_host = (
            saved_host
            if structured_connection and isinstance(saved_host, str)
            else legacy_url.host
            if legacy_url is not None
            else "localhost"
        )
        self.host.setText(current_host if isinstance(current_host, str) else "localhost")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        saved_port = self.configuration_service.get_setting("database.port")
        current_port = (
            saved_port
            if structured_connection
            and isinstance(saved_port, int)
            and not isinstance(saved_port, bool)
            else legacy_url.port
            if legacy_url is not None
            else None
        )
        self.port.setValue(
            current_port
            if isinstance(current_port, int) and not isinstance(current_port, bool)
            else _DEFAULT_DATABASE_PORTS.get(str(current_backend), 5432)
        )
        self.host.setMinimumWidth(150)
        self.port.setMinimumWidth(150)
        self._port_is_default = current_port is None or current_port == _DEFAULT_DATABASE_PORTS.get(
            str(current_backend)
        )
        self.port.valueChanged.connect(self._port_changed)
        self.database_name = QLineEdit()
        self.database_name.setPlaceholderText("Database name")
        if isinstance(current_name, str) and structured_connection:
            self.database_name.setText(current_name)
        elif (
            legacy_url is not None
            and legacy_url.database
            and current_backend not in {"sqlite", "access"}
        ):
            self.database_name.setText(legacy_url.database)

        self.username = QLineEdit()
        saved_username = self.configuration_service.get_setting("database.username")
        current_username = (
            saved_username
            if structured_connection and isinstance(saved_username, str)
            else legacy_access_options.get("UID", "")
            if current_backend == "access"
            else legacy_url.username
            if legacy_url is not None
            else ""
        )
        if isinstance(current_username, str):
            self.username.setText(current_username)

        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText(
            "Optional for MySQL/MariaDB"
            if current_backend in {"mysql", "mariadb"} and not self._password_configured
            else "Leave blank to keep the saved password"
            if self._password_configured
            else "Required for server databases"
        )
        self.show_password = QCheckBox("Show password")
        self.show_password.toggled.connect(self._toggle_password_visibility)
        self.credentials_fields = QWidget()
        credentials_form = QGridLayout(self.credentials_fields)
        credentials_form.setContentsMargins(0, 0, 0, 0)
        credentials_form.setHorizontalSpacing(24)
        credentials_form.setVerticalSpacing(6)
        credentials_form.setColumnStretch(0, 1)
        credentials_form.setColumnStretch(1, 1)
        credentials_form.setColumnMinimumWidth(0, 150)
        credentials_form.setColumnMinimumWidth(1, 150)
        credentials_form.addWidget(QLabel("Username"), 0, 0)
        credentials_form.addWidget(QLabel("Password"), 0, 1)
        credentials_form.addWidget(self.username, 1, 0)
        credentials_form.addWidget(self.password, 1, 1)
        credentials_form.addWidget(self.show_password, 2, 1)

        self.sqlserver_driver = QComboBox()
        self.sqlserver_driver.setEditable(True)
        self.sqlserver_driver.addItems(
            ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server")
        )
        saved_sqlserver_driver = self.configuration_service.get_setting("database.sqlserver_driver")
        if isinstance(saved_sqlserver_driver, str):
            self.sqlserver_driver.setCurrentText(saved_sqlserver_driver)
        self.sqlserver_driver_row = QWidget()
        driver_row_layout = QVBoxLayout(self.sqlserver_driver_row)
        driver_row_layout.setContentsMargins(0, 0, 0, 0)
        self.sqlserver_driver_label = QLabel("SQL Server ODBC driver")
        driver_row_layout.addWidget(self.sqlserver_driver_label)
        driver_row_layout.addWidget(self.sqlserver_driver)

        self.server_label = QLabel("Server")
        self.port_label = QLabel("Port")
        self.database_name_label = QLabel("Database name")
        server_form.addWidget(self.server_label, 0, 0)
        server_form.addWidget(self.port_label, 0, 1)
        server_form.addWidget(self.host, 1, 0)
        server_form.addWidget(self.port, 1, 1)
        server_form.addWidget(self.database_name_label, 2, 0, 1, 2)
        server_form.addWidget(self.database_name, 3, 0, 1, 2)
        server_form.addWidget(self.sqlserver_driver_row, 4, 0, 1, 2)
        form.addWidget(self.server_fields, 2, 0, 1, 2)

        self.access_fields = QWidget()
        access_form = QGridLayout(self.access_fields)
        access_form.setContentsMargins(0, 0, 0, 0)
        access_form.setVerticalSpacing(6)
        access_form.setColumnStretch(0, 1)
        access_form.setColumnStretch(1, 1)
        self.access_file = QLineEdit()
        self.access_file.setPlaceholderText("Path to .mdb or .accdb file")
        saved_access_file = self.configuration_service.get_setting("database.access_file")
        if (
            structured_connection
            and isinstance(saved_access_file, str)
            and saved_access_file.strip()
        ):
            self.access_file.setText(saved_access_file)
        elif legacy_access_options.get("DBQ"):
            self.access_file.setText(legacy_access_options["DBQ"])
        elif legacy_url is not None and legacy_url.database:
            self.access_file.setText(legacy_url.database)
        self.access_browse = QPushButton("Browse...")
        self.access_browse.clicked.connect(self._browse_access_file)
        access_file_row = QWidget()
        access_file_layout = QHBoxLayout(access_file_row)
        access_file_layout.setContentsMargins(0, 0, 0, 0)
        access_file_layout.setSpacing(12)
        access_file_layout.addWidget(self.access_file, 1)
        access_file_layout.addWidget(self.access_browse)
        self.access_driver = QComboBox()
        self.access_driver.setEditable(True)
        self.access_driver.addItem("Microsoft Access Driver (*.mdb, *.accdb)")
        saved_access_driver = self.configuration_service.get_setting("database.access_driver")
        if structured_connection and isinstance(saved_access_driver, str):
            self.access_driver.setCurrentText(saved_access_driver)
        elif legacy_access_options.get("DRIVER"):
            self.access_driver.setCurrentText(legacy_access_options["DRIVER"])
        elif isinstance(saved_access_driver, str):
            self.access_driver.setCurrentText(saved_access_driver)
        access_note = QLabel(
            "Access requires a compatible SQLAlchemy dialect, pyodbc, and an installed ODBC "
            "driver. The driver and application must have matching 32/64-bit architecture."
        )
        access_note.setObjectName("mutedText")
        access_note.setWordWrap(True)
        access_form.addWidget(QLabel("Access database file"), 0, 0, 1, 2)
        access_form.addWidget(access_file_row, 1, 0, 1, 2)
        access_form.addWidget(QLabel("Access ODBC driver"), 2, 0, 1, 2)
        access_form.addWidget(self.access_driver, 3, 0, 1, 2)
        access_form.addWidget(access_note, 4, 0, 1, 2)
        form.addWidget(self.access_fields, 3, 0, 1, 2)
        form.addWidget(self.credentials_fields, 4, 0, 1, 2)

        self.backend.currentIndexChanged.connect(self._backend_changed)
        self._backend_changed()

        self.pool_pre_ping = QCheckBox("Check connections before use")
        self.pool_recycle = QSpinBox()
        self.pool_recycle.setRange(-1, 86400)
        self.pool_recycle.setSuffix(" seconds")
        self.pool_fields = QWidget()
        pool_form = QGridLayout(self.pool_fields)
        pool_form.setContentsMargins(0, 0, 0, 0)
        pool_form.setVerticalSpacing(6)
        pool_form.addWidget(self.pool_pre_ping, 0, 0, 1, 2)
        pool_form.addWidget(QLabel("Connection recycle"), 1, 0, 1, 2)
        pool_form.addWidget(self.pool_recycle, 2, 0, 1, 2)
        form.addWidget(self.pool_fields, 5, 0, 1, 2)

        pre_ping = self.configuration_service.get_setting("database.pool_pre_ping")
        self.pool_pre_ping.setChecked(pre_ping if isinstance(pre_ping, bool) else True)
        recycle = self.configuration_service.get_setting("database.pool_recycle_seconds")
        self.pool_recycle.setValue(recycle if isinstance(recycle, int) else 1800)
        self.add_save_button(self._save)

    def _port_changed(self) -> None:
        self._port_is_default = False

    def _backend_changed(self) -> None:
        backend = self.backend.currentData()
        backend_name = backend if isinstance(backend, str) else "sqlite"
        self.sqlite_fields.setVisible(backend_name == "sqlite")
        self.server_fields.setVisible(backend_name not in {"sqlite", "access"})
        self.access_fields.setVisible(backend_name == "access")
        self.credentials_fields.setVisible(backend_name != "sqlite")
        self.sqlserver_driver_row.setVisible(backend_name == "sqlserver")
        self.password.setPlaceholderText(
            "Optional for protected database files"
            if backend_name == "access"
            else "Optional for MySQL/MariaDB"
            if backend_name in {"mysql", "mariadb"} and not self._password_configured
            else "Leave blank to keep the saved password"
            if self._password_configured
            else "Required for server databases"
        )

        default_port = _DEFAULT_DATABASE_PORTS.get(backend_name)
        if default_port is not None and self._port_is_default:
            was_blocked = self.port.blockSignals(True)
            self.port.setValue(default_port)
            self.port.blockSignals(was_blocked)

    def _toggle_password_visibility(self, visible: bool) -> None:
        self.password.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )

    def _browse_sqlite_file(self) -> None:
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Choose SQLite database file",
            self.sqlite_file.text(),
            "SQLite database (*.db *.sqlite *.sqlite3);;All files (*)",
        )
        if filename:
            self.sqlite_file.setText(filename)

    def _browse_access_file(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Choose Microsoft Access database file",
            self.access_file.text(),
            "Access database (*.mdb *.accdb);;All files (*)",
        )
        if filename:
            self.access_file.setText(filename)

    def _show_validation_error(self, message: str) -> None:
        self.status.setText(message)
        self.status.setProperty("status", "error")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _save(self) -> None:
        backend = self.backend.currentData()
        if not isinstance(backend, str):
            self._show_validation_error("Select a database type.")
            return
        password = None
        if backend != "sqlite":
            password = self.password.text() or self._legacy_password
            if not password and self._password_configured:
                try:
                    password = self.configuration_service.credential_service.retrieve(
                        self._password_reference
                    )
                except KeyringError:
                    self._show_validation_error(
                        "The saved database password is unavailable in the OS credential manager."
                    )
                    logger.exception("Could not retrieve the saved business database password.")
                    return
        username = self.username.text().strip()
        values: dict[str, object]
        if backend == "sqlite":
            database_name = self.sqlite_file.text().strip()
            if not database_name:
                self._show_validation_error("Select or enter a SQLite database file.")
                return
            url = ConfigurationService.build_database_url(
                backend,
                database_name=database_name,
            )
        elif backend == "access":
            database_name = self.access_file.text().strip()
            if not database_name.lower().endswith((".mdb", ".accdb")):
                self._show_validation_error("Select a valid .mdb or .accdb Access database file.")
                return
            try:
                import pyodbc
            except ImportError:
                self._show_validation_error(
                    "Microsoft Access requires pyodbc and a matching installed ODBC driver."
                )
                return
            access_driver = self.access_driver.currentText().strip()
            if access_driver.casefold() not in {
                installed.casefold() for installed in pyodbc.drivers()
            }:
                self._show_validation_error(
                    f"The Access ODBC driver {access_driver!r} is not installed. "
                    "Install the Microsoft Access Database Engine with the same 32/64-bit "
                    "architecture as this application."
                )
                return
            try:
                url = ConfigurationService.build_database_url(
                    backend,
                    database_name=database_name,
                    username=username,
                    password=password,
                    access_file=database_name,
                    access_driver=access_driver,
                )
            except ConfigurationError as exc:
                self._show_validation_error(str(exc))
                return
        else:
            database_name = self.database_name.text().strip()
            host = self.host.text().strip()
            if not database_name or not username or not host:
                self._show_validation_error(
                    "Enter the server, database name, and username for this SQL backend."
                )
                return
            if (
                not password
                and not self._password_configured
                and backend not in {"mysql", "mariadb"}
            ):
                self._show_validation_error("Enter a password for this SQL backend.")
                return
            try:
                url = ConfigurationService.build_database_url(
                    backend,
                    database_name=database_name,
                    host=host,
                    port=self.port.value(),
                    username=username,
                    password=password,
                    sqlserver_driver=self.sqlserver_driver.currentText().strip(),
                )
            except ConfigurationError as exc:
                self._show_validation_error(str(exc))
                return

        reference = self._password_reference
        password_configured = backend != "sqlite" and (self._password_configured or bool(password))
        values = {
            "database.backend": backend,
            "database.connection_mode": "fields",
            "database.url": url.render_as_string(hide_password=True),
            "database.name": database_name,
            "database.host": self.host.text().strip(),
            "database.port": self.port.value(),
            "database.username": username if backend != "sqlite" else "",
            "database.password_reference": reference,
            "database.password_configured": password_configured,
            "database.access_file": self.access_file.text().strip() if backend == "access" else "",
            "database.access_driver": self.access_driver.currentText().strip(),
            "database.sqlserver_driver": self.sqlserver_driver.currentText().strip(),
            "database.pool_pre_ping": self.pool_pre_ping.isChecked(),
            "database.pool_recycle_seconds": self.pool_recycle.value(),
        }
        before_url = self.configuration_service.get_setting("database.url")
        before = {
            "backend": self.configuration_service.get_setting("database.backend") or "sqlite",
            "url_configured": bool(before_url),
            "database_name": self.configuration_service.get_setting("database.name"),
            "host": self.configuration_service.get_setting("database.host"),
            "port": self.configuration_service.get_setting("database.port"),
            "username": self.configuration_service.get_setting("database.username"),
            "password_configured": self._password_configured,
            "pool_pre_ping": self.configuration_service.get_setting("database.pool_pre_ping"),
            "pool_recycle_seconds": self.configuration_service.get_setting(
                "database.pool_recycle_seconds"
            ),
        }
        after = {
            "backend": values["database.backend"],
            "url_configured": True,
            "database_name": values["database.name"],
            "host": values["database.host"],
            "port": values["database.port"],
            "username": values["database.username"],
            "password_configured": values["database.password_configured"],
            "pool_pre_ping": values["database.pool_pre_ping"],
            "pool_recycle_seconds": values["database.pool_recycle_seconds"],
        }

        settings_persisted = False
        snapshot_names: tuple[str, str] | None = None

        def persist_database_settings() -> None:
            nonlocal settings_persisted, snapshot_names
            current_spec = self.configuration_service.get_connection_spec()
            target_spec = ConnectionSpec(
                backend=backend,
                options={
                    "url": url,
                    "pool_pre_ping": values["database.pool_pre_ping"],
                    "pool_recycle": values["database.pool_recycle_seconds"],
                },
            )
            current_url = current_spec.options.get("url")
            same_database = False
            if current_spec.backend == backend and isinstance(current_url, (str, type(url))):
                try:
                    current_url_value = (
                        make_url(current_url) if isinstance(current_url, str) else current_url
                    )
                    same_database = current_url_value == url
                except ArgumentError:
                    same_database = False
            if not same_database:
                snapshot_directory = AppPaths.create().data_dir / "database-snapshots"
                switch_service = DatabaseSwitchService(
                    Path(__file__).resolve().parents[4], snapshot_directory
                )
                try:
                    source_snapshot, target_snapshot = switch_service.prepare_switch(
                        current_spec,
                        target_spec,
                    )
                except Exception as exc:
                    logger.exception("Could not prepare business database switch.")
                    raise ConfigurationError(str(exc)) from exc
                snapshot_names = (source_snapshot.name, target_snapshot.name)
            if password:
                try:
                    self.configuration_service.credential_service.store(reference, password)
                except KeyringError as exc:
                    raise ConfigurationError(
                        "The database password could not be saved to the OS credential manager."
                    ) from exc
            self.configuration_service.set_settings(values)
            settings_persisted = True

        saved = self.save(
            "database",
            before,
            after,
            persist_database_settings,
        )
        if saved or settings_persisted:
            self._password_configured = password_configured
            self._legacy_password = None
            self.password.clear()
            self.password.setPlaceholderText(
                "Optional for MySQL/MariaDB"
                if backend in {"mysql", "mariadb"} and not self._password_configured
                else "Leave blank to keep the saved password"
                if self._password_configured
                else "Required for server databases"
            )
            if snapshot_names is not None:
                self.status.setText(
                    f"Database snapshots saved: {snapshot_names[0]} and {snapshot_names[1]}. "
                    "Restart the application to connect to the new database."
                )
                self.status.setProperty("status", "success")
                self.status.style().unpolish(self.status)
                self.status.style().polish(self.status)


class _HostSettings(_SettingsForm):
    def __init__(
        self,
        configuration_service: ConfigurationService,
        audit_log: AuditLogService,
    ) -> None:
        super().__init__(configuration_service, audit_log, "host")
        self.add_heading("Host service", "Configure the local service that shares project data.")
        form = self.add_form()

        current = configuration_service.get_host_settings()
        self.bind_host = QLineEdit(str(current["bind_host"]))
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(_as_int(current["port"], 8765))
        self.auto_start = QCheckBox("Start with the application")
        self.discovery = QCheckBox("Advertise this host for network discovery")
        self.service_name = QLineEdit(str(current["service_name"]))
        self.auto_start.setChecked(bool(current["auto_start"]))
        self.discovery.setChecked(bool(current["discovery_enabled"]))
        form.addRow("Bind address", self.bind_host)
        form.addRow("Port", self.port)
        form.addRow("", self.auto_start)
        form.addRow("", self.discovery)
        form.addRow("Service name", self.service_name)
        self.add_save_button(self._save)

    def _save(self) -> None:
        before = self.configuration_service.get_host_settings()
        after = {
            "bind_host": self.bind_host.text().strip(),
            "port": self.port.value(),
            "auto_start": self.auto_start.isChecked(),
            "discovery_enabled": self.discovery.isChecked(),
            "service_name": self.service_name.text().strip(),
        }
        self.save(
            "host",
            before,
            after,
            lambda: self.configuration_service.save_host_settings(**after),
        )


class _ClientSettings(_SettingsForm):
    def __init__(
        self,
        configuration_service: ConfigurationService,
        audit_log: AuditLogService,
    ) -> None:
        super().__init__(configuration_service, audit_log, "client")
        self.add_heading(
            "Client connection",
            "Configure reconnection behavior for host connections.",
        )
        form = self.add_form()

        current = configuration_service.get_client_settings()
        self.auto_reconnect = QCheckBox("Reconnect automatically")
        self.discovery = QCheckBox("Discover hosts on the local network")
        self.timeout = QSpinBox()
        self.timeout.setRange(1, 3600)
        self.timeout.setSuffix(" seconds")
        self.reconnect_interval = QSpinBox()
        self.reconnect_interval.setRange(1, 3600)
        self.reconnect_interval.setSuffix(" seconds")
        self.auto_reconnect.setChecked(bool(current["auto_reconnect"]))
        self.discovery.setChecked(bool(current["discovery_enabled"]))
        self.timeout.setValue(_as_int(current["connection_timeout"], 10))
        self.reconnect_interval.setValue(_as_int(current["reconnect_interval"], 5))
        form.addRow("", self.auto_reconnect)
        form.addRow("", self.discovery)
        form.addRow("Connection timeout", self.timeout)
        form.addRow("Reconnect interval", self.reconnect_interval)
        self.add_save_button(self._save)

    def _save(self) -> None:
        before = self.configuration_service.get_client_settings()
        after = {
            "auto_reconnect": self.auto_reconnect.isChecked(),
            "discovery_enabled": self.discovery.isChecked(),
            "connection_timeout": self.timeout.value(),
            "reconnect_interval": self.reconnect_interval.value(),
        }
        self.save(
            "client",
            before,
            after,
            lambda: self.configuration_service.save_client_settings(**after),
        )


class _CloudSettingsView(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 18, 0, 0)
        panel = QFrame()
        panel.setObjectName("cloudPanel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(32, 40, 32, 40)
        panel_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel("Cloud settings")
        title.setObjectName("formHeading")
        note = QLabel("Cloud settings will be available in a future update.")
        note.setObjectName("mutedText")
        panel_layout.addWidget(title, alignment=Qt.AlignmentFlag.AlignCenter)
        panel_layout.addWidget(note, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(panel, 1)


def _set_combo_value(combo: QComboBox, value: object) -> None:
    index = combo.findData(value)
    if index < 0:
        combo.addItem(f"Current ({value})", value)
        index = combo.count() - 1
    combo.setCurrentIndex(index)


def _as_int(value: object, default: int) -> int:
    return value if isinstance(value, int) else default


def _parse_odbc_connection_string(connection_string: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    value: list[str] = []
    braced = False
    index = 0

    def save_field() -> None:
        field = "".join(value).strip()
        key, separator, field_value = field.partition("=")
        if separator:
            fields[key.strip().upper()] = field_value.strip()
        value.clear()

    while index < len(connection_string):
        character = connection_string[index]
        if character == "}" and braced and index + 1 < len(connection_string):
            if connection_string[index + 1] == "}":
                value.append("}")
                index += 2
                continue
        if character == "{":
            braced = True
        elif character == "}" and braced:
            braced = False
        elif character == ";" and not braced:
            save_field()
        else:
            value.append(character)
        index += 1

    save_field()
    return fields
