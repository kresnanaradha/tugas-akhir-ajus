import os
from datetime import datetime

import app as server
from pipeline import auth_store, billing_store, mailer
from routes import billing

os.environ["XENDIT_WEBHOOK_TOKEN"] = "tok"
auth_store.is_active = lambda uid: True
auth_store.get_user = lambda uid: {"email": "uji@uji.test", "name": "Uji"}
mailer.send_payment_failed_email = lambda *a: None

SUBS = {"plan_a": {"id": "alice", "plan": "pro"}, "plan_b": {"id": "bob", "plan": "team"}}
rows = []


def fake_fetch_one(sql, params=()):
    return SUBS.get(params[0]) if "FROM subscriptions" in sql else None


def fake_execute(sql, params=()):
    if sql.lstrip().startswith("INSERT INTO transactions"):
        _id, user_id, plan, amount, status, ref, created = params
        if not any(r["xendit_ref"] == ref for r in rows):
            rows.append({"user_id": user_id, "plan": plan, "amount": amount, "status": status, "xendit_ref": ref, "created_at": created})


billing_store.fetch_one = fake_fetch_one
billing_store.execute = fake_execute
billing_store.fetch_all = lambda sql, params=(): [r for r in rows if r["user_id"] == params[0]][: params[1]]


def hook(event, token="tok"):
    return server.app.test_client().post("/billing/webhook", json=event, headers={"x-callback-token": token})


def login(uid):
    c = server.app.test_client()
    with c.session_transaction() as s:
        s["user_id"], s["role"] = uid, "user"
    return c


ok = {"event": "recurring.cycle.succeeded", "data": {"id": "cyc1", "recurring_plan_id": "plan_a"}}

assert hook(ok, token="salah").status_code == 401 and rows == []

assert hook(ok).status_code == 200
assert [(r["user_id"], r["plan"], r["amount"], r["status"]) for r in rows] == [("alice", "pro", 99_000, "paid")]

hook(ok)
assert len(rows) == 1

assert hook({"event": "recurring.cycle.succeeded", "data": {"id": "cyc2", "plan_id": "plan_b", "amount": "299000.00"}}).status_code == 200
assert rows[-1]["amount"] == 299_000 and rows[-1]["user_id"] == "bob"

hook({"event": "recurring.cycle.failed", "data": {"id": "cyc3", "recurring_plan_id": "plan_a"}})
hook({"event": "recurring.cycle.succeeded", "data": {"id": "cyc3", "recurring_plan_id": "plan_a"}})
assert [r["status"] for r in rows if r["xendit_ref"].endswith(":cyc3")] == ["failed", "paid"]

before = len(rows)
assert hook({"event": "recurring.cycle.succeeded", "data": {"id": "cyc9", "recurring_plan_id": "tidak_ada"}}).status_code == 200
assert len(rows) == before

assert server.app.test_client().get("/billing/transactions").status_code == 401
alice = login("alice").get("/billing/transactions").get_json()
assert len(alice) == 3 and all(r["plan"] == "pro" for r in alice)
assert datetime.fromisoformat(alice[0]["created_at"])
assert [r["amount"] for r in login("bob").get("/billing/transactions").get_json()] == [299_000]
assert login("orang_lain").get("/billing/transactions").get_json() == []

SESS = {"sess_a": "alice"}


def fake_activate(sql, params=()):
    if "UPDATE subscriptions s SET" in sql:
        return {"id": SESS[params[-1]], "old_plan_id": None} if params[-1] in SESS else None
    return fake_fetch_one(sql, params)


def fake_fetch_value(sql, params=()):
    if "FROM subscriptions WHERE id" in sql:
        return next((v["plan"] for v in SUBS.values() if v["id"] == params[0]), None)


billing_store.fetch_value = fake_fetch_value
billing_store.fetch_one = fake_activate
act = {"event": "payment_session.completed", "data": {"payment_session_id": "sess_a", "id": "ps1"}}
before = len(rows)
assert hook(act).status_code == 200
assert [(r["user_id"], r["plan"], r["amount"], r["status"]) for r in rows[before:]] == [("alice", "pro", 0, "paid")]
hook(act)
assert len(rows) == before + 1
hook({"event": "payment_session.completed", "data": {"payment_session_id": "sess_a", "id": "ps2", "amount": "99000"}})
assert rows[-1]["amount"] == 99_000
n = len(rows)
hook({"event": "payment_session.completed", "data": {"payment_session_id": "tidak_ada", "id": "ps3"}})
assert len(rows) == n

print("test_billing_transactions: ok")
