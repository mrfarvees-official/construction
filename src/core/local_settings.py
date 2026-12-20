"""Default local settings, backfilled into SQLite at application startup.

Edit this mapping to add or change starter values. Existing values in the
database are changed only when the corresponding value here differs.
"""

LOCAL_SETTINGS: dict[str, tuple[object, str | None]] = {
    "ui.theme": ("system", "Application color theme"),
    "ui.language": ("en", "Application language"),
}
