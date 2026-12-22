"""Company profile editor opened from the administrator profile menu."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.services.auth_service import AuthenticatedUser
from src.services.company_profile_service import CompanyProfileService
from src.ui.shared.searchable_combo_box import SearchableComboBox

_INDUSTRIES = (
    "Construction",
    "Civil engineering",
    "General contracting",
    "Specialty contracting",
    "Architecture and design",
    "Engineering services",
    "Real estate development",
    "Infrastructure",
    "Other",
)


class CompanyProfileDialog(QDialog):
    def __init__(self, actor: AuthenticatedUser, service: CompanyProfileService, parent=None):
        super().__init__(parent)
        self.actor = actor
        self.service = service
        self.setWindowTitle("Company information")
        self.setMinimumSize(680, 520)
        self.resize(820, 700)
        layout = QVBoxLayout(self)
        intro = QLabel("Company identity, registration, contact, and business address")
        intro.setObjectName("mutedText")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.content = QWidget()
        self.form = QFormLayout(self.content)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.form.setHorizontalSpacing(18)
        self.form.setVerticalSpacing(12)
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll, 1)

        self.fields: dict[str, QLineEdit] = {}
        self._add_line("company_name", "Company name")
        self._add_line("legal_name", "Registered legal name")
        self._add_line("registration_number", "Company registration number")
        self._add_line("tax_identifier", "Tax identification number")
        self.industry = SearchableComboBox()
        self.industry.addItems(_INDUSTRIES)
        self.form.addRow("Industry", self.industry)
        self._add_line("contact_email", "Company contact email")
        self._add_line("phone", "Main phone")
        self._add_line("website", "Website")
        self._add_line("address_line_1", "Street address")
        self._add_line("address_line_2", "Address line 2")
        self._add_line("city", "City")
        self._add_line("region", "State / province / region")
        self._add_line("postal_code", "Postal code")
        self._add_line("country", "Country")
        self.description = QPlainTextEdit()
        self.description.setMinimumHeight(100)
        self.description.setPlaceholderText("Brief description of the company")
        self.form.addRow("Company description", self.description)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._load()

    def _add_line(self, field: str, label: str) -> None:
        widget = QLineEdit()
        self.fields[field] = widget
        self.form.addRow(label, widget)

    def _load(self) -> None:
        try:
            profile = self.service.get(self.actor)
        except PermissionError:
            self.reject()
            return
        except Exception as exc:
            QMessageBox.warning(self, "Company information", str(exc))
            self.reject()
            return
        for field, widget in self.fields.items():
            value = profile.get(field)
            if isinstance(value, str):
                widget.setText(value)
        industry = profile.get("industry")
        if isinstance(industry, str) and industry:
            index = self.industry.findText(industry)
            if index >= 0:
                self.industry.setCurrentIndex(index)
            else:
                self.industry.setCurrentText(industry)
        description = profile.get("description")
        if isinstance(description, str):
            self.description.setPlainText(description)

    def _save(self) -> None:
        values = {field: widget.text() for field, widget in self.fields.items()}
        values["industry"] = self.industry.currentText()
        values["description"] = self.description.toPlainText()
        try:
            self.service.save(self.actor, values)
        except PermissionError:
            self.reject()
        except Exception as exc:
            QMessageBox.warning(self, "Company information", str(exc))
        else:
            self.accept()
