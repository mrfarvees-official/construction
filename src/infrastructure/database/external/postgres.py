from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine

def create_postgres_engine(
    host: str,
    port: int,
    database: str,
    username: str,
    password: str,
) -> Engine:
    """
    Create a SQLAlchemy engine for connecting to a PostgreSQL database.

    Args:
        host (str): The hostname of the PostgreSQL server.
        port (int): The port number on which the PostgreSQL server is listening.
        database (str): The name of the database to connect to.
        username (str): The username for authentication.
        password (str): The password for authentication.

    Returns:
        Engine: A SQLAlchemy Engine instance for the PostgreSQL database.
    """
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=username,
        password=password,
        host=host,
        port=port,
        database=database,
    )
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=5,
        pool_timeout=30,
        pool_recycle=1800,
    )
 