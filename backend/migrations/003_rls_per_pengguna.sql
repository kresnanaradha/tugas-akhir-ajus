-- RLS per pengguna: kebijakan baris untuk users, meetings, teams, team_invites, dipakai oleh peran aplikasi notulis_app.
--
-- Cara kerja: backend (pipeline/db.py) membuka transaksi di koneksi notulis_app dan memasang app.user_id = id user dari
-- sesi login, lalu kebijakan di bawah menyaring baris yang boleh dilihat atau diubah. Peran notulis_app TIDAK punya
-- BYPASSRLS, jadi satu query yang lupa menyaring pemilik tetap tidak mengembalikan baris orang lain. Koneksi lama
-- (DATABASE_URL, peran postgres, melewati RLS) tetap dipakai untuk pekerjaan tanpa user: login, daftar, webhook Xendit,
-- worker perekam dan transkriber, dan blok system() di kode.
--
-- Urutan pasang (aman diulang):
--   1. Supabase SQL Editor: buat perannya SATU KALI dengan kata sandi kuat (jangan tulis kata sandi di berkas ini):
--        CREATE ROLE notulis_app LOGIN NOBYPASSRLS PASSWORD '<kata sandi kuat>';
--      (Supabase: untuk koneksi lewat pooler, nama penggunanya notulis_app.<project-ref>)
--   2. Jalankan berkas ini.
--   3. Isi DATABASE_URL_APP di .env dengan koneksi peran itu, lalu deploy backend baru. Kosongkan lagi untuk mematikan.
--
-- Hanya kebijakan, tabel dan kolom tidak berubah. subscriptions, api_usage, replicate_usage bukan data per tenant
-- (dipakai webhook Xendit dan Super Admin): RLS-nya sudah menyala (db.py) tanpa kebijakan, jadi di bawah peran aplikasi
-- diberi kebijakan terbuka. Pihak luar (anon Supabase) tetap ditolak karena kebijakannya hanya untuk notulis_app.
-- Batas RLS: menyaring BARIS, bukan kolom. Siapa boleh mengubah kolom apa (mis. role) tetap dijaga kode aplikasi.

ALTER ROLE notulis_app NOBYPASSRLS;

GRANT USAGE ON SCHEMA public TO notulis_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON users, meetings, teams, team_invites, subscriptions, api_usage, replicate_usage
    TO notulis_app;
-- api_usage dan replicate_usage memakai id berurut (SERIAL), INSERT butuh hak atas sequence-nya
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO notulis_app;

-- identitas dari variabel transaksi. NULL kalau tidak dipasang (kebijakan lalu menolak semuanya)
CREATE OR REPLACE FUNCTION app_uid() RETURNS text
    LANGUAGE sql STABLE AS $$ SELECT NULLIF(current_setting('app.user_id', true), '') $$;

-- dua fungsi di bawah membaca users sebagai pemilik fungsi (SECURITY DEFINER), supaya kebijakan tabel users tidak
-- memanggil dirinya sendiri secara rekursif. Hanya mengembalikan fakta tentang user yang sedang login.
CREATE OR REPLACE FUNCTION app_team() RETURNS text
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public
    AS $$ SELECT team_id FROM users WHERE id = public.app_uid() $$;

CREATE OR REPLACE FUNCTION app_is_super() RETURNS boolean
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public
    AS $$ SELECT COALESCE((SELECT role = 'super_admin' FROM users WHERE id = public.app_uid()), false) $$;

REVOKE ALL ON FUNCTION app_uid(), app_team(), app_is_super() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_uid(), app_team(), app_is_super() TO notulis_app;

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE meetings ENABLE ROW LEVEL SECURITY;
ALTER TABLE teams ENABLE ROW LEVEL SECURITY;
ALTER TABLE team_invites ENABLE ROW LEVEL SECURITY;

-- users: diri sendiri, teman satu team, dan Super Admin melihat semua. Daftar (INSERT) tanpa user lewat koneksi penuh,
-- hanya Super Admin yang menambah user dari aplikasi. Tidak ada DELETE (akun dinonaktifkan, bukan dihapus).
DROP POLICY IF EXISTS users_select ON users;
DROP POLICY IF EXISTS users_insert ON users;
DROP POLICY IF EXISTS users_update ON users;
CREATE POLICY users_select ON users FOR SELECT TO notulis_app USING (
    id = (SELECT app_uid()) OR (SELECT app_is_super())
    OR (team_id IS NOT NULL AND team_id = (SELECT app_team()))
);
CREATE POLICY users_insert ON users FOR INSERT TO notulis_app WITH CHECK ((SELECT app_is_super()));
CREATE POLICY users_update ON users FOR UPDATE TO notulis_app
    USING (
        id = (SELECT app_uid()) OR (SELECT app_is_super())
        OR (team_id IS NOT NULL AND team_id = (SELECT app_team()))
    )
    WITH CHECK (
        id = (SELECT app_uid()) OR (SELECT app_is_super())
        OR (team_id IS NOT NULL AND team_id = (SELECT app_team()))
    );

-- meetings: pemilik, Super Admin, dan teman satu team kalau pemilik membagikannya ke team (baca saja). Baris dari sebelum
-- login (user_id NULL) hanya terlihat Super Admin.
DROP POLICY IF EXISTS meetings_select ON meetings;
DROP POLICY IF EXISTS meetings_insert ON meetings;
DROP POLICY IF EXISTS meetings_update ON meetings;
DROP POLICY IF EXISTS meetings_delete ON meetings;
CREATE POLICY meetings_select ON meetings FOR SELECT TO notulis_app USING (
    user_id = (SELECT app_uid()) OR (SELECT app_is_super())
    OR (shared_with_team AND (SELECT app_team()) IS NOT NULL
        AND user_id IN (SELECT id FROM users WHERE team_id = (SELECT app_team())))
);
CREATE POLICY meetings_insert ON meetings FOR INSERT TO notulis_app
    WITH CHECK (user_id = (SELECT app_uid()) OR (SELECT app_is_super()));
CREATE POLICY meetings_update ON meetings FOR UPDATE TO notulis_app
    USING (user_id = (SELECT app_uid()) OR (SELECT app_is_super()))
    WITH CHECK (user_id = (SELECT app_uid()) OR (SELECT app_is_super()));
CREATE POLICY meetings_delete ON meetings FOR DELETE TO notulis_app
    USING (user_id = (SELECT app_uid()) OR (SELECT app_is_super()));

-- teams: anggotanya (dan Super Admin) melihat. Membuat team hanya atas nama sendiri. Menghapus team kosong lewat koneksi penuh.
DROP POLICY IF EXISTS teams_select ON teams;
DROP POLICY IF EXISTS teams_insert ON teams;
DROP POLICY IF EXISTS teams_update ON teams;
CREATE POLICY teams_select ON teams FOR SELECT TO notulis_app USING (
    id = (SELECT app_team()) OR owner_id = (SELECT app_uid()) OR (SELECT app_is_super())
);
CREATE POLICY teams_insert ON teams FOR INSERT TO notulis_app
    WITH CHECK (owner_id = (SELECT app_uid()) OR (SELECT app_is_super()));
CREATE POLICY teams_update ON teams FOR UPDATE TO notulis_app
    USING (id = (SELECT app_team())) WITH CHECK (id = (SELECT app_team()));

-- team_invites: hanya anggota team itu (dan Super Admin) yang melihat dan membuat. Membuka undangan lewat token
-- (halaman gabung, orangnya belum anggota) dan menandainya terpakai lewat koneksi penuh.
DROP POLICY IF EXISTS invites_select ON team_invites;
DROP POLICY IF EXISTS invites_insert ON team_invites;
DROP POLICY IF EXISTS invites_update ON team_invites;
DROP POLICY IF EXISTS invites_delete ON team_invites;
CREATE POLICY invites_select ON team_invites FOR SELECT TO notulis_app USING (
    team_id = (SELECT app_team()) OR (SELECT app_is_super())
);
CREATE POLICY invites_insert ON team_invites FOR INSERT TO notulis_app WITH CHECK (team_id = (SELECT app_team()));
CREATE POLICY invites_update ON team_invites FOR UPDATE TO notulis_app
    USING (team_id = (SELECT app_team())) WITH CHECK (team_id = (SELECT app_team()));
CREATE POLICY invites_delete ON team_invites FOR DELETE TO notulis_app USING (team_id = (SELECT app_team()));

-- tabel non-tenant: terbuka untuk peran aplikasi saja
DROP POLICY IF EXISTS app_all ON subscriptions;
DROP POLICY IF EXISTS app_all ON api_usage;
DROP POLICY IF EXISTS app_all ON replicate_usage;
CREATE POLICY app_all ON subscriptions FOR ALL TO notulis_app USING (true) WITH CHECK (true);
CREATE POLICY app_all ON api_usage FOR ALL TO notulis_app USING (true) WITH CHECK (true);
CREATE POLICY app_all ON replicate_usage FOR ALL TO notulis_app USING (true) WITH CHECK (true);
