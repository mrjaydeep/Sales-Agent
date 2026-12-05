"""PostgreSQL connection for the shared CRM SQL used by the SQLite desktop app."""
import sqlite3
from contextlib import contextmanager

class Connection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, args=()):
        # All application queries use positional placeholders and no literal question marks.
        if sql == 'BEGIN IMMEDIATE':
            # Serialize delivery reservations across serverless instances.
            sql = 'LOCK TABLE drafts, leads, suppress IN SHARE ROW EXCLUSIVE MODE'
        args = tuple(int(v) if isinstance(v,bool) else v for v in args)
        return self.raw.execute(sql.replace('?', '%s'), args)

    def executescript(self, schema):
        self.raw.execute('SELECT pg_advisory_xact_lock(711308)')
        for statement in schema.split(';'):
            if statement.strip():
                self.raw.execute(statement.replace('(id INTEGER PRIMARY KEY',
                                                   '(id SERIAL PRIMARY KEY'))

@contextmanager
def connect(url):
    import psycopg
    from psycopg.rows import dict_row
    try:
        with psycopg.connect(url, row_factory=dict_row, prepare_threshold=None,
                             connect_timeout=10) as raw:
            yield Connection(raw)
    except psycopg.IntegrityError as exc:
        raise sqlite3.IntegrityError('Conflicting CRM record') from exc
