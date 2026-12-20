"""Application-wide theme and color palette management."""

from __future__ import annotations

from collections.abc import Mapping

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from src.core.local_settings import LOCAL_SETTINGS
from src.services.configuration_service import ConfigurationService

_LIGHT_COLORS = {
    name: str(LOCAL_SETTINGS[f"ui.colors.{name}"][0])
    for name in ("accent", "background", "surface", "text", "muted_text", "border")
}
_DARK_COLORS = {
    "accent": "#84ADFF",
    "background": "#101828",
    "surface": "#1D2939",
    "text": "#F2F4F7",
    "muted_text": "#98A2B3",
    "border": "#344054",
}
_COLOR_KEYS = {
    "accent": "ui.colors.accent",
    "background": "ui.colors.background",
    "surface": "ui.colors.surface",
    "text": "ui.colors.text",
    "muted_text": "ui.colors.muted_text",
    "border": "ui.colors.border",
}


class ThemeManager:
    """Apply saved appearance preferences to the running Qt application."""

    def __init__(self, configuration_service: ConfigurationService) -> None:
        app = QApplication.instance()
        if not isinstance(app, QApplication):
            raise RuntimeError("ThemeManager requires an active QApplication.")
        self.app = app
        self.configuration_service = configuration_service
        self._system_palette = app.palette()

    def default_colors(self, theme: str) -> dict[str, str]:
        if theme == "system":
            return {
                "accent": _LIGHT_COLORS["accent"],
                "background": self._system_palette.color(QPalette.ColorRole.Window).name(),
                "surface": self._system_palette.color(QPalette.ColorRole.Base).name(),
                "text": self._system_palette.color(QPalette.ColorRole.WindowText).name(),
                "muted_text": self._system_palette.color(QPalette.ColorRole.PlaceholderText).name(),
                "border": self._system_palette.color(QPalette.ColorRole.Mid).name(),
            }
        return dict(_DARK_COLORS if theme == "dark" else _LIGHT_COLORS)

    def apply_saved(self) -> None:
        theme = self.configuration_service.get_setting("ui.theme")
        theme_name = (
            theme if isinstance(theme, str) and theme in {"system", "light", "dark"} else "system"
        )
        colors = self.saved_colors(theme_name)
        font_family = self.configuration_service.get_setting("ui.font.family")
        font_size = self.configuration_service.get_setting("ui.font.size")
        self.apply(theme_name, colors, font_family, font_size)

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
        size = (
            configured_size
            if isinstance(configured_size, int)
            and not isinstance(configured_size, bool)
            and 8 <= configured_size <= 24
            else 10
        )
        self.app.setFont(QFont(family, size))
        self.app.setStyleSheet(_application_style(resolved))


def _application_style(colors: Mapping[str, str]) -> str:
    return f"""
    QWidget {{ color: {colors["text"]}; }}
    QMainWindow, QStackedWidget, QWidget#contentPanel, QWidget#authPage {{
        background: {colors["background"]};
    }}
    QLabel {{ background: transparent; }}
    QFrame#sidebar, QFrame#settingsCard, QFrame#activityCard,
    QFrame#emptyPanel, QFrame#cloudPanel, QFrame#metricCard {{
        background: {colors["surface"]};
        border: 1px solid {colors["border"]};
        border-radius: 8px;
    }}
    QFrame#sidebar {{ border-top: 0; border-bottom: 0; border-left: 0; border-radius: 0; }}
    QFrame#profileCard {{ background: {colors["background"]}; border: 0; border-radius: 8px; }}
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
        padding: 9px 14px;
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
        padding: 11px 12px;
    }}
    QPushButton#sidebarNav:hover {{ background: {colors["background"]}; }}
    QLineEdit, QComboBox, QSpinBox {{
        color: {colors["text"]};
        background: {colors["surface"]};
        border: 1px solid {colors["border"]};
        border-radius: 5px;
        padding: 7px 9px;
        selection-background-color: {colors["accent"]};
    }}
    QCheckBox {{ color: {colors["text"]}; spacing: 8px; }}
    QTabBar::tab {{
        background: transparent;
        color: {colors["muted_text"]};
        border: 0;
        border-bottom: 2px solid transparent;
        padding: 11px 16px;
        margin-right: 8px;
        font-size: 12px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{ color: {colors["accent"]}; border-bottom-color: {colors["accent"]}; }}
    QTabBar::tab:hover:!selected {{ color: {colors["text"]}; background: {colors["background"]}; }}
    """
