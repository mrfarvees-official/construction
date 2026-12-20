"""Sign-up, sign-in, and dashboard windows."""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from src.services.audit_log_service import AuditLoggingError
from src.services.auth_service import (
    AuthenticatedUser,
    AuthenticationError,
    AuthenticationService,
)

logger = logging.getLogger(__name__)


class AuthWindow(QMainWindow):
    """Simple account flow that opens the dashboard after a successful login."""

    def __init__(self, authentication_service: AuthenticationService) -> None:
        super().__init__()
        self.authentication_service = authentication_service
        self.setWindowTitle("Construction")
        self.resize(480, 420)

        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self._create_login_page()
        self._create_signup_page()
        self._create_dashboard_page()
        self.pages.setCurrentWidget(self.login_page)

    def _create_login_page(self) -> None:
        self.login_page = QWidget()
        layout = QVBoxLayout(self.login_page)
        title = QLabel("Sign in")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        form = QFormLayout()
        self.login_email = QLineEdit()
        self.login_email.setPlaceholderText("name@example.com")
        self.login_password = QLineEdit()
        self.login_password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Email", self.login_email)
        form.addRow("Password", self.login_password)
        layout.addLayout(form)

        self.login_message = QLabel()
        self.login_message.setWordWrap(True)
        layout.addWidget(self.login_message)

        login_button = QPushButton("Sign in")
        login_button.clicked.connect(self._login)
        layout.addWidget(login_button)
        signup_button = QPushButton("Create an account")
        signup_button.clicked.connect(self._show_signup)
        layout.addWidget(signup_button)
        self.pages.addWidget(self.login_page)

    def _create_signup_page(self) -> None:
        self.signup_page = QWidget()
        layout = QVBoxLayout(self.signup_page)
        title = QLabel("Create an account")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        form = QFormLayout()
        self.signup_name = QLineEdit()
        self.signup_email = QLineEdit()
        self.signup_email.setPlaceholderText("name@example.com")
        self.signup_password = QLineEdit()
        self.signup_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.signup_password.setMaxLength(1024)
        self.signup_confirmation = QLineEdit()
        self.signup_confirmation.setEchoMode(QLineEdit.EchoMode.Password)
        self.signup_confirmation.setMaxLength(1024)
        form.addRow("Full name", self.signup_name)
        form.addRow("Email", self.signup_email)
        form.addRow("Password", self.signup_password)
        form.addRow("Confirm password", self.signup_confirmation)
        layout.addLayout(form)

        self.signup_message = QLabel("Use a password with at least 12 characters.")
        self.signup_message.setWordWrap(True)
        layout.addWidget(self.signup_message)

        signup_button = QPushButton("Create account")
        signup_button.clicked.connect(self._register)
        layout.addWidget(signup_button)
        login_button = QPushButton("Back to sign in")
        login_button.clicked.connect(self._show_login)
        layout.addWidget(login_button)
        self.pages.addWidget(self.signup_page)

    def _create_dashboard_page(self) -> None:
        self.dashboard_page = QWidget()
        layout = QVBoxLayout(self.dashboard_page)
        self.dashboard_welcome = QLabel()
        self.dashboard_welcome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.dashboard_welcome)

        message = QLabel("You are signed in to Construction.")
        message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(message)

        logout_button = QPushButton("Sign out")
        logout_button.clicked.connect(self._show_login)
        layout.addWidget(logout_button)
        self.pages.addWidget(self.dashboard_page)

    def _login(self) -> None:
        try:
            user = self.authentication_service.login(
                self.login_email.text(),
                self.login_password.text(),
            )
        except AuthenticationError as exc:
            self.login_message.setText(str(exc))
        except AuditLoggingError as exc:
            self.login_message.setText(str(exc))
        except SQLAlchemyError:
            logger.exception("Could not complete sign-in against the business database.")
            self.login_message.setText("Sign-in failed because the user database is unavailable.")
        else:
            self.login_password.clear()
            self._show_dashboard(user)

    def _register(self) -> None:
        if self.signup_password.text() != self.signup_confirmation.text():
            self.signup_message.setText("The passwords do not match.")
            return

        try:
            user = self.authentication_service.register(
                self.signup_email.text(),
                self.signup_name.text(),
                self.signup_password.text(),
            )
        except AuthenticationError as exc:
            self.signup_message.setText(str(exc))
        except AuditLoggingError as exc:
            self.signup_message.setText(str(exc))
        except SQLAlchemyError:
            logger.exception("Could not create an account in the business database.")
            self.signup_message.setText(
                "Account creation failed because the user database is unavailable."
            )
        else:
            self.login_email.setText(user.email)
            self.login_password.clear()
            self.signup_name.clear()
            self.signup_email.clear()
            self.signup_password.clear()
            self.signup_confirmation.clear()
            self.login_message.setText("Account created. Sign in to continue.")
            self.pages.setCurrentWidget(self.login_page)

    def _show_signup(self) -> None:
        self.signup_message.setText("Use a password with at least 12 characters.")
        self.pages.setCurrentWidget(self.signup_page)

    def _show_login(self) -> None:
        self.login_message.clear()
        self.pages.setCurrentWidget(self.login_page)

    def _show_dashboard(self, user: AuthenticatedUser) -> None:
        self.dashboard_welcome.setText(f"Welcome, {user.full_name}")
        self.pages.setCurrentWidget(self.dashboard_page)
