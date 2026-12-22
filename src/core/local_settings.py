"""Default local settings, backfilled into SQLite at application startup.

Edit this mapping to add or change starter values. Existing user-configured
values are preserved; descriptions are refreshed when they change.
"""

LOCAL_SETTINGS: dict[str, tuple[object, str | None]] = {
    "ui.theme": ("system", "Application color theme"),
    "ui.font.family": ("Segoe UI", "Application font family"),
    "ui.font.size": (10, "Application font size in points"),
    "ui.font.weight": (400, "Application font weight"),
    "ui.font.italic": (False, "Use italic application text"),
    "ui.font.hover.weight": (600, "Font weight for hovered controls"),
    "ui.font.hover.italic": (False, "Use italic text on hovered controls"),
    "ui.colors.accent": ("#175CD3", "Application accent color"),
    "ui.colors.background": ("#F7F9FC", "Application page background color"),
    "ui.colors.surface": ("#FFFFFF", "Application panel background color"),
    "ui.colors.text": ("#172B4D", "Application primary text color"),
    "ui.colors.muted_text": ("#667085", "Application secondary text color"),
    "ui.colors.border.system": ("#D0D5DD", "System theme border color"),
    "ui.colors.border.light": ("#EAECF0", "Light theme border color"),
    "ui.colors.border.dark": ("#344054", "Dark theme border color"),
    "ui.colors.hover": ("#EEF2F6", "Application control hover color"),
    "ui.colors.hover_text": ("#175CD3", "Application control hover text color"),
    "ui.style.corner_radius_px": (8, "Common control and panel corner radius"),
    "ui.layout.margin_px": (1, "Common control margin"),
    "ui.layout.padding_px": (8, "Common control padding"),
    "ui.layout.spacing_px": (4, "Common spacing between shared controls"),
    "ui.layout.sidebar_spacing_px": (2, "Vertical spacing between sidebar items"),
    "ui.layout.sidebar_item_height_px": (34, "Sidebar navigation item height"),
    "ui.layout.form_row_spacing_px": (10, "Vertical spacing between form rows"),
    "ui.layout.section_spacing_px": (14, "Spacing between content sections"),
    "ui.layout.dialog_spacing_px": (12, "Spacing between popup dialog sections"),
    "ui.component.input_height_px": (38, "Minimum height for text and choice inputs"),
    "ui.component.input_padding_px": (8, "Padding inside text and choice inputs"),
    "ui.component.button_height_px": (36, "Minimum height for buttons"),
    "ui.component.table_row_height_px": (40, "Default table row height"),
    "ui.language": ("en", "Application language"),
    "ui.start_maximized": (False, "Open the application maximized"),
    "ui.confirm_destructive_actions": (True, "Confirm destructive actions"),
    # Business data connection. Keep secrets in CredentialService/keyring and
    # store only their reference here.
    "database.backend": ("sqlite", "Business database provider"),
    "database.connection_mode": ("url", "Business database connection configuration mode"),
    "database.url": ("sqlite:///business.db", "Business database connection URL"),
    "database.name": ("", "Business database name or SQLite file path"),
    "database.host": ("localhost", "Business database server host"),
    "database.port": (5432, "Business database server port"),
    "database.username": ("", "Business database username"),
    "database.password_reference": (
        "business-database",
        "Reference for the business database password in the OS credential manager",
    ),
    "database.password_configured": (False, "Whether a business database password is stored"),
    "database.access_file": ("", "Microsoft Access database file path"),
    "database.access_driver": (
        "Microsoft Access Driver (*.mdb, *.accdb)",
        "Microsoft Access ODBC driver name",
    ),
    "database.sqlserver_driver": (
        "ODBC Driver 18 for SQL Server",
        "SQL Server ODBC driver name",
    ),
    "database.pool_pre_ping": (True, "Check database connections before use"),
    "database.pool_recycle_seconds": (
        1800,
        "Recycle database connections after this many seconds",
    ),
    # Host service defaults.
    "host.bind_host": ("127.0.0.1", "Address used by the host API"),
    "host.port": (8765, "Port used by the host API"),
    "host.auto_start": (False, "Start the host service with the application"),
    "host.discovery_enabled": (False, "Advertise the host for network discovery"),
    "host.service_name": (
        "Construction Host",
        "Name advertised for the host service",
    ),
    # Client connection defaults.
    "client.auto_reconnect": (False, "Reconnect automatically after connection loss"),
    "client.discovery_enabled": (True, "Discover hosts on the local network"),
    "client.connection_timeout": (10, "Client connection timeout in seconds"),
    "client.reconnect_interval": (5, "Seconds between reconnection attempts"),
}
