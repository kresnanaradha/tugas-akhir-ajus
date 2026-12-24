import os
from datetime import datetime, timedelta, timezone

import requests

# Payment Session dengan session_type=SUBSCRIPTION: customer, metode pembayaran, dan plan berulang dalam satu
# sesi, formulir bayarnya tampil di halaman kita sendiri lewat mode COMPONENTS (docs.xendit.co/apidocs/create-session)
_BASE_URL = "https://api.xendit.co"


def _auth():
    # basic auth: secret key sebagai username, password kosong
    return (os.environ["XENDIT_SECRET_KEY"], "")


def create_subscription_session(reference_id: str, plan_amount: int, email: str, origin: str) -> dict:
    """Buat sesi langganan. `origin` adalah alamat web Notulis (HTTPS) yang boleh memuat form bayar. Mengembalikan
    respons Xendit: `payment_session_id` (dikirim balik oleh webhook), `recurring_plan_id`, dan `components_sdk_key`
    untuk form bayar di halaman Notulis."""
    # anchor_date harus sama atau setelah expires_at, dan sesi langganan memakai masa berlaku bawaan yang lebih panjang
    # dari sehari (Xendit menolak dengan "anchor_date must be greater than or equal to expires_at"). Jadi masa berlaku
    # sesi diatur sendiri (1 jam, paling cepat 10 menit menurut Xendit) dan tagihan pertama dua hari lagi. Hari anchor
    # paling tinggi 28: kalau lewat, dipindah ke tanggal 1 bulan berikutnya (bukan hari 28 bulan ini, itu sudah lewat)
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    anchor = now + timedelta(days=2)
    if anchor.day > 28:
        anchor = (anchor.replace(day=1) + timedelta(days=32)).replace(day=1)
    anchor_date = anchor.strftime("%Y-%m-%dT%H:%M:%SZ")

    body = {
        "reference_id": reference_id,
        "session_type": "SUBSCRIPTION",
        "mode": "COMPONENTS",
        "components_configuration": {"origins": [origin]},
        "currency": "IDR",
        "amount": plan_amount,
        "country": "ID",
        "expires_at": expires_at,
        "subscription": {
            "schedule": {
                "interval": "MONTH",
                "interval_count": 1,
                "anchor_date": anchor_date,
                "retry_interval": "DAY",
                "retry_interval_count": 3,
                "total_retry": 3,
                "failed_cycle_action": "STOP",
            },
        },
        "customer": {
            "type": "INDIVIDUAL",
            "reference_id": reference_id,
            "email": email,
            # wajib untuk customer INDIVIDUAL, placeholder sampai kita mengirim nama asli
            "individual_detail": {"given_names": "Notulis"},
        },
    }
    resp = requests.post(f"{_BASE_URL}/sessions", json=body, auth=_auth(), timeout=15)
    resp.raise_for_status()
    return resp.json()


def _get(path: str, api_version: str) -> dict:
    resp = requests.get(f"{_BASE_URL}{path}", auth=_auth(), headers={"api-version": api_version}, timeout=15)
    resp.raise_for_status()
    return resp.json()


def get_saved_card(plan_id: str) -> dict | None:
    """Kartu peringkat pertama milik sebuah plan berulang: {network, last4, expiry_month, expiry_year}, None kalau tidak
    ada. Plan hanya menyimpan id token, rinciannya (sudah tersamar dari Xendit) diambil dari token itu."""
    tokens = _get(f"/recurring/plans/{plan_id}", "2026-01-01").get("payment_tokens") or []
    if not tokens:
        return None
    first = min(tokens, key=lambda t: t.get("rank") or 1)
    token = _get(f"/v3/payment_tokens/{first['payment_token_id']}", "2024-11-11")
    card = (token.get("channel_properties") or {}).get("card_details") or {}
    number = card.get("masked_card_number")
    if not number:
        return None
    return {"network": card.get("network"), "last4": number[-4:],
            "expiry_month": card.get("expiry_month"), "expiry_year": card.get("expiry_year")}


def deactivate_recurring_plan(plan_id: str) -> dict:
    """Hentikan tagihan berikutnya untuk sebuah plan (docs.xendit.co/apidocs/deactivate-subscription-plan-2)."""
    resp = requests.post(f"{_BASE_URL}/recurring/plans/{plan_id}/deactivate", auth=_auth(), timeout=15)
    resp.raise_for_status()
    return resp.json()
