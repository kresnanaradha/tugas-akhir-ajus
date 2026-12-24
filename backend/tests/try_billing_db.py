"""Cek manual alur langganan dengan SQL sungguhan: ganti paket tidak menimpa paket aktif, batal hanya kalau Xendit
berhasil, dan tunggakan lewat masa tenggang turun ke Free. Butuh Postgres KOSONG milik sendiri (bukan produksi),
skrip ini menulis baris percobaan. Xendit dipalsukan.

Jalankan: DATABASE_URL=postgresql://... python -m tests.try_billing_db   (dari backend/)"""
import os
import sys
from datetime import datetime, timedelta

url = os.environ.get("DATABASE_URL", "")
if "localhost" not in url and "127.0.0.1" not in url:
    sys.exit("DATABASE_URL harus Postgres percobaan di localhost")
os.environ["XENDIT_WEBHOOK_TOKEN"] = "tok"
os.environ["DATABASE_URL_APP"] = ""

import requests

import app as server
from pipeline import auth_store, billing_store
from pipeline.db import execute
from routes import billing

auth_store.is_active = lambda uid: True
auth_store.get_user = lambda uid: {"email": "uji@contoh.com"}
server.common.weekly_quota = lambda uid: None

deactivated, sessions, xendit_down = [], [], [False]


def fake_deactivate(plan_id):
    if xendit_down[0]:
        raise requests.ConnectionError("xendit mati")
    deactivated.append(plan_id)


def fake_session(**kw):
    n = len(sessions) + 1
    sessions.append(n)
    return {"payment_session_id": f"sess{n}", "recurring_plan_id": f"plan{n}", "components_sdk_key": "k"}


billing.deactivate_recurring_plan = fake_deactivate
billing.create_subscription_session = fake_session

UID = "uji-billing"
c = server.app.test_client()
with c.session_transaction() as s:
    s["user_id"], s["role"] = UID, "user"


def status():
    return c.get("/billing/status").get_json()


def pay(session_id):
    return server.app.test_client().post(
        "/billing/webhook",
        json={"event": "payment_session.completed", "data": {"payment_session_id": session_id}},
        headers={"x-callback-token": "tok"},
    )


billing_store.get_subscription(UID)  # pastikan tabel dan kolom sudah dibuat
for table, column in (("transactions", "user_id"), ("subscriptions", "id"), ("users", "id")):
    execute(f"DELETE FROM {table} WHERE {column} = %s", (UID,))
execute(
    "INSERT INTO users (id, email, password_hash, name, role, created_at) VALUES (%s, %s, 'x', 'uji', 'user', NOW())",
    (UID, "uji@contoh.com"),
)

# checkout pertama lalu formulir ditutup: tetap Free, tidak ada baris tersisa
c.post("/billing/checkout", json={"plan": "pro"})
assert (status()["plan"], status()["status"]) == ("free", "pending")
c.post("/billing/checkout/cancel")
assert (status()["plan"], status()["status"]) == ("free", "active")

# bayar Pro
c.post("/billing/checkout", json={"plan": "pro"})
pay("sess2")
assert (status()["plan"], status()["status"], status()["pending_plan"]) == ("pro", "active", None)

# celah 1: coba upgrade ke Team lalu batal, Pro dan plan tagihannya tetap utuh
c.post("/billing/checkout", json={"plan": "team"})
assert (status()["plan"], status()["pending_plan"]) == ("pro", "team")
c.post("/billing/checkout/cancel")
assert (status()["plan"], status()["pending_plan"], status()["xendit_plan_id"]) == ("pro", None, "plan2")

# upgrade sampai lunas: plan lama dinonaktifkan, webhook kedua tidak mengulang apa pun
c.post("/billing/checkout", json={"plan": "team"})
assert deactivated == []
pay("sess4")
pay("sess4")
assert (status()["plan"], status()["xendit_plan_id"]) == ("team", "plan4")
assert deactivated == ["plan2"]

# celah 2: Xendit tidak bisa dihubungi, pembatalan tidak disimpan
xendit_down[0] = True
r = c.post("/billing/cancel")
assert r.status_code == 424 and status()["cancel_at_period_end"] is False
xendit_down[0] = False
assert c.post("/billing/cancel").status_code == 200
assert status()["cancel_at_period_end"] is True and deactivated[-1] == "plan4"


# celah 3: tunggakan masih dalam masa tenggang tetap berbayar, lewat masa tenggang jadi Free
def overdue(days):
    execute(
        "UPDATE subscriptions SET status = 'past_due', cancel_at_period_end = FALSE, current_period_end = %s WHERE id = %s",
        (datetime.now() - timedelta(days=days), UID),
    )


overdue(6)
assert (status()["plan"], status()["status"]) == ("team", "past_due")
overdue(8)
assert (status()["plan"], status()["status"]) == ("free", "past_due")

print("try_billing_db: ok")
