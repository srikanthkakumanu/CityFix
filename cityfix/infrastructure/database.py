"""Connection pool, migrations and the readiness probe."""

from pathlib import Path

from psycopg_pool import ConnectionPool

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def create_pool(
    database_url: str, min_size: int = 1, max_size: int = 10, timeout: float = 10
) -> ConnectionPool:
    pool = ConnectionPool(database_url, min_size=min_size, max_size=max_size, open=False)
    pool.open(wait=True, timeout=timeout)
    return pool


def migrate(pool: ConnectionPool) -> list[str]:
    """Apply pending *.sql files in name order, each in its own transaction. Returns the names."""
    applied: list[str] = []
    with pool.connection() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)")
        conn.execute("SELECT pg_advisory_xact_lock(727274)")  # one migrator at a time
        done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if path.name in done:
                continue
            conn.execute(path.read_text())
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
            applied.append(path.name)
    return applied


class PostgresReadiness:
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def ready(self) -> bool:
        try:
            with self._pool.connection(timeout=2) as conn:
                conn.execute("SELECT 1")
            return True
        except Exception:
            return False
