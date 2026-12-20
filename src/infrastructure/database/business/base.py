"""Declarative base for business data models across supported SQL dialects."""

from sqlalchemy.orm import DeclarativeBase


class BusinessBase(DeclarativeBase):
    """Base for schema objects migrated in the business database."""
