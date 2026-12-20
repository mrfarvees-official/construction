"""Application-wide theme and color palette management."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QWidget

from src.core.local_settings import LOCAL_SETTINGS
from src.services.configuration_service import ConfigurationService

_LIGHT_COLORS = {
    name: str(LOCAL_SETTINGS[f"ui.colors.{name}"][0])
    for name in ("accent", "background", "surface", "text", "muted_text", "border", "hover")
}
_DARK_COLORS = {
    "accent": "#84ADFF",
    "background": "#101828",
    "surface": "#1D2939",
    "text": "#F2F4F7",
    "muted_text": "#98A2B3",
    "border": "#344054",
    "hover": "#344054",
}
_COLOR_KEYS = {
    "accent": "ui.colors.accent",
    "background": "ui.colors.background",
    "surface": "ui.colors.surface",
    "text": "ui.colors.text",
    "muted_text": "ui.colors.muted_text",
    "border": "ui.colors.border",
    "hover": "ui.colors.hover",
}
MIN_FONT_SIZE = 8
MAX_FONT_SIZE = 32


class ThemeManager:
    """Apply saved appearance preferences to the running Qt application."""

    def __init__(self, configuration_service: ConfigurationService) -> None:
        app = QApplication.instance()
        if not isinstance(app, QApplication):
            raise RuntimeError("ThemeManager requires an active QApplication.")
        self.app = app
        self.configuration_service = configuration_service
        self._system_palette = app.palette()
        self._active_colors: dict[str, str] | None = None
        self._preferred_font_family = app.font().family()
        self._preferred_font_size = app.font().pointSize()
        self._applied_font_size = app.font().pointSize()
        self._active_colors: dict[str, str] | None = None
        self._preferred_font_family = app.font().family()
        self._preferred_font_size = app.font().pointSize()
        self._applied_font_size = app.font().pointSize()

    def default_colors(self, theme: str) -> dict[str, str]:
        if theme == "system":
            return {
                "accent": _LIGHT_COLORS["accent"],
                "background": self._system_palette.color(QPalette.ColorRole.Window).name(),
                "surface": self._system_palette.color(QPalette.ColorRole.Base).name(),
                "text": self._system_palette.color(QPalette.ColorRole.WindowText).name(),
                "muted_text": self._system_palette.color(QPalette.ColorRole.PlaceholderText).name(),
                "border": self._system_palette.color(QPalette.ColorRole.Mid).name(),
                "hover": _LIGHT_COLORS["hover"],
            }
        return dict(_DARK_COLORS if theme == "dark" else _LIGHT_COLORS)

    def apply_saved(self, window: QWidget | None = None) -> None:
        theme = self.configuration_service.get_setting("ui.theme")
        theme_name = (
            theme if isinstance(theme, str) and theme in {"system", "light", "dark"} else "system"
        )
        colors = self.saved_colors(theme_name)
        font_family = self.configuration_service.get_setting("ui.font.family")
        font_size = self.configuration_service.get_setting("ui.font.size")
        self.apply(theme_name, colors, font_family, font_size, window)

    def font_size_limits(self, window: QWidget | None = None) -> tuple[int, int]:
        screen = window.screen() if window is not None else self.app.primaryScreen()
        available = screen.availableGeometry() if screen is not None else None
        if available is None:
            return MIN_FONT_SIZE, 16

        width = available.width()
        height = available.height()
        if window is not None and window.width() > 0 and window.height() > 0:
            width = min(width, window.width())
            height = min(height, window.height())
        return MIN_FONT_SIZE, maximum_font_size_for_dimensions(width, height)

    def apply_for_window(self, window: QWidget) -> int:
        return self._apply_font_size(self._preferred_font_size, window)

    def saved_colors(self, theme: str) -> dict[str, object | None]:
        light_defaults = self.default_colors("light")
        theme_defaults = self.default_colors(theme)
        colors: dict[str, object | None] = {}
        for name, setting_key in _COLOR_KEYS.items():
            value = self.configuration_service.get_setting(setting_key)
            if (
                theme != "light"
                and isinstance(value, str)
                and QColor(value).isValid()
                and QColor(value).name() == QColor(light_defaults[name]).name()
            ):
                value = None
            colors[name] = value if value is not None else theme_defaults[name]
        return colors

    def apply(
        self,
        theme: str,
        colors: Mapping[str, object] | None = None,
        font_family: object = None,
        font_size: object = None,
        window: QWidget | None = None,
    ) -> None:
        if theme not in {"system", "light", "dark"}:
            raise ValueError(f"Unsupported UI theme: {theme}")

        base_colors = self.default_colors(theme)
        palette = QPalette(self._system_palette)
        resolved: dict[str, str] = {}
        for name, fallback in base_colors.items():
            candidate = (colors or {}).get(name, fallback)
            color = QColor(candidate) if isinstance(candidate, str) else QColor()
            if not color.isValid():
                color = QColor(fallback)
            resolved[name] = color.name()

        palette.setColor(QPalette.ColorRole.Window, QColor(resolved["background"]))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(resolved["text"]))
        palette.setColor(QPalette.ColorRole.Base, QColor(resolved["surface"]))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(resolved["background"]))
        palette.setColor(QPalette.ColorRole.Text, QColor(resolved["text"]))
        palette.setColor(QPalette.ColorRole.Button, QColor(resolved["surface"]))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor(resolved["text"]))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(resolved["accent"]))
        accent_color = QColor(resolved["accent"])
        accent_luminance = (
            0.2126 * accent_color.redF()
            + 0.7152 * accent_color.greenF()
            + 0.0722 * accent_color.blueF()
        )
        resolved["accent_text"] = "#000000" if accent_luminance > 0.55 else "#FFFFFF"
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(resolved["accent_text"]))
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(resolved["muted_text"]))
        self.app.setPalette(palette)
        configured_family = font_family or self.configuration_service.get_setting("ui.font.family")
        family = configured_family if isinstance(configured_family, str) else "Segoe UI"
        configured_size = font_size or self.configuration_service.get_setting("ui.font.size")
        requested_size = (
            configured_size
            if isinstance(configured_size, int)
            and not isinstance(configured_size, bool)
            and configured_size >= MIN_FONT_SIZE
            else 10
        )
        self._preferred_font_family = family
        self._preferred_font_size = requested_size
        self._active_colors = resolved
        self._apply_font_size(requested_size, window, force=True)

    def _apply_font_size(
        self,
        requested_size: int,
        window: QWidget | None,
        *,
        force: bool = False,
    ) -> int:
        minimum_size, maximum_size = self.font_size_limits(window)
        size = min(maximum_size, max(minimum_size, requested_size))
        if force or size != self._applied_font_size:
            self.app.setFont(QFont(self._preferred_font_family, size))
            if self._active_colors is not None:
                self.app.setStyleSheet(_application_style(self._active_colors, size))
            self._applied_font_size = size
        return size


def maximum_font_size_for_dimensions(width: int, height: int) -> int:
    return max(MIN_FONT_SIZE + 2, min(MAX_FONT_SIZE, width // 80, height // 40))


def _application_style(colors: Mapping[str, str], font_size: int) -> str:
    vertical_padding = max(8, round(font_size * 0.65))
    horizontal_padding = max(10, round(font_size * 0.9))
    minimum_height = round(font_size * 2.2)
    arrow_padding = horizontal_padding + 28
    arrow_width = max(22, horizontal_padding + 8)
    surface = QColor(colors["surface"])
    arrow_suffix = "-on-dark" if surface.lightnessF() < 0.5 else ""
    icon_directory = Path(__file__).with_name("icons")
    arrow_down = (icon_directory / f"chevron-down{arrow_suffix}.svg").as_posix()
    arrow_up = (icon_directory / f"chevron-up{arrow_suffix}.svg").as_posix()
    return f"""
    QWidget {{ color: {colors["text"]}; }}
    QMainWindow, QStackedWidget, QWidget#contentPanel, QWidget#authPage {{
        background: {colors["background"]};
    }}
    QLabel {{ background: transparent; }}
    QFrame#sidebar, QFrame#authPanel, QFrame#settingsCard, QFrame#activityCard,
    QFrame#emptyPanel, QFrame#cloudPanel, QFrame#metricCard {{
        background: {colors["surface"]};
        border: 1px solid {colors["border"]};
        border-radius: 8px;
    }}
    QFrame#sidebar {{ border-top: 0; border-bottom: 0; border-left: 0; border-radius: 0; }}
    QFrame#profileCard {{ background: {colors["background"]}; border: 0; border-radius: 8px; }}
    QToolButton#profileButton {{
        color: {colors["text"]};
        background: {colors["background"]};
        border: 0;
        border-radius: 8px;
        padding: {vertical_padding}px 36px {vertical_padding}px {horizontal_padding}px;
        text-align: left;
        font-weight: 600;
    }}
    QToolButton#profileButton::menu-indicator {{
        subcontrol-origin: padding;
        subcontrol-position: right center;
        width: 14px;
        right: 12px;
    }}
    QToolButton#profileButton:hover {{ background: {colors["hover"]}; }}
    QMenu {{
        color: {colors["text"]};
        background: {colors["surface"]};
        border: 1px solid {colors["border"]};
        padding: 4px;
    }}
    QMenu::item {{ padding: {vertical_padding}px 20px; border-radius: 4px; }}
    QMenu::item:selected {{ color: {colors["accent_text"]}; background: {colors["accent"]}; }}
    QTabWidget::pane {{ background: transparent; border: 0; }}
    QLabel#heading, QLabel#brand {{ color: {colors["text"]}; }}
    QLabel#mutedText, QLabel#brandSubtitle, QLabel#sectionLabel {{ color: {colors["muted_text"]}; }}
    QLabel[status="error"] {{ color: #B42318; }}
    QLabel[status="success"] {{ color: #067647; }}
    QPushButton {{
        color: {colors["text"]};
        background: {colors["surface"]};
        border: 1px solid {colors["border"]};
        border-radius: 6px;
        padding: {vertical_padding}px {horizontal_padding}px;
        min-height: {minimum_height}px;
    }}
    QPushButton:hover {{ border-color: {colors["accent"]}; }}
    QPushButton[primary="true"] {{
        color: {colors["accent_text"]};
        background: {colors["accent"]};
        border: 0;
        font-weight: 600;
    }}
    QPushButton[primary="true"]:hover {{ border: 1px solid {colors["accent"]}; }}
    QPushButton[active="true"] {{
        color: {colors["accent"]};
        background: {colors["background"]};
        border-color: transparent;
        font-weight: 600;
        text-align: left;
    }}
    QPushButton#sidebarNav {{
        border: 0;
        background: transparent;
        text-align: left;
        padding: {vertical_padding}px {horizontal_padding}px;
    }}
    QPushButton#sidebarNav:hover {{ background: {colors["hover"]}; }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QAbstractSpinBox {{
        color: {colors["text"]};
        background: {colors["surface"]};
        border: 1px solid {colors["border"]};
        border-radius: 5px;
        padding: {vertical_padding}px {horizontal_padding}px;
        min-height: {minimum_height}px;
        selection-background-color: {colors["accent"]};
    }}
    QComboBox {{ padding-right: {arrow_padding}px; }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: {arrow_width}px;
        border-left: 1px solid {colors["border"]};
    }}
    QComboBox::down-arrow {{
        image: url("{arrow_down}");
        width: 12px;
        height: 12px;
    }}
    QSpinBox {{ padding-right: {arrow_padding}px; }}
    QSpinBox::up-button, QSpinBox::down-button {{
        subcontrol-origin: border;
        width: {arrow_width}px;
        border-left: 1px solid {colors["border"]};
    }}
    QSpinBox::up-button {{
        subcontrol-position: top right;
        border-bottom: 1px solid {colors["border"]};
    }}
    QSpinBox::down-button {{ subcontrol-position: bottom right; }}
    QSpinBox::up-arrow {{
        image: url("{arrow_up}");
        width: 12px;
        height: 12px;
    }}
    QSpinBox::down-arrow {{
        image: url("{arrow_down}");
        width: 12px;
        height: 12px;
    }}
    QCheckBox {{ color: {colors["text"]}; spacing: {horizontal_padding // 2}px; }}
    QCheckBox::indicator {{
        width: {max(16, round(font_size * 1.25))}px;
        height: {max(16, round(font_size * 1.25))}px;
    }}
    QTabBar::tab {{
        background: transparent;
        color: {colors["muted_text"]};
        border: 0;
        border-bottom: 2px solid transparent;
        padding: {vertical_padding}px {horizontal_padding}px;
        margin-right: 8px;
        font-size: 12px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{ color: {colors["accent"]}; border-bottom-color: {colors["accent"]}; }}
    QTabBar::tab:hover:!selected {{ color: {colors["text"]}; background: {colors["background"]}; }}
    """
