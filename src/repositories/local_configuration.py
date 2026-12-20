
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.infrastructure.database.local.models import (
    AppSetting,
    ClientConfig,
    ConnectionProfile,
    HostConfig,
    OperatingConfig,
)


class LocalConfigurationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_setting(self, key: str) -> AppSetting | None:
        statement = select(AppSetting).where(AppSetting.key == key)
        return self.session.scalar(statement)

    def set_setting(
        self,
        key: str,
        value: object,
        description: str | None = None,
    ) -> AppSetting:
        setting = self.get_setting(key)

        if setting is None:
            setting = AppSetting(
                key=key,
                value=value,
                description=description,
            )
            self.session.add(setting)
        else:
            setting.value = value
            if description is not None:
                setting.description = description

        self.session.flush()
        return setting

    def backfill_settings(
        self,
        settings: dict[str, tuple[object, str | None]],
    ) -> int:
        """Insert missing application settings and update only changed values.

        Existing values omitted from ``settings`` are left untouched. Returns
        the number of rows inserted or changed.
        """
        changed = 0
        for key, (value, description) in settings.items():
            setting = self.get_setting(key)
            if setting is None:
                self.session.add(
                    AppSetting(key=key, value=value, description=description)
                )
                changed += 1
                continue

            if setting.value != value or (
                description is not None and setting.description != description
            ):
                setting.value = value
                if description is not None:
                    setting.description = description
                changed += 1

        if changed:
            self.session.flush()
        return changed

    def get_operating_config(self) -> OperatingConfig | None:
        statement = select(OperatingConfig).limit(1)
        return self.session.scalar(statement)

    def save_operating_config(
        self,
        mode: str,
        configured: bool,
        active_profile_id: int | None = None,
    ) -> OperatingConfig:
        config = self.get_operating_config()

        if config is None:
            config = OperatingConfig()
            self.session.add(config)

        config.mode = mode
        config.configured = configured
        config.active_profile_id = active_profile_id

        self.session.flush()
        return config

    def list_profiles(self) -> list[ConnectionProfile]:
        statement = (
            select(ConnectionProfile)
            .where(ConnectionProfile.enabled.is_(True))
            .order_by(ConnectionProfile.name)
        )
        return list(self.session.scalars(statement).all())

    def get_profile(self, profile_id: int) -> ConnectionProfile | None:
        return self.session.get(ConnectionProfile, profile_id)

    def save_profile(
        self,
        profile: ConnectionProfile,
    ) -> ConnectionProfile:
        self.session.add(profile)
        self.session.flush()
        return profile

    def delete_profile(self, profile_id: int) -> bool:
        profile = self.get_profile(profile_id)

        if profile is None:
            return False

        self.session.delete(profile)
        self.session.flush()
        return True

    def get_host_config(self) -> HostConfig | None:
        statement = select(HostConfig).limit(1)
        return self.session.scalar(statement)

    def save_host_config(self, config: HostConfig) -> HostConfig:
        self.session.add(config)
        self.session.flush()
        return config

    def get_client_config(self) -> ClientConfig | None:
        statement = select(ClientConfig).limit(1)
        return self.session.scalar(statement)

    def save_client_config(self, config: ClientConfig) -> ClientConfig:
        self.session.add(config)
        self.session.flush()
        return config
