from contextlib import contextmanager

from django.db import connection


@contextmanager
def maintenance_lock():
    """Serialise imports across processes without a transaction around network I/O."""
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_try_advisory_lock(104001)')
        acquired = cursor.fetchone()[0]
        try:
            yield acquired
        finally:
            if acquired:
                cursor.execute('SELECT pg_advisory_unlock(104001)')
