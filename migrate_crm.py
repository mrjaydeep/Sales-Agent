"""Copy a stopped SQLite CRM into a dedicated empty PostgreSQL database."""
import argparse
import getpass
import os
import sqlite3
from contextlib import closing
from pathlib import Path

TABLES = ('leads','drafts','events','content','research','suppress','meta')


def migrate(source, target):
    from psycopg import sql
    counts = {}
    with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)) as local:
        local.execute('BEGIN')
        target.execute('LOCK TABLE '+','.join(TABLES)+' IN ACCESS EXCLUSIVE MODE')
        for table in TABLES:
            if target.execute('SELECT 1 FROM '+table+' LIMIT 1').fetchone():
                raise ValueError('Destination must be empty. No records copied.')
        for table in TABLES:
            cursor = local.execute('SELECT * FROM '+table)
            names = [column[0] for column in cursor.description]
            insert = sql.SQL('INSERT INTO {} ({}) VALUES ({})').format(
                sql.Identifier(table),sql.SQL(',').join(map(sql.Identifier,names)),
                sql.SQL(',').join(sql.Placeholder() for _ in names))
            rows = cursor.fetchall()
            if rows:
                with target.cursor() as out:
                    out.executemany(insert,rows)
            if 'id' in names:
                target.execute("SELECT setval(pg_get_serial_sequence('"+table+"','id'),"
                               "coalesce(max(id),1),max(id) IS NOT NULL) FROM "+table)
            count = target.execute('SELECT count(*) AS n FROM '+table).fetchone()['n']
            if count != len(rows):
                raise ValueError('Count mismatch for '+table)
            counts[table] = count
    return counts


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path,nargs='?',default=Path('growth.db'))
    args=parser.parse_args()
    if not args.source.is_file():
        parser.error('SQLite file missing')
    url=getpass.getpass('Destination PostgreSQL URL (hidden): ').strip()
    if not url.startswith(('postgres://','postgresql://')):
        parser.error('Expected a PostgreSQL connection string')
    os.environ['DATABASE_URL']=url
    import app
    with app.db() as connection:
        counts=migrate(args.source,connection.raw)
    print('Committed and verified row counts:',counts)
