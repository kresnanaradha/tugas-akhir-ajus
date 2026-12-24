import os
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import psycopg2

SUPER_URL = os.environ["DATABASE_URL"]
if urlsplit(SUPER_URL).hostname not in ("127.0.0.1", "localhost"):
    sys.exit("Hanya untuk database lokal sementara.")
parts = urlsplit(SUPER_URL)
APP_URL = f"postgresql://notulis_app:ujiapp@{parts.hostname}:{parts.port}{parts.path}"

from pipeline import auth_store, billing_store, db, meetings_store, team_store, usage_store  # noqa: E402,F401  (mendaftarkan skema)

db.execute("SELECT 1")

with psycopg2.connect(SUPER_URL) as c, c.cursor() as cur:
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'notulis_app'")
    if not cur.fetchone():
        cur.execute("CREATE ROLE notulis_app LOGIN NOBYPASSRLS PASSWORD 'ujiapp'")
migration = (Path(__file__).resolve().parent.parent / "migrations" / "003_rls_per_pengguna.sql").read_text(encoding="utf8")
db.execute(migration)
db.execute(migration)

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


@contextmanager
def as_user(uid):
    token = db.set_user(uid)
    try:
        yield
    finally:
        db.reset_user(token)


def ids(rows):
    return sorted(r["id"] for r in rows)


db.execute("TRUNCATE api_usage, replicate_usage, meetings, team_invites, subscriptions, users, teams CASCADE")
now = datetime.now()
for uid, role in (("alice", "user"), ("bob", "user"), ("carol", "user"), ("dave", "user"), ("admin", "super_admin")):
    db.execute(
        "INSERT INTO users (id, email, password_hash, name, role, created_at) VALUES (%s, %s, 'x', %s, %s, %s)",
        (uid, f"{uid}@x.id", uid, role, now),
    )
db.execute("INSERT INTO teams (id, name, owner_id, created_at) VALUES ('T1', 'Tim', 'alice', %s)", (now,))
db.execute("UPDATE users SET team_id = 'T1', team_role = 'admin' WHERE id = 'alice'")
db.execute("UPDATE users SET team_id = 'T1', team_role = 'member' WHERE id = 'bob'")
for mid, owner, shared in (("m1", "alice", False), ("m2", "alice", True), ("m3", "carol", False), ("m4", None, False), ("m5", "bob", False)):
    db.execute(
        "INSERT INTO meetings (id, platform, title, created_at, status, recording, user_id, shared_with_team, url) "
        "VALUES (%s, 'zoom', %s, %s, 'completed', %s, %s, %s, %s)",
        (mid, mid, now, f"{mid}/rec.webm", owner, shared, f"https://zoom.us/j/{mid}" if mid == "m3" else None),
    )
db.execute("INSERT INTO team_invites (token, team_id, created_by, created_at, expires_at) VALUES ('tok1', 'T1', 'alice', %s, %s)",
           (now, datetime(2100, 1, 1)))

with psycopg2.connect(APP_URL) as c, c.cursor() as cur:
    cur.execute("SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = current_user")
    check("peran notulis_app tidak melewati RLS", cur.fetchone() == (False, False))
    cur.execute("SELECT count(*) FROM meetings")
    check("tanpa app.user_id peran aplikasi tidak melihat apa pun", cur.fetchone()[0] == 0)

os.environ["DATABASE_URL_APP"] = APP_URL

check("tanpa user: semua rapat terlihat", len(db.fetch_all("SELECT id FROM meetings")) == 5)

with as_user("alice"):
    check("alice melihat m1 dan m2 saja, walau tanpa WHERE", ids(db.fetch_all("SELECT id FROM meetings")) == ["m1", "m2"])
    check("get_meeting rapat orang lain = None", meetings_store.get_meeting("m3") is None)
    check("get_meeting rapat sendiri ada", meetings_store.get_meeting("m1")["id"] == "m1")
    check("list_meetings alice: m1, m2", ids(meetings_store.list_meetings("alice")) == ["m1", "m2"])
    meetings_store.update_meeting("m3", title="DIRETAS")
with as_user("bob"):
    check("bob melihat rapat sendiri dan yang dibagikan alice", ids(db.fetch_all("SELECT id FROM meetings")) == ["m2", "m5"])
    meetings_store.update_meeting("m2", title="DIRETAS")
with as_user("carol"):
    check("carol hanya melihat m3", ids(db.fetch_all("SELECT id FROM meetings")) == ["m3"])
    try:
        db.execute("INSERT INTO meetings (id, platform, title, created_at, status, recording, user_id) "
                   "VALUES ('x1','zoom','x',%s,'joining','','alice')", (now,))
        check("carol tidak bisa membuat rapat atas nama alice", False)
    except psycopg2.errors.InsufficientPrivilege:
        check("carol tidak bisa membuat rapat atas nama alice", True)
with as_user("dave"):
    check("dave (tanpa team) tidak melihat rapat siapa pun", db.fetch_all("SELECT id FROM meetings") == [])
with as_user("admin"):
    check("Super Admin melihat semua rapat termasuk user_id NULL", len(db.fetch_all("SELECT id FROM meetings")) == 5)

check("rapat carol tidak berubah", db.fetch_value("SELECT title FROM meetings WHERE id='m3'") == "m3")
check("rapat alice tidak bisa diubah teman team", db.fetch_value("SELECT title FROM meetings WHERE id='m2'") == "m2")

with as_user("alice"):
    check("alice melihat dirinya dan bob (satu team)", ids(db.fetch_all("SELECT id FROM users")) == ["alice", "bob"])
with as_user("carol"):
    check("carol hanya melihat dirinya", ids(db.fetch_all("SELECT id FROM users")) == ["carol"])
    check("password_hash orang lain tidak terbaca", db.fetch_one("SELECT password_hash FROM users WHERE id='alice'") is None)
    auth_store.update_user("alice", name="DIRETAS")
with as_user("admin"):
    check("Super Admin melihat semua user", len(auth_store.list_users()) == 5)
check("nama alice tidak berubah", db.fetch_value("SELECT name FROM users WHERE id='alice'") == "alice")
with as_user("carol"):
    auth_store.update_user("carol", name="Carol Baru")
check("user mengubah profil sendiri", db.fetch_value("SELECT name FROM users WHERE id='carol'") == "Carol Baru")

with as_user("bob"):
    check("anggota melihat team-nya", team_store.get_team("T1") is not None)
    check("anggota melihat undangan team-nya", len(db.fetch_all("SELECT * FROM team_invites")) == 1)
with as_user("carol"):
    check("non-anggota tidak melihat team", team_store.get_team("T1") is None)
    check("non-anggota tidak melihat undangan", db.fetch_all("SELECT * FROM team_invites") == [])
with as_user("alice"):
    inv = team_store.create_invite("T1", "alice")
    check("admin team membuat undangan", inv["token"])
with as_user("carol"):
    try:
        team_store.create_invite("T1", "carol")
        check("non-anggota tidak bisa membuat undangan", False)
    except psycopg2.errors.InsufficientPrivilege:
        check("non-anggota tidak bisa membuat undangan", True)

db.execute("UPDATE meetings SET status='recording' WHERE id='m3'")
with as_user("dave"):
    found = meetings_store.find_meeting_by_url("https://zoom.us/j/m3")
    check("find_meeting_by_url melihat rapat orang lain (sah)", found and found["id"] == "m3")
    fid = meetings_store.create_follower(found, "dave")
    check("dave membuat salinan rapat atas namanya", meetings_store.get_meeting(fid)["user_id"] == "dave")
    check("find_follower menemukan salinannya", meetings_store.find_follower("m3", "dave") == fid)
    check("recording_refs menghitung baris pengguna lain", meetings_store.recording_refs("m3/rec.webm", "m3") == 1)
with as_user("carol"):
    meetings_store.update_meeting("m3", status="stopping")
check("status sumber ikut ke salinan dave (cermin lintas pengguna)",
      db.fetch_value("SELECT status FROM meetings WHERE id=%s", (fid,)) == "stopping")
with as_user("carol"):
    meetings_store.delete_meeting("m3")
check("hapus sumber melepas salinan dave, salinannya tetap ada",
      db.fetch_value("SELECT source_meeting_id FROM meetings WHERE id=%s", (fid,)) is None
      and db.fetch_value("SELECT COUNT(*) FROM meetings WHERE id='m3'") == 0)

with as_user("dave"):
    check("get_invite lewat token untuk yang belum anggota", team_store.get_invite("tok1")["team_id"] == "T1")
    team = team_store.accept_invite("tok1", "dave")
    check("dave bergabung ke team", team and team["id"] == "T1")
    check("dave kini melihat team dan teman-temannya", ids(db.fetch_all("SELECT id FROM users")) == ["alice", "bob", "dave"])
    check("dave kini melihat rapat yang dibagikan alice", "m2" in ids(db.fetch_all("SELECT id FROM meetings")))
check("undangan ditandai terpakai", db.fetch_value("SELECT used_at IS NOT NULL FROM team_invites WHERE token='tok1'"))

with as_user("alice"):
    team_store.remove_member("dave")
    team_store.remove_member("bob")
    team_store.remove_member("alice")
check("team kosong terhapus", db.fetch_value("SELECT COUNT(*) FROM teams") == 0)

with as_user("carol"):
    t = team_store.create_team("Tim Carol", "carol")
    check("carol membuat team dan langsung bisa membacanya", t and t["name"] == "Tim Carol")
    check("carol jadi admin team-nya", auth_store.get_user("carol")["team_role"] == "admin")
    try:
        team_store.create_team("Palsu", "alice")
        check("tidak bisa membuat team atas nama orang lain", False)
    except psycopg2.errors.InsufficientPrivilege:
        check("tidak bisa membuat team atas nama orang lain", True)

with as_user("carol"):
    usage_store.log_gpu(None, 1.0)
    check("tabel non-tenant tetap bisa ditulis", db.fetch_value("SELECT COUNT(*) FROM replicate_usage") == 1)

check("setelah blok user, query tanpa user kembali ke koneksi penuh", len(db.fetch_all("SELECT id FROM users")) == 5)

del os.environ["DATABASE_URL_APP"]
with as_user("carol"):
    check("tanpa DATABASE_URL_APP user diabaikan (perilaku lama)", len(db.fetch_all("SELECT id FROM users")) == 5)

print()
print("SEMUA LULUS" if not fails else f"GAGAL: {len(fails)} -> {fails}")
sys.exit(1 if fails else 0)
