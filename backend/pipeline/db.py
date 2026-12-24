import contextlib
import contextvars
import os
import threading
import time

import psycopg2
import psycopg2.extras

_conn = None
_lock = threading.Lock()
_schemas: list[str] = []
_schemas_applied = False

_KEEPALIVE_S = 90
_keepalive_started = False


def _keepalive_loop() -> None:
    def _ping(conn):
        with conn.cursor() as cur:
            cur.execute("SELECT 1")

    while True:
        time.sleep(_KEEPALIVE_S)
        try:
            with_conn(_ping)
            if _app_conn is not None:
                _query_as_user("keepalive", "SELECT 1", None, lambda cur: None)
        except Exception as e:
            print(f"[db] keepalive gagal: {e}")


def register_schema(sql: str) -> None:
    _schemas.append(sql)


_INTEGRITY_SQL = """
DO $$
DECLARE
    fk record;
    t text;
BEGIN
    FOR fk IN
        SELECT * FROM (VALUES
            ('fk_meetings_user',      'meetings',        'user_id',    'users',    'id', 'NO ACTION'),
            ('fk_subscriptions_user', 'subscriptions',   'id',         'users',    'id', 'CASCADE'),
            ('fk_users_team',         'users',           'team_id',    'teams',    'id', 'SET NULL'),
            ('fk_teams_owner',        'teams',           'owner_id',   'users',    'id', 'NO ACTION'),
            ('fk_invites_team',       'team_invites',    'team_id',    'teams',    'id', 'CASCADE'),
            ('fk_invites_creator',    'team_invites',    'created_by', 'users',    'id', 'NO ACTION'),
            ('fk_api_usage_meeting',  'api_usage',       'meeting_id', 'meetings', 'id', 'SET NULL'),
            ('fk_replicate_meeting',  'replicate_usage', 'meeting_id', 'meetings', 'id', 'SET NULL'),
            ('fk_transactions_user',  'transactions',    'user_id',    'users',    'id', 'SET NULL')
        ) AS v(name, tbl, col, ref_tbl, ref_col, on_delete)
    LOOP
        IF to_regclass('public.' || fk.tbl) IS NOT NULL
           AND to_regclass('public.' || fk.ref_tbl) IS NOT NULL
           AND NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = fk.name) THEN
            BEGIN
                EXECUTE format(
                    'ALTER TABLE %I ADD CONSTRAINT %I FOREIGN KEY (%I) REFERENCES %I (%I) ON DELETE %s NOT VALID',
                    fk.tbl, fk.name, fk.col, fk.ref_tbl, fk.ref_col, fk.on_delete);
            EXCEPTION WHEN OTHERS THEN
                RAISE WARNING 'FK % dilewati: %', fk.name, SQLERRM;
            END;
        END IF;
    END LOOP;
    FOREACH t IN ARRAY ARRAY['users', 'meetings', 'subscriptions',
                             'teams', 'team_invites', 'api_usage', 'replicate_usage', 'transactions']
    LOOP
        IF to_regclass('public.' || t) IS NOT NULL
           AND NOT (SELECT relrowsecurity FROM pg_class WHERE oid = to_regclass('public.' || t)) THEN
            EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        END IF;
    END LOOP;
END $$;
"""


def _apply_schemas(conn) -> None:
    global _schemas_applied
    if _schemas_applied:
        return
    with conn.cursor() as cur:
        for sql in _schemas:
            cur.execute(sql)
        try:
            cur.execute(_INTEGRITY_SQL)
        except Exception as e:
            print(f"[db] FK/RLS tidak terpasang: {e}")
    _schemas_applied = True


_user: contextvars.ContextVar = contextvars.ContextVar("db_user", default=None)
_app_conn = None
_app_lock = threading.Lock()


def set_user(user_id: str | None):
    return _user.set(user_id)


def reset_user(token) -> None:
    _user.reset(token)


@contextlib.contextmanager
def system():
    token = _user.set(None)
    try:
        yield
    finally:
        _user.reset(token)


def _connect_app():
    conn = psycopg2.connect(os.environ["DATABASE_URL_APP"])
    with conn.cursor() as cur:
        cur.execute("SELECT rolbypassrls OR rolsuper FROM pg_roles WHERE rolname = current_user")
        if cur.fetchone()[0]:
            print("[db] PERINGATAN: DATABASE_URL_APP memakai peran yang melewati RLS, kebijakan tidak berlaku")
    conn.commit()
    return conn


def _query_as_user(user_id: str, sql: str, params, fetch):
    global _app_conn
    if not _schemas_applied:
        with_conn(lambda conn: None)
    with _app_lock:
        for attempt in (1, 2):
            try:
                if _app_conn is None or _app_conn.closed:
                    _app_conn = _connect_app()
                with _app_conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    prefix = cur.mogrify("SELECT set_config('app.user_id', %s, true); ", (user_id,)).decode()
                    cur.execute((prefix.replace("%", "%%") if params is not None else prefix) + sql, params)
                    result = fetch(cur)
                _app_conn.commit()
                return result
            except (psycopg2.OperationalError, psycopg2.InterfaceError):
                try:
                    _app_conn.close()
                except Exception:
                    pass
                _app_conn = None
                if attempt == 2:
                    raise
            except Exception:
                if _app_conn is not None:
                    _app_conn.rollback()
                raise


def _query(sql: str, params, fetch):
    user_id = _user.get()
    if user_id and os.getenv("DATABASE_URL_APP"):
        return _query_as_user(user_id, sql, params, fetch)

    def _do(conn):
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            return fetch(cur)

    return with_conn(_do)


def execute(sql: str, params=None) -> None:
    _query(sql, params, lambda cur: None)


def fetch_one(sql: str, params=None) -> dict | None:
    return _query(sql, params, lambda cur: dict(row) if (row := cur.fetchone()) else None)


def fetch_all(sql: str, params=None) -> list[dict]:
    return _query(sql, params, lambda cur: [dict(r) for r in cur.fetchall()])


def fetch_value(sql: str, params=None):
    row = fetch_one(sql, params)
    return next(iter(row.values())) if row else None


def with_conn(fn):
    global _conn, _schemas_applied, _keepalive_started
    with _lock:
        if _conn is None:
            _conn = psycopg2.connect(os.environ["DATABASE_URL"])
            _conn.autocommit = True
            _apply_schemas(_conn)
            if not _keepalive_started:
                _keepalive_started = True
                threading.Thread(target=_keepalive_loop, daemon=True, name="db-keepalive").start()
        try:
            return fn(_conn)
        except psycopg2.OperationalError:
            _conn = psycopg2.connect(os.environ["DATABASE_URL"])
            _conn.autocommit = True
            _schemas_applied = False
            _apply_schemas(_conn)
            return fn(_conn)
