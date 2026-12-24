"""Aturan yang menutup celah akun, team, dan kartu tersimpan. Store dan Xendit dipalsukan.

Jalankan: python -m tests.test_keamanan   (dari backend/)"""
import app as server
from pipeline import artifacts, auth_store, billing_store, join_queue, meetings_store, team_store, xendit_client
from routes import billing, common


def client_as(user_id, role="user"):
    c = server.app.test_client()
    with c.session_transaction() as s:
        s["user_id"], s["role"] = user_id, role
    return c


common.too_many_attempts = lambda key, limit: False
common.count_attempt = common.clear_attempts = lambda *a: None
auth_store.is_active = lambda uid: True
join_queue.get_job = lambda job_id: None

# ganti email butuh password saat ini, nama tidak
users = {
    "owner": {"id": "owner", "email": "a@b.co", "name": "A", "team_id": "t1", "team_role": "admin"},
    "admin2": {"id": "admin2", "email": "c@d.co", "name": "C", "team_id": "t1", "team_role": "admin"},
}
auth_store.get_user = lambda uid: users.get(uid)
auth_store.verify_login = lambda email, pw: users["owner"] if pw == "benar" else None
changed = []
auth_store.update_user = lambda uid, **f: changed.append(f) or users[uid]
owner = client_as("owner")
assert owner.patch("/auth/me", json={"email": "baru@b.co"}).status_code == 403
assert owner.patch("/auth/me", json={"email": "baru@b.co", "current_password": "salah"}).status_code == 403
assert not changed
assert owner.patch("/auth/me", json={"email": "baru@b.co", "current_password": "benar"}).status_code == 200
assert owner.patch("/auth/me", json={"name": "Nama Baru"}).status_code == 200
assert owner.patch("/auth/me", json={"email": "A@B.co"}).status_code == 200  # email yang sama tidak perlu password
assert owner.patch("/auth/me", json={"email": "bukan-email", "current_password": "benar"}).status_code == 400
assert server.app.test_client().post("/auth/register", json={"email": "x", "password": "12345678", "name": "X"}).status_code == 400

# pemilik team tidak bisa dikeluarkan, diturunkan, atau keluar selagi ada anggota lain
removed = []
team_store.get_team = lambda tid: {"id": tid, "owner_id": "owner"}
team_store.list_members = lambda tid: [{"id": "owner"}, {"id": "admin2"}]
team_store.remove_member = removed.append
team_store.set_role = lambda *a: None
second = client_as("admin2")
assert second.delete("/teams/members/owner").status_code == 400
assert second.patch("/teams/members/owner", json={"role": "member"}).status_code == 400
assert owner.post("/teams/leave").status_code == 400 and not removed
assert second.post("/teams/leave").status_code == 200 and removed == ["admin2"]

# kartu tersimpan: hanya 4 angka terakhir yang keluar, token peringkat pertama yang dibaca
RESPONSES = {
    "/recurring/plans/repl_1": {"payment_tokens": [{"payment_token_id": "pt-2", "rank": 2}, {"payment_token_id": "pt-1", "rank": 1}]},
    "/v3/payment_tokens/pt-1": {"channel_properties": {"card_details": {
        "network": "VISA", "masked_card_number": "400000XXXXXX1091", "expiry_month": "09", "expiry_year": "2028"}}},
}
xendit_client._get = lambda path, version: RESPONSES[path]
card = {"network": "VISA", "last4": "1091", "expiry_month": "09", "expiry_year": "2028"}
assert xendit_client.get_saved_card("repl_1") == card
sub = {"plan": "pro", "xendit_plan_id": "repl_1", "cancel_at_period_end": False}
billing_store.get_subscription = lambda uid: dict(sub)
assert owner.get("/billing/card").get_json() == {"card": card}
sub["cancel_at_period_end"] = True
assert owner.get("/billing/card").get_json() == {"card": None}


def _down(plan_id):
    raise billing.requests.ConnectionError("mati")


billing.get_saved_card = _down
sub["cancel_at_period_end"] = False
assert owner.get("/billing/card").get_json() == {"card": None}  # Xendit mati tidak merusak halaman Billing
# ekspor notulen: pemilik dapat PDF, orang lain 404, rapat tanpa ringkasan 409
meetings_store.get_meeting = lambda mid: {"id": mid, "user_id": "owner", "recording": "r.webm", "title": "Rapat", "platform": "zoom",
                                          "created_at": "2026-10-01T10:00:00", "duration_minutes": 3.0, "shared_with_team": False}
artifacts.load_summary = lambda mid: {"short_summary": "Singkat."} if mid == "m1" else None
pdf = owner.get("/meetings/m1/export")
assert pdf.status_code == 200 and pdf.data.startswith(b"%PDF")
assert owner.get("/meetings/m2/export").status_code == 409
users["asing"] = {"id": "asing", "email": "x@y.co", "name": "X", "team_id": None, "team_role": None}
assert client_as("asing").get("/meetings/m1/export").status_code == 404
print("ok")

# menonaktifkan akun menghentikan tagihan lebih dulu, dan batal kalau Xendit tidak bisa dihubungi
berlangganan = {"plan": "pro", "xendit_plan_id": "repl_1", "cancel_at_period_end": False}
billing_store.get_subscription = lambda uid: dict(berlangganan)
billing_store.cancel_subscription = lambda uid: berlangganan.update(cancel_at_period_end=True)
billing.deactivate_recurring_plan = _down
changed.clear()
assert client_as("owner").post("/auth/me/deactivate").status_code == 424 and not changed
assert client_as("boss", "super_admin").patch("/admin/users/owner", json={"active": False}).status_code == 424 and not changed
stopped = []
billing.deactivate_recurring_plan = stopped.append
assert client_as("owner").post("/auth/me/deactivate").status_code == 200
assert stopped == ["repl_1"] and changed == [{"active": False}]
assert client_as("boss", "super_admin").patch("/admin/users/owner", json={"active": False}).status_code == 200
assert stopped == ["repl_1"]  # sudah dibatalkan, Xendit tidak dipanggil lagi
print("tagihan ok")
