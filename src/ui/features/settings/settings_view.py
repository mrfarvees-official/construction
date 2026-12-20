"""Settings scope selector and grouped local settings forms."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFontComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError

from src.core.exceptions import ConfigurationError
from src.core.operating_mode import OperatingMode
from src.services.audit_log_service import AuditLoggingError, AuditLogService
from src.services.configuration_service import ConfigurationService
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


class SettingsView(QWidget):
    """Top-level Local, Cloud, and Appearance settings tabs."""

    def __init__(
        self,
        configuration_service: ConfigurationService,
        audit_log: AuditLogService,
        theme_manager: ThemeManager | None = None,
    ) -> None:
        super().__init__()
        self.theme_manager = theme_manager or ThemeManager(configuration_service)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 32)
        layout.setSpacing(18)

        title = QLabel("Settings")
        title.setObjectName("heading")
        title.setStyleSheet("font-size: 25px; font-weight: 700;")
        subtitle = QLabel("Manage preferences and connection settings for this workspace.")
        subtitle.setObjectName("mutedText")
        subtitle.setStyleSheet("font-size: 13px;")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        self.settings_tabs = QTabWidget()
        self.settings_tabs.setDocumentMode(True)
        self.local_settings = LocalSettingsView(
            configuration_service,
            audit_log,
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
        outer.setContentsMargins(0, 16, 0, 0)
        outer.setSpacing(14)

        self.card = QFrame()
        self.card.setObjectName("settingsCard")
        self.card_layout = QVBoxLayout(self.card)
        self.card_layout.setContentsMargins(24, 22, 24, 22)
        self.card_layout.setSpacing(18)
        outer.addWidget(self.card)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setObjectName("mutedText")
        outer.addWidget(self.status)
        outer.addStretch(1)

    def add_heading(self, title: str, description: str) -> None:
        heading = QLabel(title)
        heading.setStyleSheet("font-size: 16px; font-weight: 600;")
        note = QLabel(description)
        note.setObjectName("mutedText")
        note.setStyleSheet("font-size: 12px;")
        note.setWordWrap(True)
        self.card_layout.addWidget(heading)
        self.card_layout.addWidget(note)

    def add_form(self) -> QFormLayout:
        form = QFormLayout()
        form.setHorizontalSpacing(28)
        form.setVerticalSpacing(16)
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
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(16)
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
        self.theme.currentIndexChanged.connect(self._theme_changed)
        self.add_save_button(self._save)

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
        self._previous_theme = selected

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
            **{f"ui.colors.{name}": value for name, value in colors.items()},
        }
        before = {
            "theme": self.setting("ui.theme", "system"),
            "font_family": self.setting("ui.font.family", "Segoe UI"),
            "font_size": self.setting("ui.font.size", 10),
            **{
                f"color_{name}": self.setting(
                    f"ui.colors.{name}",
                    self.theme_manager.default_colors(
                        str(self.configuration_service.get_setting("ui.theme") or "system")
                    )[name],
                )
                for _, name in self._COLORS
            },
        }
        after = {
            "theme": values["ui.theme"],
            "font_family": values["ui.font.family"],
            "font_size": values["ui.font.size"],
            **{f"color_{name}": value for name, value in colors.items()},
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
            self._saved_font_size = selected_font_size
            self._font_size_user_changed = False
            self.theme_manager.apply(
                str(values["ui.theme"]),
                colors,
                values["ui.font.family"],
                values["ui.font.size"],
                self.window(),
            )


class _DatabaseSettings(_SettingsForm):
    def __init__(
        self,
        configuration_service: ConfigurationService,
        audit_log: AuditLogService,
    ) -> None:
        super().__init__(configuration_service, audit_log, "database")
        self.add_heading(
            "Business database",
            "Choose the database used for projects and user accounts. Connection changes take "
            "effect after restarting the application.",
        )
        form = self.add_form()

        self.backend = QComboBox()
        for label, key in _DATABASE_BACKENDS:
            self.backend.addItem(label, key)
        current_backend = self.configuration_service.get_setting("database.backend") or "sqlite"
        _set_combo_value(self.backend, current_backend)

        self.url = QLineEdit()
        self.url.setEchoMode(QLineEdit.EchoMode.Password)
        self.url.setPlaceholderText("sqlite:///business.db")
        current_url = self.configuration_service.get_setting("database.url")
        if isinstance(current_url, str):
            self.url.setText(current_url)
        self.reveal_url = QCheckBox("Show URL")
        self.reveal_url.toggled.connect(self._toggle_url_visibility)
        url_field = QVBoxLayout()
        url_field.addWidget(self.url)
        url_field.addWidget(self.reveal_url)

        self.pool_pre_ping = QCheckBox("Check connections before use")
        self.pool_recycle = QSpinBox()
        self.pool_recycle.setRange(-1, 86400)
        self.pool_recycle.setSuffix(" seconds")
        form.addRow("Database type", self.backend)
        form.addRow("Connection URL", url_field)
        form.addRow("", self.pool_pre_ping)
        form.addRow("Connection recycle", self.pool_recycle)

        pre_ping = self.configuration_service.get_setting("database.pool_pre_ping")
        self.pool_pre_ping.setChecked(pre_ping if isinstance(pre_ping, bool) else True)
        recycle = self.configuration_service.get_setting("database.pool_recycle_seconds")
        self.pool_recycle.setValue(recycle if isinstance(recycle, int) else 1800)
        self.add_save_button(self._save)

    def _toggle_url_visibility(self, visible: bool) -> None:
        self.url.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)

    def _save(self) -> None:
        backend = self.backend.currentData()
        url = self.url.text().strip()
        if not isinstance(backend, str) or not url:
            self.status.setText("Select a database type and enter its connection URL.")
            self.status.setProperty("status", "error")
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)
            return
        try:
            url_backend = make_url(url).get_backend_name()
        except ArgumentError:
            self.status.setText("Enter a valid SQLAlchemy connection URL.")
            self.status.setProperty("status", "error")
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)
            return

        expected_backend = {"sqlserver": "mssql"}.get(backend, backend)
        if url_backend != expected_backend:
            self.status.setText(
                f"The URL uses the {url_backend} dialect, but {backend} is selected."
            )
            self.status.setProperty("status", "error")
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)
            return

        values = {
            "database.backend": backend,
            "database.url": url,
            "database.pool_pre_ping": self.pool_pre_ping.isChecked(),
            "database.pool_recycle_seconds": self.pool_recycle.value(),
        }
        before_url = self.configuration_service.get_setting("database.url")
        before = {
            "backend": self.configuration_service.get_setting("database.backend") or "sqlite",
            "url_configured": bool(before_url),
            "pool_pre_ping": self.configuration_service.get_setting("database.pool_pre_ping"),
            "pool_recycle_seconds": self.configuration_service.get_setting(
                "database.pool_recycle_seconds"
            ),
        }
        after = {
            "backend": values["database.backend"],
            "url_configured": bool(values["database.url"]),
            "pool_pre_ping": values["database.pool_pre_ping"],
            "pool_recycle_seconds": values["database.pool_recycle_seconds"],
        }
        self.save(
            "database",
            before,
            after,
            lambda: self.configuration_service.set_settings(values),
        )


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
        title.setStyleSheet("font-size: 17px; font-weight: 600;")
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
