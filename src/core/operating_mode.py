from enum import StrEnum


class OperatingMode(StrEnum):
    STANDALONE = "standalone"
    HOST = "host"
    CLIENT = "client"
    CLOUD = "cloud"


class BusinessBackend(StrEnum):
    LOCAL_POSTGRES = "local_postgres"
    HOST_API = "host_api"
    CLOUD_API = "cloud_api"
