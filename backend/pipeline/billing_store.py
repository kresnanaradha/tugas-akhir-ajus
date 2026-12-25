import uuid
from datetime import datetime, timedelta

from .db import execute, fetch_all, fetch_one, fetch_value, register_schema

_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS subscriptions (
    id TEXT PRIMARY KEY,
    plan TEXT NOT NULL,
    status TEXT NOT NULL,
    xendit_session_id TEXT,
    xendit_plan_id TEXT,
    current_period_end TIMESTAMP,
    updated_at TIMESTAMP NOT NULL
);
-- "Turunkan ke Free" menghentikan tagihan berikutnya langsung tapi paket berbayar tetap sampai current_period_end
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE;

-- checkout yang belum dibayar disimpan terpisah, supaya paket yang sedang aktif tidak tertimpa sebelum paket baru lunas
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS pending_plan TEXT;
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS pending_session_id TEXT;
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS pending_plan_id TEXT;

-- paket yang mulai berlaku setelah current_period_end (pindah dari Team tanpa membuang masa yang sudah dibayar)
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS next_plan TEXT;

-- riwayat tagihan siklus (webhook recurring.cycle.*), satu baris per kejadian. xendit_ref UNIQUE supaya webhook yang
-- terkirim dua kali tidak tercatat dua kali. user_id SET NULL (db.py): catatan uang tidak ikut hilang
CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    user_id TEXT,
    plan TEXT NOT NULL,
    amount INTEGER NOT NULL,
    status TEXT NOT NULL,
    xendit_ref TEXT NOT NULL UNIQUE,
    created_at TIMESTAMP NOT NULL
);
CREATE INDEX IF NOT EXISTS transactions_user_idx ON transactions (user_id, created_at DESC);
"""
register_schema(_TABLE_SQL)

PLAN_LIMITS = {
    "free": {"meetings_per_month": 5, "max_duration_minutes": 180, "minutes_per_week": 60},
    "pro": {"meetings_per_month": None, "max_duration_minutes": None, "minutes_per_week": None},
    "team": {"meetings_per_month": None, "max_duration_minutes": None, "minutes_per_week": None},
}

PLAN_PRICES = {"pro": 99_000, "team": 299_000}

PAST_DUE_GRACE_DAYS = 7
SILENT_DAYS = 14


def count_active_by_plan() -> dict:
    rows = fetch_all(
        """
        SELECT plan, COUNT(*) AS n FROM subscriptions
        WHERE status = 'active' AND (NOT cancel_at_period_end OR current_period_end > %s)
          AND (current_period_end IS NULL OR current_period_end > %s)
        GROUP BY plan
        """,
        (datetime.now(), datetime.now() - timedelta(days=SILENT_DAYS)),
    )
    return {row["plan"]: row["n"] for row in rows}


def _apply_effective_state(row: dict) -> None:
    period_end = row.get("current_period_end")
    if row.get("next_plan") and period_end and period_end < datetime.now():
        row["plan"] = row["next_plan"]
    if row["cancel_at_period_end"] and period_end and period_end < datetime.now():
        row["plan"] = "free"
        row["status"] = "canceled"
    if row["status"] == "past_due" and period_end and period_end + timedelta(days=PAST_DUE_GRACE_DAYS) < datetime.now():
        row["plan"] = "free"
    if row["status"] == "active" and period_end and period_end + timedelta(days=SILENT_DAYS) < datetime.now():
        row["plan"] = "free"
    if row["status"] == "pending":
        row["plan"] = "free"


def get_subscription(account_id: str) -> dict:
    row = fetch_one("SELECT * FROM subscriptions WHERE id = %s", (account_id,))
    if row is None:
        return {"id": account_id, "plan": "free", "status": "active", "current_period_end": None, "cancel_at_period_end": False}
    _apply_effective_state(row)
    period_end = row.get("current_period_end")
    if period_end:
        row["current_period_end"] = period_end.strftime("%Y-%m-%dT%H:%M:%S")
    return row


def team_plans(user_id: str | None = None) -> dict[str, str]:
    rows = fetch_all(
        """
        SELECT u.id AS user_id, s.plan, s.status, s.cancel_at_period_end, s.current_period_end, s.next_plan
        FROM users u JOIN teams t ON t.id = u.team_id JOIN subscriptions s ON s.id = t.owner_id
        WHERE %s::text IS NULL OR u.id = %s
        """,
        (user_id, user_id),
    )
    out = {}
    for r in rows:
        _apply_effective_state(r)
        if r["plan"] == "team":
            out[r["user_id"]] = "team"
    return out


def effective_plan(user_id: str) -> tuple[str, bool]:
    own = get_subscription(user_id)["plan"]
    if own != "free":
        return own, False
    return ("team", True) if user_id in team_plans(user_id) else ("free", False)


def plans_by_user() -> dict[str, str]:
    rows = fetch_all("SELECT id, plan, status, cancel_at_period_end, current_period_end, next_plan FROM subscriptions")
    for r in rows:
        _apply_effective_state(r)
    return {r["id"]: r["plan"] for r in rows}


def paid_team_until(account_id: str) -> datetime | None:
    return fetch_value(
        "SELECT current_period_end FROM subscriptions WHERE id = %s AND plan = 'team' AND status <> 'past_due' AND current_period_end > %s",
        (account_id, datetime.now()),
    )


def start_checkout(plan: str, session_id: str, account_id: str, plan_id: str | None = None) -> None:
    execute(
        """
        INSERT INTO subscriptions (id, plan, status, pending_plan, pending_session_id, pending_plan_id, updated_at)
        VALUES (%s, 'free', 'pending', %s, %s, %s, %s)
        ON CONFLICT (id) DO UPDATE SET
            pending_plan = EXCLUDED.pending_plan, pending_session_id = EXCLUDED.pending_session_id,
            pending_plan_id = EXCLUDED.pending_plan_id, updated_at = EXCLUDED.updated_at
        """,
        (account_id, plan, session_id, plan_id, datetime.now()),
    )


def clear_pending(account_id: str) -> None:
    execute("DELETE FROM subscriptions WHERE id = %s AND status = 'pending'", (account_id,))
    execute(
        "UPDATE subscriptions SET pending_plan = NULL, pending_session_id = NULL, pending_plan_id = NULL WHERE id = %s",
        (account_id,),
    )


def activate_subscription(session_id: str, plan_id: str | None = None, period_days: int = 30) -> tuple[str | None, str | None]:
    row = fetch_one(
        """
        UPDATE subscriptions s SET
            plan = CASE WHEN lama.tunda THEN s.plan ELSE s.pending_plan END,
            next_plan = CASE WHEN lama.tunda THEN s.pending_plan END,
            current_period_end = CASE WHEN lama.tunda THEN s.current_period_end ELSE %s END,
            status = 'active', xendit_session_id = s.pending_session_id,
            xendit_plan_id = COALESCE(%s, s.pending_plan_id), cancel_at_period_end = FALSE,
            pending_plan = NULL, pending_session_id = NULL, pending_plan_id = NULL, updated_at = %s
        FROM (
            SELECT id, xendit_plan_id,
                   COALESCE(plan = 'team' AND status <> 'past_due' AND current_period_end > %s, FALSE) AS tunda
            FROM subscriptions WHERE pending_session_id = %s FOR UPDATE
        ) lama
        WHERE s.id = lama.id
        RETURNING s.id, lama.xendit_plan_id AS old_plan_id
        """,
        (datetime.now() + timedelta(days=period_days), plan_id, datetime.now(), datetime.now(), session_id),
    )
    return (row["id"], row["old_plan_id"]) if row else (None, None)


def extend_subscription(plan_id: str, period_days: int = 30) -> None:
    execute(
        "UPDATE subscriptions SET status = 'active', plan = COALESCE(next_plan, plan), next_plan = NULL, "
        "current_period_end = %s, updated_at = %s WHERE xendit_plan_id = %s",
        (datetime.now() + timedelta(days=period_days), datetime.now(), plan_id),
    )


def mark_past_due(plan_id: str) -> dict | None:
    return fetch_one(
        "UPDATE subscriptions SET status = 'past_due', updated_at = %s WHERE xendit_plan_id = %s AND status <> 'past_due' "
        "RETURNING id, COALESCE(next_plan, plan) AS plan",
        (datetime.now(), plan_id),
    )


def _insert_transaction(user_id: str, plan: str, status: str, ref: str, amount: int) -> None:
    execute(
        """
        INSERT INTO transactions (id, user_id, plan, amount, status, xendit_ref, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (xendit_ref) DO NOTHING
        """,
        (uuid.uuid4().hex, user_id, plan, amount, status, ref, datetime.now()),
    )


def record_transaction(plan_id: str, status: str, ref: str, amount: int | None = None) -> None:
    try:
        sub = fetch_one("SELECT id, COALESCE(next_plan, plan) AS plan FROM subscriptions WHERE xendit_plan_id = %s", (plan_id,))
        if sub:
            _insert_transaction(sub["id"], sub["plan"], status, ref, int(float(amount or PLAN_PRICES.get(sub["plan"], 0))))
    except Exception as e:
        print(f"[billing] transaksi tidak tercatat: {e}")


def record_activation(user_id: str, ref: str, amount: int | None = None) -> None:
    try:
        plan = fetch_value("SELECT COALESCE(next_plan, plan) FROM subscriptions WHERE id = %s", (user_id,))
        if plan:
            _insert_transaction(user_id, plan, "paid", ref, int(float(amount or 0)))
    except Exception as e:
        print(f"[billing] transaksi tidak tercatat: {e}")


def list_transactions(user_id: str, limit: int = 50) -> list[dict]:
    return fetch_all(
        "SELECT plan, amount, status, created_at FROM transactions WHERE user_id = %s ORDER BY created_at DESC LIMIT %s",
        (user_id, limit),
    )


def recurring_plan_id(account_id: str) -> str | None:
    return fetch_value("SELECT xendit_plan_id FROM subscriptions WHERE id = %s", (account_id,))


def cancel_subscription(account_id: str) -> None:
    execute("UPDATE subscriptions SET cancel_at_period_end = TRUE, updated_at = %s WHERE id = %s", (datetime.now(), account_id))
