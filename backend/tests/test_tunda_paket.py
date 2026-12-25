import os
from datetime import datetime, timedelta

os.environ["XENDIT_WEBHOOK_TOKEN"] = "tok"

import app as server
from pipeline import auth_store, billing_store, knowledge_base, mailer, meetings_store, team_store, xendit_client
from routes import billing, common

now = datetime.now()
row = {"plan": "team", "status": "active", "cancel_at_period_end": False, "current_period_end": now + timedelta(days=10), "next_plan": "pro"}


def effective(**change):
    r = {**row, **change}
    billing_store._apply_effective_state(r)
    return r["plan"]


assert effective() == "team"
assert effective(current_period_end=now - timedelta(days=1)) == "pro"
assert effective(current_period_end=now - timedelta(days=1), cancel_at_period_end=True) == "free"
assert effective(current_period_end=now - timedelta(days=8), status="past_due") == "free"
assert effective(current_period_end=now - timedelta(days=1), next_plan=None) == "team"

assert effective(current_period_end=now - timedelta(days=13), next_plan=None) == "team"
assert effective(current_period_end=now - timedelta(days=15), next_plan=None) == "free"

sent = {}


class Resp:
    def raise_for_status(self): pass
    def json(self): return {}


os.environ["XENDIT_SECRET_KEY"] = "uji"
xendit_client.requests.post = lambda url, json, auth, timeout: sent.update(json) or Resp()


def anchor(start):
    xendit_client.create_subscription_session("r", 99_000, "a@b.co", "https://x", start=start)
    return datetime.strptime(sent["subscription"]["schedule"]["anchor_date"], "%Y-%m-%dT%H:%M:%SZ")


assert anchor(datetime(2027, 3, 10, 12)).strftime("%m-%d") == "03-10"
assert anchor(datetime(2027, 3, 30, 12)).strftime("%m-%d") == "04-01"
assert (anchor(now - timedelta(days=5)) - anchor(None)).total_seconds() < 5

users = {
    "boss": {"id": "boss", "email": "a@b.co", "name": "A", "team_id": "t1", "team_role": "admin"},
    "new": {"id": "new", "email": "n@b.co", "name": "N", "team_id": None, "team_role": None},
}
owner_plan = ["team"]
auth_store.is_active = lambda uid: True
auth_store.get_user = lambda uid: users[uid]
team_store.get_team = lambda tid: {"id": tid, "owner_id": "boss", "name": "T"}
team_store.list_members = lambda tid: [users["boss"]]
team_store.create_invite = lambda *a, **k: {"token": "x", "expires_at": now}
team_store.get_invite = lambda token: {"team_id": "t1"}
accepted, shared = [], []
team_store.accept_invite = lambda token, uid: accepted.append(uid) or {"id": "t1"}
billing_store.get_subscription = lambda uid: {"plan": owner_plan[0]}
meetings_store.get_meeting = lambda mid: {"id": mid, "user_id": "boss", "shared_with_team": False}
meetings_store.update_meeting = lambda mid, **f: shared.append(f["shared_with_team"])


def client(uid):
    c = server.app.test_client()
    with c.session_transaction() as s:
        s["user_id"], s["role"] = uid, "user"
    return c


def calls():
    return (client("boss").post("/teams/invite", json={}).status_code,
            client("new").post("/teams/join", json={"token": "x"}).status_code,
            client("boss").post("/meetings/m/share-team", json={"enabled": True}).status_code)


assert client("boss").get("/teams/me").get_json()["locked"] is False and calls() == (200, 200, 200)
owner_plan[0] = "pro"
assert client("boss").get("/teams/me").get_json()["locked"] is True and calls() == (402, 402, 402)
assert accepted == ["new"] and shared == [True]
assert client("boss").post("/meetings/m/share-team", json={"enabled": False}).status_code == 200

users["mate"] = {"id": "mate", "email": "m@b.co", "name": "M", "team_id": "t1", "team_role": "member"}
searched = []
common.kb_allowed = lambda uid: True
knowledge_base.search = lambda q, ids: searched.append(ids) or []
knowledge_base.answer = lambda q, r: ""
meetings_store.get_meeting = lambda mid: {"id": mid, "user_id": "mate", "shared_with_team": True}
meetings_store.list_meetings = lambda uid: [{"id": "mine", "user_id": "boss", "kb_users": ["boss"]},
                                            {"id": "theirs", "user_id": "mate", "kb_users": ["boss"]}]
assert client("boss").get("/knowledge-base/search?q=anggaran").status_code == 200 and searched[-1] == ["mine"]
assert client("boss").post("/meetings/x/knowledge-base", json={"enabled": True}).status_code == 402
owner_plan[0] = "team"
client("boss").get("/knowledge-base/search?q=anggaran")
assert searched[-1] == ["mine", "theirs"]

started = []
billing.create_subscription_session = lambda **kw: started.append(kw["start"]) or {"payment_session_id": "s", "components_sdk_key": "k"}
billing_store.start_checkout = lambda *a, **k: None
billing_store.paid_team_until = lambda uid: row["current_period_end"]
assert client("boss").post("/billing/checkout", json={"plan": "pro"}).status_code == 200 and started == [row["current_period_end"]]
os.environ["XENDIT_WEBHOOK_TOKEN"] = "tok"
mails, first = [], [{"id": "boss", "plan": "team"}]
billing_store.mark_past_due = lambda plan_id: first.pop() if first else None
billing_store.record_transaction = lambda *a: None
mailer.send_payment_failed_email = lambda to, *a: mails.append(to)
for n in (1, 2):
    server.app.test_client().post("/billing/webhook", headers={"x-callback-token": "tok"},
                                  json={"event": "recurring.cycle.failed", "data": {"recurring_plan_id": "p", "id": str(n)}})
assert mails == ["a@b.co"]
print("test_tunda_paket: ok")
