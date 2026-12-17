"""Uji manual jalur HTTP dengan RLS per pengguna menyala, terhadap Postgres SEMENTARA (lihat petunjuk Docker di
try_rls_db.py). Memanggil route asli lewat test client Flask, hanya R2 dan Redis yang diganti tiruan.
    DATABASE_URL=postgresql://postgres:ujirls@127.0.0.1:55432/ujirls SECRET_KEY=x python tests/try_rls_routes.py"""

import os
import sys
from datetime import datetime
from urllib.parse import urlsplit

import psycopg2

SUPER_URL = os.environ["DATABASE_URL"]
parts = urlsplit(SUPER_URL)
if parts.hostname not in ("127.0.0.1", "localhost"):
    sys.exit("Hanya untuk database lokal sementara.")
os.environ.setdefault("SECRET_KEY", "uji")
os.environ["DATABASE_URL_APP"] = f"postgresql://notulis_app:ujiapp@{parts.hostname}:{parts.port}{parts.path}"

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import app as app_module  # noqa: E402
from pipeline import artifacts, db, join_queue, mailer, storage  # noqa: E402

# tiruan untuk R2, Redis, dan email
storage._get_client = lambda: None
storage.head = lambda key: None
storage.presigned_url = lambda key: "https://r2.example/x"
storage.delete_prefix = lambda *a, **k: None
storage.delete_object = lambda *a, **k: None
for name in ("load_transcript", "load_fixed_transcript", "load_summary", "load_segments"):
    setattr(artifacts, name, lambda mid: None)
join_queue.get_job = lambda jid: {"status": "recording", "started_at": "0"}
join_queue.request_stop = lambda jid: None
mailer.send_team_invite_email = lambda *a, **k: None

# role dan kebijakan dipasang oleh try_rls_db.py, skrip ini hanya memakainya
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


db.execute("TRUNCATE api_usage, replicate_usage, meetings, team_invites, subscriptions, users, teams CASCADE")
flask_app = app_module.app
clients = {}


def client(name):
    if name not in clients:
        clients[name] = flask_app.test_client()
    return clients[name]


def register(name):
    r = client(name).post("/auth/register", json={"email": f"{name}@x.id", "password": "passw0rd!", "name": name})
    assert r.status_code == 200, r.get_json()
    return r.get_json()["id"]


ids = {n: register(n) for n in ("alice", "bob", "carol", "admin")}
db.execute("UPDATE users SET role = 'super_admin' WHERE id = %s", (ids["admin"],))
client("admin").post("/auth/login", json={"email": "admin@x.id", "password": "passw0rd!"})  # sesi baru membawa peran

# alice paket Team supaya boleh membuat team
db.execute("INSERT INTO subscriptions (id, plan, status, updated_at) VALUES (%s, 'team', 'active', %s)", (ids["alice"], datetime.now()))


def seed(mid, owner, shared=False, status="completed"):
    db.execute(
        "INSERT INTO meetings (id, platform, title, created_at, status, recording, user_id, shared_with_team) "
        "VALUES (%s, 'zoom', %s, %s, %s, %s, %s, %s)",
        (mid, mid, datetime.now(), status, f"{mid}/rec.webm", ids[owner] if owner else None, shared),
    )


seed("a1", "alice")
seed("a2", "alice", shared=True)
seed("c1", "carol")
seed("n1", None)

# ---- login dan profil
check("alice membaca profilnya lewat /auth/me", client("alice").get("/auth/me").get_json()["email"] == "alice@x.id")
check("alice mengubah nama sendiri", client("alice").patch("/auth/me", json={"name": "Alice A"}).status_code == 200)
check("login ulang alice (tanpa sesi) jalan", client("alice2").post("/auth/login", json={"email": "alice@x.id", "password": "passw0rd!"}).status_code == 200)

# ---- daftar dan detail rapat
check("alice: daftar rapat hanya miliknya", sorted(m["id"] for m in client("alice").get("/meetings").get_json()) == ["a1", "a2"])
check("carol: daftar rapat hanya miliknya", [m["id"] for m in client("carol").get("/meetings").get_json()] == ["c1"])
check("alice membuka rapat sendiri", client("alice").get("/meetings/a1").status_code == 200)
check("carol membuka rapat alice = 404", client("carol").get("/meetings/a1").status_code == 404)
check("super admin membuka rapat alice", client("admin").get("/meetings/a1").status_code == 200)
check("super admin membuka rapat tanpa pemilik", client("admin").get("/meetings/n1").status_code == 200)
check("alice membuka rapat tanpa pemilik = 404", client("alice").get("/meetings/n1").status_code == 404)

# ---- job
check("alice melihat status job rapatnya", client("alice").get("/jobs/a1").status_code == 200)
check("carol melihat job rapat alice = 404", client("carol").get("/jobs/a1").status_code == 404)
check("carol menghentikan job rapat alice = 404", client("carol").post("/jobs/a1/stop").status_code == 404)
check("alice menghentikan job rapatnya", client("alice").post("/jobs/a1/stop").status_code == 200)

# ---- ubah dan hapus rapat orang lain
check("carol mengganti nama rapat alice ditolak", client("carol").patch("/meetings/a1", json={"title": "x"}).status_code in (403, 404))
check("carol membagikan rapat alice ke team ditolak", client("carol").post("/meetings/a1/share-team", json={"enabled": True}).status_code in (403, 404))
check("carol menghapus rapat alice ditolak", client("carol").delete("/meetings/a1").status_code in (403, 404))
check("rapat alice masih utuh", db.fetch_value("SELECT title FROM meetings WHERE id='a1'") == "a1")
check("alice mengganti nama rapatnya", client("alice").patch("/meetings/a1", json={"title": "Baru"}).status_code == 200)
check("judul berubah", db.fetch_value("SELECT title FROM meetings WHERE id='a1'") == "Baru")

# ---- team: buat, undang, gabung
r = client("alice").post("/teams", json={"name": "Tim Alice"})
check("alice (paket Team) membuat team", r.status_code == 200)
team_id = r.get_json()["id"]
check("/teams/me alice berisi team dan anggota", client("alice").get("/teams/me").get_json()["team"]["id"] == team_id)
r = client("alice").post("/teams/invite", json={})
check("alice membuat undangan", r.status_code == 200)
token = r.get_json()["token"]
check("bob melihat pratinjau undangan sebelum bergabung", client("bob").get(f"/teams/invite/{token}").get_json().get("team_name") == "Tim Alice")
check("bob bergabung ke team", client("bob").post("/teams/join", json={"token": token}).status_code == 200)
check("undangan tidak bisa dipakai dua kali", client("carol").post("/teams/join", json={"token": token}).status_code == 404)
check("bob kini melihat anggota team", len(client("bob").get("/teams/me").get_json()["members"]) == 2)
check("carol tidak punya team", client("carol").get("/teams/me").get_json() is None)

# ---- berbagi ke team
check("bob belum bisa membuka rapat alice yang belum dibagikan", client("bob").get("/meetings/a1").status_code == 404)
check("bob bisa membuka rapat alice yang dibagikan", client("bob").get("/meetings/a2").status_code == 200)
check("bob hanya baca (can_edit false)", client("bob").get("/meetings/a2").get_json()["can_edit"] is False)
check("bob tidak bisa mengubah rapat alice", client("bob").patch("/meetings/a2", json={"title": "x"}).status_code in (403, 404))
check("alice membagikan a1 ke team", client("alice").post("/meetings/a1/share-team", json={"enabled": True}).status_code == 200)
check("bob kini melihat a1 di daftarnya", "a1" in [m["id"] for m in client("bob").get("/meetings").get_json()])
check("alice mematikan berbagi a1", client("alice").post("/meetings/a1/share-team", json={"enabled": False}).status_code == 200)
check("bob tidak melihat a1 lagi", "a1" not in [m["id"] for m in client("bob").get("/meetings").get_json()])

# ---- laporan dan paket
seed("b1", "bob")
rt = client("alice").get("/reports/team").get_json()
check("laporan team memuat angka semua anggota", rt and sum(m["meetings"] for m in rt["members"]) == 3)
check("bob mewarisi paket Team dari alice", client("bob").get("/billing/status").get_json()["plan"] == "team")
check("carol tetap Free", client("carol").get("/billing/status").get_json()["plan"] == "free")
check("laporan stats alice", client("alice").get("/reports/stats").status_code == 200)

# ---- admin
check("super admin melihat semua user", len(client("admin").get("/admin/users").get_json()) == 4)
check("user biasa ditolak di /admin/users", client("carol").get("/admin/users").status_code == 403)
check("super admin menambah user", client("admin").post("/admin/users", json={"email": "d@x.id", "password": "passw0rd!", "name": "D"}).status_code == 200)
check("super admin menonaktifkan carol", client("admin").patch(f"/admin/users/{ids['carol']}", json={"active": False}).status_code == 200)
check("/admin/stats jalan", client("admin").get("/admin/stats").status_code == 200)

# ---- keluar team dan hapus rapat sendiri
check("bob keluar team", client("bob").post("/teams/leave").status_code == 200)
check("bob tidak lagi melihat rapat dibagikan alice", "a2" not in [m["id"] for m in client("bob").get("/meetings").get_json()])
check("alice menghapus rapat sendiri", client("alice").delete("/meetings/a2").status_code == 200)
check("rapat a2 terhapus", db.fetch_value("SELECT COUNT(*) FROM meetings WHERE id='a2'") == 0)

print()
print("SEMUA LULUS" if not fails else f"GAGAL: {len(fails)} -> {fails}")
sys.exit(1 if fails else 0)
