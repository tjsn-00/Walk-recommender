"""Local SQLite and server PostGIS storage for the same analysis records."""

from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3

HERE = Path(__file__).resolve().parent
DEFAULT_DB = HERE.parents[1] / "data" / "ab" / "analysis.sqlite3"
TABLES = {
    "ab_region": "id name",
    "ab_place": "region item_id name district kind lon lat x y wkt length_m area_m2 source from_node to_node",
    "ab_inventory": "region source coverage",
    "ab_tree_district": "region district valid_rows",
    "ab_tree": "region record_id x y",
    "ab_station": "region series name code lon lat location_source",
    "ab_hour": "region series name stamp pm10 pm25",
    "ab_run": "region attempted last_success message",
}


class Store:
    def __init__(self, conn, postgres):
        self.conn = conn
        self.postgres = postgres

    def sql(self, sql, args=()):
        return self.conn.execute(sql.replace("?", "%s") if self.postgres else sql, args)

    def all(self, sql, args=()):
        return [dict(row) for row in self.sql(sql, args).fetchall()]

    def one(self, sql, args=()):
        row = self.sql(sql, args).fetchone()
        return dict(row) if row is not None else None

    def many(self, sql, rows):
        with_cursor = self.conn.cursor()
        try:
            with_cursor.executemany(
                sql.replace("?", "%s") if self.postgres else sql, rows
            )
        finally:
            with_cursor.close()


@contextmanager
def connect(*, initialize=False, local_path=None):
    dsn = os.getenv("WALK_DATABASE_URL") if local_path is None else None
    if dsn:
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(dsn, row_factory=dict_row, connect_timeout=8)
    else:
        path = Path(local_path or os.getenv("WALK_ANALYSIS_DB", DEFAULT_DB)).resolve()
        if not initialize and not path.is_file():
            raise FileNotFoundError("분석 DB를 준비한 후 실행하세요.")
        if initialize:
            path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=30, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        if initialize:
            conn.execute("PRAGMA journal_mode=WAL")
    try:
        store = Store(conn, bool(dsn))
        if initialize:
            for name in ["schema.sql", "postgis.sql"] if dsn else ["schema.sql"]:
                for statement in (HERE / name).read_text(encoding="utf-8").split(";"):
                    if statement.strip():
                        conn.execute(statement)
        yield store
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
