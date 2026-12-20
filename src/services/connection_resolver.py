from enum import StrEnum

class BusinessBackend(StrEnum):
    """Enum for different business backends."""
    LOCAL_POSTGRES = "local_postgres"
    HOSTED_API = "host_api"
    CLOUD_API = "cloud_api"
    
    
class ConnectionResolver:
    """
    ConnectionResolver class is responsible for resolving the connection type
    based on the provided backend.
    """

    def resolve_connection(self,backend: BusinessBackend):
        """
        Resolve the connection type based on the provided backend.

        Args:
            backend (BusinessBackend): The backend type to resolve.

        Returns:
            str: The resolved connection type.
        """
        if backend == BusinessBackend.LOCAL_POSTGRES:
            return self.create_postgres_provider()
        
        elif backend == BusinessBackend.HOSTED_API:
            return self.create_hosted_api_provider()
        
        elif backend == BusinessBackend.CLOUD_API:
            return self.create_cloud_api_provider()
        
        else:
            raise ValueError(f"Unsupported backend: {backend}")
        
    def create_postgres_provider(self):
        pass
    
    def create_hosted_api_provider(self):
        pass
    
    def create_cloud_api_provider(self):
        pass