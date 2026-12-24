import psycopg
from psycopg.rows import dict_row

from .config import database_password, database_url


def connect() -> psycopg.Connection:
    # Prepared statements are off so any Supabase pooler mode works.
    return psycopg.connect(
        database_url(),
        password=database_password(),
        autocommit=True,
        row_factory=dict_row,
        prepare_threshold=None,
        connect_timeout=15,
    )
