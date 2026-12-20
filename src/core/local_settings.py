"""Default local settings, backfilled into SQLite at application startup.

Edit this mapping to add or change starter values. Existing user-configured
values are preserved; descriptions are refreshed when they change.
"""

LOCAL_SETTINGS: dict[str, tuple[object, str | None]] = {
    "ui.theme": ("system", "Application color theme"),
    "ui.font.family": ("Segoe UI", "Application font family"),
    "ui.font.size": (10, "Application font size in points"),
    "ui.colors.accent": ("#175CD3", "Application accent color"),
    "ui.colors.background": ("#F7F9FC", "Application page background color"),
    "ui.colors.surface": ("#FFFFFF", "Application panel background color"),
    "ui.colors.text": ("#172B4D", "Application primary text color"),
    "ui.colors.muted_text": ("#667085", "Application secondary text color"),
    "ui.colors.border": ("#EAECF0", "Application border color"),
    "ui.language": ("en", "Application language"),
    "ui.start_maximized": (False, "Open the application maximized"),
    "ui.confirm_destructive_actions": (True, "Confirm destructive actions"),
    # Business data connection. Keep secrets in CredentialService/keyring and
    # reference them from connection profiles instead of storing passwords here.
    "database.backend": ("sqlite", "Business database provider"),
    "database.url": ("sqlite:///business.db", "Business database connection URL"),
    "database.pool_pre_ping": (True, "Check database connections before use"),
    "database.pool_recycle_seconds": (
        1800,
        "Recycle database connections after this many seconds",
    ),
    # Host service defaults.
    "host.bind_host": ("127.0.0.1", "Address used by the host API"),
    "host.port": (8765, "Port used by the host API"),
    "host.auto_start": (False, "Start the host service with the application"),
    "host.discovery_enabled": (True, "Advertise the host for network discovery"),
    "host.service_name": (
        "Construction Host",
        "Name advertised for the host service",
    ),
    # Client connection defaults.
    "client.auto_reconnect": (True, "Reconnect automatically after connection loss"),
    "client.discovery_enabled": (True, "Discover hosts on the local network"),
    "client.connection_timeout": (10, "Client connection timeout in seconds"),
    "client.reconnect_interval": (5, "Seconds between reconnection attempts"),
}
