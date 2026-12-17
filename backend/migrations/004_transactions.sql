-- Riwayat pembayaran: tabel transactions, satu baris per tagihan siklus langganan (webhook recurring.cycle.succeeded dan
-- recurring.cycle.failed). Dicatat lewat koneksi penuh (webhook tidak membawa user), dibaca user lewat
-- GET /billing/transactions.
--
-- Aman diulang. Backend baru juga membuat tabel ini sendiri saat start (billing_store.py), berkas ini hanya
-- menyiapkannya lebih dulu dan memasang izin serta kebijakan untuk peran notulis_app (butuh 003_rls_per_pengguna.sql
-- sudah dijalankan: kebijakan memakai app_uid() dan app_is_super()).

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

-- SET NULL: kalau akun suatu hari dihapus, catatan uangnya tetap ada (sama seperti api_usage dan replicate_usage)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_transactions_user') THEN
        ALTER TABLE transactions
            ADD CONSTRAINT fk_transactions_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL;
    END IF;
END $$;

ALTER TABLE transactions ENABLE ROW LEVEL SECURITY;

-- peran aplikasi hanya membaca, dan hanya baris miliknya sendiri (Super Admin semuanya). Menulis dilakukan webhook
-- lewat koneksi penuh. Tanpa peran notulis_app (RLS per pengguna belum dipasang) bagian ini dilewati.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'notulis_app') THEN
        GRANT SELECT ON transactions TO notulis_app;
        DROP POLICY IF EXISTS transactions_select ON transactions;
        CREATE POLICY transactions_select ON transactions FOR SELECT TO notulis_app
            USING (user_id = (SELECT app_uid()) OR (SELECT app_is_super()));
    END IF;
END $$;
