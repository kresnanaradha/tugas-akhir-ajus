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

# apa yang boleh tiap paket, None = tanpa batas. Dijalankan di app.py (_check_meeting_quota, _join). max_duration_minutes
# Free hanya batas teknis untuk bot yang nyangkut, menit mingguan yang menentukan pemrosesan AI
PLAN_LIMITS = {
    "free": {"meetings_per_month": 5, "max_duration_minutes": 180, "minutes_per_week": 60},
    "pro": {"meetings_per_month": None, "max_duration_minutes": None, "minutes_per_week": None},
    "team": {"meetings_per_month": None, "max_duration_minutes": None, "minutes_per_week": None},
}

# IDR per bulan, Free tidak punya checkout. Ada di sini supaya admin_stats bisa memakainya untuk MRR
PLAN_PRICES = {"pro": 99_000, "team": 299_000}

# tagihan gagal masih boleh memakai paket selama ini setelah periode berbayar habis, sesudahnya Free
PAST_DUE_GRACE_DAYS = 7


def count_active_by_plan() -> dict:
    """{"pro": N, "team": N} langganan aktif per paket, untuk MRR. Seperti get_subscription(), baris yang periode
    batalnya sudah lewat tidak aktif walau kolom status-nya belum diperbarui."""

    rows = fetch_all(
        """
        SELECT plan, COUNT(*) AS n FROM subscriptions
        WHERE status = 'active' AND (NOT cancel_at_period_end OR current_period_end > %s)
        GROUP BY plan
        """,
        (datetime.now(),),
    )
    return {row["plan"]: row["n"] for row in rows}


def _apply_effective_state(row: dict) -> None:
    """Paket yang berlaku saat ini, dihitung saat dibaca (tanpa cron): pembatalan terjadwal berlaku saat periode berbayar
    selesai, tunggakan turun ke Free setelah masa tenggang, dan checkout pertama yang belum dibayar ('pending') belum
    mendapat apa-apa."""
    period_end = row.get("current_period_end")
    if row["cancel_at_period_end"] and period_end and period_end < datetime.now():
        row["plan"] = "free"
        row["status"] = "canceled"
    if row["status"] == "past_due" and period_end and period_end + timedelta(days=PAST_DUE_GRACE_DAYS) < datetime.now():
        row["plan"] = "free"  # status tetap past_due supaya peringatan di halaman Billing tetap tampil
    if row["status"] == "pending":
        row["plan"] = "free"


def get_subscription(account_id: str) -> dict:
    row = fetch_one("SELECT * FROM subscriptions WHERE id = %s", (account_id,))
    if row is None:
        # tanpa baris = belum pernah bayar apa pun, itu Free
        return {"id": account_id, "plan": "free", "status": "active", "current_period_end": None, "cancel_at_period_end": False}
    _apply_effective_state(row)
    period_end = row.get("current_period_end")
    if period_end:
        row["current_period_end"] = period_end.strftime("%Y-%m-%dT%H:%M:%S")
    return row


def team_plans(user_id: str | None = None) -> dict[str, str]:
    """{user_id: paket} untuk user yang pemilik team-nya punya paket Team aktif (anggota berbagi paketnya). Satu query, atau
    isi user_id untuk satu user."""

    rows = fetch_all(
        """
        SELECT u.id AS user_id, s.plan, s.status, s.cancel_at_period_end, s.current_period_end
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
    """(paket, diwarisi_dari_team): paket berbayar milik user sendiri, kalau tidak paket Team milik pemilik team-nya."""
    own = get_subscription(user_id)["plan"]
    if own != "free":
        return own, False
    return ("team", True) if user_id in team_plans(user_id) else ("free", False)


def plans_by_user() -> dict[str, str]:
    """{user_id: paket} untuk semua yang punya baris langganan, dalam satu query. Tanpa baris berarti Free."""

    rows = fetch_all("SELECT id, plan, status, cancel_at_period_end, current_period_end FROM subscriptions")
    for r in rows:
        _apply_effective_state(r)
    return {r["id"]: r["plan"] for r in rows}


def start_checkout(plan: str, session_id: str, account_id: str, plan_id: str | None = None) -> None:
    """Catat checkout yang dimulai di kolom pending_*. Paket yang sedang berlaku tidak disentuh sampai webhook
    payment_session.completed datang. Akun tanpa baris dibuat berstatus 'pending' (belum punya paket apa pun).
    `plan_id` (plan berulang Xendit) sudah ada sejak sesi dibuat."""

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
    """Buang checkout yang belum dibayar. Baris yang isinya hanya checkout itu dihapus, paket yang sudah berjalan tetap."""

    execute("DELETE FROM subscriptions WHERE id = %s AND status = 'pending'", (account_id,))
    execute(
        "UPDATE subscriptions SET pending_plan = NULL, pending_session_id = NULL, pending_plan_id = NULL WHERE id = %s",
        (account_id,),
    )


def activate_subscription(session_id: str, plan_id: str | None = None, period_days: int = 30) -> tuple[str | None, str | None]:
    """webhook payment_session.completed: pindahkan checkout yang menunggu (dicocokkan lewat id sesi) jadi paket aktif.
    `plan_id` dari webhook menimpa yang disimpan saat checkout. Mengembalikan (id akun, id plan Xendit lama yang harus
    dinonaktifkan pemanggil), (None, None) kalau tidak ada yang cocok, misalnya webhook terkirim ulang."""

    row = fetch_one(
        """
        UPDATE subscriptions s SET
            plan = s.pending_plan, status = 'active', xendit_session_id = s.pending_session_id,
            xendit_plan_id = COALESCE(%s, s.pending_plan_id), current_period_end = %s, cancel_at_period_end = FALSE,
            pending_plan = NULL, pending_session_id = NULL, pending_plan_id = NULL, updated_at = %s
        FROM (SELECT id, xendit_plan_id FROM subscriptions WHERE pending_session_id = %s FOR UPDATE) lama
        WHERE s.id = lama.id
        RETURNING s.id, lama.xendit_plan_id AS old_plan_id
        """,
        (plan_id, datetime.now() + timedelta(days=period_days), datetime.now(), session_id),
    )
    return (row["id"], row["old_plan_id"]) if row else (None, None)


def extend_subscription(plan_id: str, period_days: int = 30) -> None:
    """recurring.cycle.succeeded: majukan current_period_end satu siklus dan hapus past_due."""

    execute(
        "UPDATE subscriptions SET status = 'active', current_period_end = %s, updated_at = %s WHERE xendit_plan_id = %s",
        (datetime.now() + timedelta(days=period_days), datetime.now(), plan_id),
    )


def mark_past_due(plan_id: str) -> None:
    """recurring.cycle.failed - semua percobaan ulang untuk siklus ini habis."""

    execute("UPDATE subscriptions SET status = 'past_due', updated_at = %s WHERE xendit_plan_id = %s", (datetime.now(), plan_id))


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
    """Catat satu tagihan siklus ('paid' atau 'failed') milik pemilik plan Xendit itu. `ref` unik per kejadian, panggilan
    kedua dengan ref yang sama diabaikan. Tanpa baris langganan yang cocok tidak ada yang dicatat. `amount` kosong =
    harga paket."""

    try:
        sub = fetch_one("SELECT id, plan FROM subscriptions WHERE xendit_plan_id = %s", (plan_id,))
        if sub:
            _insert_transaction(sub["id"], sub["plan"], status, ref, int(float(amount or PLAN_PRICES.get(sub["plan"], 0))))
    except Exception as e:
        # webhook-nya sendiri sudah memperbarui langganan, riwayat gagal tercatat tidak boleh membuat Xendit mengulang
        print(f"[billing] transaksi tidak tercatat: {e}")


def record_activation(user_id: str, ref: str, amount: int | None = None) -> None:
    """Catat pembayaran checkout yang baru selesai (payment_session.completed) sebagai 'paid'. Jumlahnya dari webhook,
    0 kalau tidak disebut: tagihan pertama baru jatuh pada anchor_date, jendela 3D Secure menunjukkan 0,00."""

    try:
        plan = fetch_value("SELECT plan FROM subscriptions WHERE id = %s", (user_id,))
        if plan:
            _insert_transaction(user_id, plan, "paid", ref, int(float(amount or 0)))
    except Exception as e:
        print(f"[billing] transaksi tidak tercatat: {e}")


def list_transactions(user_id: str, limit: int = 50) -> list[dict]:
    """Riwayat tagihan satu user, terbaru dulu."""

    return fetch_all(
        "SELECT plan, amount, status, created_at FROM transactions WHERE user_id = %s ORDER BY created_at DESC LIMIT %s",
        (user_id, limit),
    )


def recurring_plan_id(account_id: str) -> str | None:
    """Id plan berulang Xendit dari paket yang sedang berjalan, None kalau tidak ada yang bisa dibatalkan."""

    return fetch_value("SELECT xendit_plan_id FROM subscriptions WHERE id = %s", (account_id,))


def cancel_subscription(account_id: str) -> None:
    """"Turunkan ke Free": user tetap punya paket berbayar sampai current_period_end (get_subscription melaporkan
    Free setelah itu). Panggil hanya setelah plan Xendit berhasil dinonaktifkan."""

    execute("UPDATE subscriptions SET cancel_at_period_end = TRUE, updated_at = %s WHERE id = %s", (datetime.now(), account_id))
