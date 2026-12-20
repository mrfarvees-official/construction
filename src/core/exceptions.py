
class ApplicationError(Exception):
    """Base exception for application-level errors."""


class ConfigurationError(ApplicationError):
    """Invalid or missing application configuration."""


class DatabaseInitializationError(ApplicationError):
    """Could not initialize the local configuration database."""


class ConfigurationNotFoundError(ApplicationError):
    """Requested configuration record does not exist."""
