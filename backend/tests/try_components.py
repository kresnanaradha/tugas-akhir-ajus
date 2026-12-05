"""Uji manual (bukan tes otomatis): apakah Xendit memberi `components_sdk_key` untuk sesi langganan mode COMPONENTS.
Hanya jalan dengan kunci uji (xnd_development_...), tidak menyimpan apa pun.

Jalankan: python -m tests.try_components"""
import os
import uuid

from dotenv import load_dotenv

load_dotenv()

from pipeline.xendit_client import create_subscription_session  # noqa: E402

assert os.environ["XENDIT_SECRET_KEY"].startswith("xnd_development"), "pakai kunci uji, bukan kunci produksi"

# Xendit hanya menerima alamat HTTPS (localhost ditolak INVALID_URL), jadi pakai alamat web yang sudah online
origin = os.environ.get("TEST_ORIGIN", "https://notulis.naradh.my.id")
try:
    resp = create_subscription_session(f"uji-{uuid.uuid4().hex[:8]}", 99000, "uji@example.com", origin)
except Exception as e:
    raise SystemExit(f"ditolak Xendit: {getattr(e, 'response', None) is not None and e.response.text or e}")
print("field di respons:", sorted(resp))
print("components_sdk_key ada:", bool(resp.get("components_sdk_key")))
