"""Application-wide theme and color palette management."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QLayout, QTableWidget, QWidget

from src.core.local_settings import LOCAL_SETTINGS
from src.services.configuration_service import ConfigurationService

_LIGHT_COLORS = {
    name: str(
        LOCAL_SETTINGS[
            f"ui.colors.border.light" if name == "border" else f"ui.colors.{name}"
        ][0]
    )
    for name in (
        "accent",
        "background",
        "surface",
        "text",
        "muted_text",
        "border",
        "hover",
        "hover_text",
    )
}
_DARK_COLORS = {
    "accent": "#84ADFF",
    "background": "#101828",
    "surface": "#1D2939",
    "text": "#F2F4F7",
    "muted_text": "#98A2B3",
    "border": "#344054",
    "hover": "#344054",
    "hover_text": "#FFFFFF",
}
_COLOR_KEYS = {
    "accent": "ui.colors.accent",
    "background": "ui.colors.background",
    "surface": "ui.colors.surface",
    "text": "ui.colors.text",
    "muted_text": "ui.colors.muted_text",
    "hover": "ui.colors.hover",
    "hover_text": "ui.colors.hover_text",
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
        self._style_preferences = self.style_preferences()

    def default_colors(self, theme: str) -> dict[str, str]:
        if theme == "system":
            result = {
                "accent": _LIGHT_COLORS["accent"],
                "background": self._system_palette.color(QPalette.ColorRole.Window).name(),
                "surface": self._system_palette.color(QPalette.ColorRole.Base).name(),
                "text": self._system_palette.color(QPalette.ColorRole.WindowText).name(),
                "muted_text": self._system_palette.color(QPalette.ColorRole.PlaceholderText).name(),
                "border": "#D0D5DD",
                "hover": _LIGHT_COLORS["hover"],
                "hover_text": _LIGHT_COLORS["hover_text"],
            }
            result["border"] = self._system_palette.color(QPalette.ColorRole.Mid).name()
            return result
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
        border_key = f"ui.colors.border.{theme}"
        border = self.configuration_service.get_setting(border_key)
        if not isinstance(border, str):
            legacy = self.configuration_service.get_setting("ui.colors.border")
            active_theme = self.configuration_service.get_setting("ui.theme") or "system"
            if (
                theme == active_theme
                and isinstance(legacy, str)
                and QColor(legacy).name() != QColor(_LIGHT_COLORS["border"]).name()
            ):
                border = legacy
        colors["border"] = border if isinstance(border, str) else theme_defaults["border"]
        return colors

    def style_preferences(self) -> dict[str, object]:
        """Read and clamp shared typography and spacing preferences."""
        defaults = {
            "font_weight": 400,
            "font_italic": False,
            "hover_font_weight": 600,
            "hover_font_italic": False,
            "corner_radius": 8,
            "margin": 1,
            "padding": 8,
            "spacing": 4,
            "sidebar_spacing": 2,
            "sidebar_item_height": 34,
            "form_row_spacing": 10,
            "section_spacing": 14,
            "dialog_spacing": 12,
            "input_height": 38,
            "input_padding": 8,
            "button_height": 36,
            "table_row_height": 40,
        }
        setting_keys = {
            "font_weight": "ui.font.weight",
            "font_italic": "ui.font.italic",
            "hover_font_weight": "ui.font.hover.weight",
            "hover_font_italic": "ui.font.hover.italic",
            "corner_radius": "ui.style.corner_radius_px",
            "margin": "ui.layout.margin_px",
            "padding": "ui.layout.padding_px",
            "spacing": "ui.layout.spacing_px",
            "sidebar_spacing": "ui.layout.sidebar_spacing_px",
            "sidebar_item_height": "ui.layout.sidebar_item_height_px",
            "form_row_spacing": "ui.layout.form_row_spacing_px",
            "section_spacing": "ui.layout.section_spacing_px",
            "dialog_spacing": "ui.layout.dialog_spacing_px",
            "input_height": "ui.component.input_height_px",
            "input_padding": "ui.component.input_padding_px",
            "button_height": "ui.component.button_height_px",
            "table_row_height": "ui.component.table_row_height_px",
        }
        values = {name: self.configuration_service.get_setting(key) for name, key in setting_keys.items()}
        weights = (400, 500, 600, 700, 800)
        result: dict[str, object] = {}
        for name, default in defaults.items():
            value = values[name]
            if name in {"font_weight", "hover_font_weight"}:
                result[name] = value if isinstance(value, int) and value in weights else default
            elif name in {"font_italic", "hover_font_italic"}:
                result[name] = value if isinstance(value, bool) else default
            else:
                result[name] = (
                    min(64, max(0, value))
                    if isinstance(value, int) and not isinstance(value, bool)
                    else default
                )
        return result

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
        palette.setColor(QPalette.ColorRole.Link, QColor(resolved["accent"]))
        palette.setColor(QPalette.ColorRole.LinkVisited, QColor(resolved["accent"]))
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
        self._style_preferences = self.style_preferences()
        self.app.setProperty("ui_table_row_height", int(self._style_preferences["table_row_height"]))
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
            font = QFont(self._preferred_font_family, size)
            font.setWeight(QFont.Weight(int(self._style_preferences["font_weight"])))
            font.setItalic(bool(self._style_preferences["font_italic"]))
            self.app.setFont(font)
            if self._active_colors is not None:
                self.app.setStyleSheet(
                    _application_style(self._active_colors, size, self._style_preferences)
                )
                for table in self.app.findChildren(QTableWidget):
                    table.verticalHeader().setDefaultSectionSize(
                        int(self._style_preferences["table_row_height"])
                    )
                self.app.setProperty(
                    "ui_table_row_height", int(self._style_preferences["table_row_height"])
                )
                for top_level in self.app.topLevelWidgets():
                    for layout in top_level.findChildren(QLayout):
                        role = layout.property("uiSpacingRole")
                        if role == "section":
                            layout.setSpacing(int(self._style_preferences["section_spacing"]))
                        elif role == "dialog":
                            layout.setSpacing(int(self._style_preferences["dialog_spacing"]))
                        elif role == "form-row" and hasattr(layout, "setVerticalSpacing"):
                            layout.setVerticalSpacing(int(self._style_preferences["form_row_spacing"]))
                    sidebar = top_level.findChild(QWidget, "sidebar")
                    if sidebar is not None and sidebar.layout() is not None:
                        sidebar.layout().setSpacing(int(self._style_preferences["sidebar_spacing"]))
            self._applied_font_size = size
        return size


def maximum_font_size_for_dimensions(width: int, height: int) -> int:
    return max(MIN_FONT_SIZE + 2, min(MAX_FONT_SIZE, width // 80, height // 40))


def _application_style(
    colors: Mapping[str, str],
    font_size: int,
    style: Mapping[str, object],
) -> str:
    vertical_padding = int(style["padding"])
    horizontal_padding = int(style["padding"])
    common_margin = int(style["margin"])
    corner_radius = int(style["corner_radius"])
    common_spacing = int(style["spacing"])
    dialog_spacing = int(style["dialog_spacing"])
    sidebar_item_height = int(style["sidebar_item_height"])
    input_height = int(style["input_height"])
    input_padding = int(style["input_padding"])
    button_height = int(style["button_height"])
    table_row_height = int(style["table_row_height"])
    hover_weight = int(style["hover_font_weight"])
    hover_italic = "italic" if style["hover_font_italic"] else "normal"
    minimum_height = input_height
    button_minimum_height = button_height
    small_font_size = max(8, round(font_size * 0.9))
    body_font_size = max(8, round(font_size * 1.3))
    heading_font_size = max(12, round(font_size * 2.5))
    arrow_padding = horizontal_padding + 28
    arrow_width = max(22, horizontal_padding + 8)
    surface = QColor(colors["surface"])
    arrow_suffix = "-on-dark" if surface.lightnessF() < 0.5 else ""
    icon_directory = Path(__file__).with_name("icons")
    arrow_down = (icon_directory / f"chevron-down{arrow_suffix}.svg").as_posix()
    arrow_up = (icon_directory / f"chevron-up{arrow_suffix}.svg").as_posix()
    return f"""
    QWidget {{
        color: {colors["text"]};
        font-weight: {int(style["font_weight"])};
        font-style: {"italic" if style["font_italic"] else "normal"};
    }}
    QMainWindow, QStackedWidget, QWidget#contentPanel, QWidget#authPage {{
        background: {colors["background"]};
    }}
    QLabel {{ background: transparent; }}
    QLabel#authLink {{ padding-top: 2px; }}
    QFrame#sidebar, QFrame#authPanel, QFrame#settingsCard, QFrame#activityCard,
    QFrame#emptyPanel, QFrame#cloudPanel, QFrame#metricCard {{
        background: {colors["surface"]};
        border: 1px solid {colors["border"]};
        border-radius: {corner_radius}px;
    }}
    QFrame#sidebar {{ border-top: 0; border-bottom: 0; border-left: 0; border-radius: 0; }}
    QFrame#profileCard {{ background: {colors["background"]}; border: 0; border-radius: {corner_radius}px; }}
    QToolButton#profileButton {{
        color: {colors["text"]};
        background: {colors["background"]};
        border: 0;
        border-radius: {corner_radius}px;
        padding: {vertical_padding}px 36px {vertical_padding}px {horizontal_padding}px;
        margin: {common_margin}px;
        text-align: left;
        font-weight: 600;
    }}
    QToolButton#profileButton::menu-indicator {{
        subcontrol-origin: padding;
        subcontrol-position: right center;
        width: 14px;
        right: 12px;
    }}
    QToolButton#profileButton:hover {{
        color: {colors["hover_text"]};
        background: {colors["hover"]};
        font-weight: {hover_weight};
        font-style: {hover_italic};
    }}
    QMenu {{
        color: {colors["text"]};
        background: {colors["surface"]};
        border: 1px solid {colors["border"]};
        padding: {vertical_padding}px;
        border-radius: {corner_radius}px;
    }}
    QMenu::item {{ padding: {vertical_padding}px 20px; border-radius: {corner_radius}px; }}
    QMenu::item:selected {{ color: {colors["accent_text"]}; background: {colors["accent"]}; }}
    QTabWidget::pane {{ background: transparent; border: 0; }}
    QLabel#heading {{ color: {colors["text"]}; font-size: {heading_font_size}px; font-weight: 700; }}
    QLabel#brand {{ color: {colors["text"]}; font-size: {round(font_size * 1.7)}px; font-weight: 700; }}
    QLabel#mutedText, QLabel#brandSubtitle, QLabel#sectionLabel {{ color: {colors["muted_text"]}; }}
    QLabel#brandSubtitle, QLabel#sectionLabel {{ font-size: {small_font_size}px; font-weight: 600; }}
    QLabel#sectionLabel {{ padding: {common_spacing * 2}px {horizontal_padding}px {vertical_padding}px; font-weight: 700; }}
    QLabel#activityTitle {{ font-size: {round(font_size * 1.5)}px; font-weight: 600; }}
    QLabel#metricCaption {{ font-size: {body_font_size}px; }}
    QLabel#metricValue {{ font-size: {round(font_size * 2.4)}px; font-weight: 700; }}
    QLabel#emptyMessage {{ font-size: {round(font_size * 1.6)}px; font-weight: 600; }}
    QLabel#emptyHint {{ padding-top: {vertical_padding * 2}px; }}
    QLabel#formHeading {{ font-size: {round(font_size * 1.6)}px; font-weight: 600; }}
    QLabel#formNote {{ font-size: {small_font_size}px; }}
    QLabel#mutedText {{ font-size: {body_font_size}px; }}
    QLabel[status="error"] {{ color: #B42318; }}
    QLabel[status="success"] {{ color: #067647; }}
    QDialog {{
        color: {colors["text"]};
        background: {colors["surface"]};
        min-width: 680px;
    }}
    QDialog QLabel {{ background: transparent; }}
    QDialog QLabel#mutedText {{ color: {colors["muted_text"]}; }}
    QDialog QFormLayout QLabel {{ color: {colors["muted_text"]}; font-weight: 600; }}
    QDialog QScrollArea {{
        background: {colors["background"]};
        border: 1px solid {colors["border"]};
        border-radius: {corner_radius}px;
    }}
    QDialog QDialogButtonBox {{
        border-top: 1px solid {colors["border"]};
        padding-top: {dialog_spacing}px;
        margin-top: {dialog_spacing}px;
    }}
    QDialogButtonBox QPushButton {{ min-width: 88px; }}
    QDialogButtonBox QPushButton:default {{
        color: {colors["accent_text"]};
        background: {colors["accent"]};
        border-color: {colors["accent"]};
        font-weight: 600;
    }}
    QDialogButtonBox QPushButton:default:hover {{
        color: {colors["hover_text"]};
        background: {colors["hover"]};
    }}
    QGroupBox {{
        color: {colors["text"]};
        background: {colors["background"]};
        border: 1px solid {colors["border"]};
        border-radius: {corner_radius}px;
        margin-top: {body_font_size}px;
        padding: {vertical_padding * 2}px;
        font-weight: 600;
    }}
    QGroupBox::title {{ subcontrol-origin: margin; left: {horizontal_padding}px; padding: 0 6px; }}
    QMessageBox {{
        color: {colors["text"]};
        background: {colors["surface"]};
        min-width: 480px;
    }}
    QMessageBox QLabel {{ color: {colors["text"]}; min-width: 280px; }}
    QMessageBox QPushButton {{ min-width: 88px; }}
    QPushButton {{
        color: {colors["text"]};
        background: {colors["surface"]};
        border: 1px solid {colors["border"]};
        border-radius: {corner_radius}px;
        padding: {vertical_padding}px {horizontal_padding}px;
        margin: {common_margin}px;
        min-height: {button_minimum_height}px;
    }}
    QPushButton:hover {{
        color: {colors["hover_text"]};
        background: {colors["hover"]};
        border-color: {colors["accent"]};
        font-weight: {hover_weight};
        font-style: {hover_italic};
    }}
    QPushButton[primary="true"] {{
        color: {colors["accent_text"]};
        background: {colors["accent"]};
        border: 0;
        font-weight: 600;
    }}
    QPushButton[primary="true"]:hover {{
        background: {colors["hover"]};
        color: {colors["hover_text"]};
        border: 1px solid {colors["accent"]};
        font-weight: {hover_weight};
        font-style: {hover_italic};
    }}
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
        padding: 4px {horizontal_padding}px;
        min-height: {sidebar_item_height}px;
        margin: 0px;
    }}
    QPushButton#sidebarNav:hover {{
        color: {colors["hover_text"]};
        background: {colors["hover"]};
        font-weight: {hover_weight};
        font-style: {hover_italic};
    }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QAbstractSpinBox {{
        color: {colors["text"]};
        background: {colors["surface"]};
        border: 1px solid {colors["border"]};
        border-radius: {corner_radius}px;
        padding: {input_padding}px;
        margin: {common_margin}px;
        min-height: {minimum_height}px;
        selection-background-color: {colors["accent"]};
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus,
    QAbstractSpinBox:focus {{ border: 1px solid {colors["accent"]}; }}
    QTableWidget, QTableView {{
        color: {colors["text"]};
        background: {colors["surface"]};
        alternate-background-color: {colors["background"]};
        border: 0;
        border-left: 1px solid {colors["border"]};
        border-right: 1px solid {colors["border"]};
        border-bottom: 1px solid {colors["border"]};
        border-radius: {corner_radius}px;
        outline: none;
        selection-background-color: {colors["accent"]};
        selection-color: {colors["accent_text"]};
    }}
    QTableWidget::item {{
        min-height: {max(20, table_row_height - vertical_padding * 2)}px;
        padding: {vertical_padding}px {horizontal_padding}px;
        border-radius: 0px;
        border-bottom: 1px solid {colors["border"]};
    }}
    QTableWidget::item:selected, QTableView::item:selected {{
        color: {colors["accent_text"]};
        background: {colors["accent"]};
        border: 0px;
        border-radius: 0px;
    }}
    QTableWidget::item:selected:!active, QTableView::item:selected:!active {{
        color: {colors["accent_text"]};
        background: {colors["accent"]};
    }}
    QTableWidget::item:focus, QTableView::item:focus {{
        border: 0px;
        border-radius: 0px;
        outline: none;
    }}
    QHeaderView::section {{
        color: {colors["text"]};
        background: {colors["background"]};
        border: 0;
        border-top: 1px solid {colors["border"]};
        border-right: 1px solid {colors["border"]};
        border-bottom: 1px solid {colors["border"]};
        padding: {vertical_padding}px {horizontal_padding}px;
        font-weight: 600;
    }}
    QTableCornerButton::section {{
        background: {colors["background"]};
        border: 0;
        border-top: 1px solid {colors["border"]};
        border-right: 1px solid {colors["border"]};
        border-bottom: 1px solid {colors["border"]};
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
    QCheckBox {{ color: {colors["text"]}; spacing: {common_spacing}px; margin: {common_margin}px; }}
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
        margin-right: {common_spacing}px;
        font-size: {body_font_size}px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{ color: {colors["accent"]}; border-bottom-color: {colors["accent"]}; }}
    QTabBar::tab:hover:!selected {{ color: {colors["text"]}; background: {colors["background"]}; }}
    """
