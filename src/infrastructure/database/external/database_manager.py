from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker, Session

from src.infrastructure.database.external.postgres import create_postgres_engine

class DatabaseManager:
    """
    Database Manager class manages connection with postgres
    """
    
    def __init__(self):
        self.engine: Engine | None = None
        self.session_factory = None
        
    def connect(self, **config):
        self.disconnect()
        
        self.engine = create_postgres_engine(**config)
        
        self.session_factory = sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )
        
    def session(self) -> Session:
        if self.session_factory is None:
            raise RuntimeError("Database is not connected")
        
        return self.session_factory()
    
    def disconnect(self):
        if self.engine:
            self.engine.dispose()
        
        self.engine = None
        self.session_factory = None