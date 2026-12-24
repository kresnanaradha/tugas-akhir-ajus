"""Memulai rekaman: bot bergabung (/google/join, /zoom/join), status dan Stop Rekam (/jobs/<id>), dan unggah file
(/upload). Bot-nya sendiri dijalankan worker perekam, lihat join_worker.py."""

import os
import re
import threading
import time
import uuid
from pathlib import Path

from flask import Blueprint, jsonify, request, session

from pipeline import followers, job_queue, join_queue, meetings_store, storage

from . import common
from .common import login_required

bp = Blueprint("recording", __name__)


# format yang bisa didecode ffmpeg
UPLOAD_EXTENSIONS = {".webm", ".mp4", ".mp3", ".wav", ".m4a", ".ogg"}


# sengaja longgar, hanya menangkap tautan yang bukan rapat sebelum browser dijalankan (frontend juga mengecek)
MEETING_URL_PATTERNS = {
    "google_meet": re.compile(r"^https?://meet\.google\.com/[a-z0-9-]+", re.I),
    "zoom": re.compile(r"^https?://([a-z0-9-]+\.)?zoom\.us/(j|wc/join)/\d+", re.I),
}


MEETING_PLATFORM_LABEL = {"google_meet": "Google Meet", "zoom": "Zoom"}


def _join(platform: str, title: str):
    data = request.get_json(force=True) or {}
    url = data.get("url")
    name = "Notulis Bot"  # nama bot tetap, tidak bisa diubah dari klien
    # tebakan opsional untuk diarization, abaikan kalau aneh
    try:
        num_speakers = int(data["num_speakers"]) if data.get("num_speakers") else None
    except (TypeError, ValueError):
        num_speakers = None
    if not url:
        return jsonify({"error": "url is required"}), 400
    url = url.strip()
    if not MEETING_URL_PATTERNS[platform].match(url):
        return jsonify({"error": f"'{url}' bukan tautan {MEETING_PLATFORM_LABEL[platform]} yang valid"}), 400

    # tautan ini sedang atau baru direkam: jangan kirim bot kedua (hemat sumber daya). User ini mendapat rapat sendiri
    # berisi salinan hasilnya, yang terisi saat rapat sumber selesai
    existing = meetings_store.find_meeting_by_url(url)
    if existing:
        if existing.get("user_id") == session["user_id"]:
            return jsonify({"job_id": existing["id"], "shared": True})
        mine = meetings_store.find_follower(existing["id"], session["user_id"])
        if mine:
            return jsonify({"job_id": mine, "shared": True})
        quota_error = common.check_meeting_quota(session["user_id"])  # salinan juga satu rapat di jatah bulanannya
        if quota_error:
            return jsonify({"error": quota_error}), 402
        follower_id = meetings_store.create_follower(existing, session["user_id"])
        if existing["status"] == "completed":  # sudah selesai: hasilnya tersalin sekarang, yang berjalan disalin nanti
            threading.Thread(target=followers.finish_follower, args=(follower_id, existing), daemon=True).start()
        return jsonify({"job_id": follower_id, "shared": True})

    quota_error = common.check_meeting_quota(session["user_id"])
    if quota_error:
        return jsonify({"error": quota_error}), 402

    # di sini hanya batas teknis. Menit mingguan tidak menghentikan rekaman, hanya menentukan
    # setelahnya apakah dapat AI (lihat run_join_job)
    plan_cap = common.plan_limits(session["user_id"])["max_duration_minutes"]
    caps = [c for c in (common.MAX_DURATION_MIN, plan_cap) if c is not None]
    max_duration = min(caps) if caps else None

    # tolak langsung kalau tidak ada worker hidup untuk platform ini, daripada menunggu sampai tugasnya kedaluwarsa
    if not join_queue.has_worker(platform):
        return jsonify({"error": f"Tidak ada perekam {MEETING_PLATFORM_LABEL[platform]} yang aktif. Coba lagi sebentar lagi."}), 503

    job_id = uuid.uuid4().hex
    meetings_store.start_meeting(job_id, platform, title, estimated_participants=num_speakers, url=url, user_id=session["user_id"])
    # worker kosong yang mengambilnya (join_worker_loop), frontend memantau /jobs/<id>
    try:
        join_queue.enqueue({
            "job_id": job_id, "platform": platform, "url": url, "name": name, "max_duration": max_duration,
            "title": title, "num_speakers": num_speakers,
        })
    except Exception as e:
        meetings_store.update_meeting(job_id, status="failed")
        print(f"[join] could not queue {job_id}: {e}")
        return jsonify({"error": "Antrean join tidak bisa dijangkau. Coba lagi sebentar lagi."}), 503

    return jsonify({"job_id": job_id})


@bp.post("/google/join")
@login_required
def google_join():
    return _join("google_meet", "Rapat Google Meet")


@bp.post("/zoom/join")
@login_required
def zoom_join():
    return _join("zoom", "Rapat Zoom")


@bp.get("/jobs/<job_id>")
@login_required
def job_status(job_id):
    record = meetings_store.get_meeting(job_id)
    # baris rapat selalu ada untuk sebuah job. None berarti rapat itu bukan milik user ini (RLS menyembunyikannya) atau sudah dihapus
    if record is None or not common.can_view_meeting(record):
        return jsonify({"error": "Job not found"}), 404
    job = join_queue.get_job(job_id)
    if job is None:
        return jsonify({"error": "Job not found"}), 404
    if job["status"] == "failed":
        return jsonify({"status": "failed", "error": job.get("error")})
    resp = {"status": job["status"]}  # queued | joining | recording | stopping | processing
    if job["status"] == "recording" and job.get("started_at"):
        resp["elapsed_seconds"] = int(time.time() - float(job["started_at"]))
    return jsonify(resp)


@bp.post("/jobs/<job_id>/stop")
@login_required
def job_stop(job_id):
    """Hentikan rekaman lebih awal. Yang sudah terekam tetap diproses seperti biasa."""
    record = meetings_store.get_meeting(job_id)
    if record is None or not common.can_view_meeting(record):
        return jsonify({"error": "Job not found or no longer recording"}), 404
    if not common.can_edit_meeting(record):
        return jsonify(common.NOT_OWNER[0]), common.NOT_OWNER[1]
    job = join_queue.get_job(job_id)
    if job is None or job["status"] not in ("queued", *join_queue.LIVE):
        return jsonify({"error": "Job not found or no longer recording"}), 404
    join_queue.request_stop(job_id)  # worker yang merekam membacanya, lihat join_worker_loop
    return jsonify({"status": "stopping"})


@bp.post("/upload")
@login_required
def upload():
    """Simpan rekaman yang tidak dibuat oleh bot lalu antrekan ke transkriber. Mengembalikan {meeting_id} untuk dipantau."""
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "file is required (multipart/form-data field 'file')"}), 400

    quota_error = common.check_meeting_quota(session["user_id"])
    if quota_error:
        return jsonify({"error": quota_error}), 402

    ext = Path(file.filename).suffix.lower()
    if ext not in UPLOAD_EXTENSIONS:
        return jsonify({"error": f"unsupported file type '{ext}', expected one of {sorted(UPLOAD_EXTENSIONS)}"}), 400

    # file disimpan lokal dulu (dipakai untuk memetakan waktu), lalu naik ke R2 sebelum diproses supaya Replicate bisa membacanya
    out_dir = Path(os.getenv("RECORDINGS_DIR", "recordings")) / "videos"
    out_dir.mkdir(parents=True, exist_ok=True)
    meeting_id = f"Upload_{uuid.uuid4().hex}"  # bukan jam: dua unggahan di detik yang sama akan berbagi satu rapat
    local_recording_path = str(out_dir / f"{meeting_id}{ext}")
    file.save(local_recording_path)

    num_speakers = request.form.get("num_speakers", type=int)  # opsional, diisi user

    # buat barisnya dulu supaya daftar menampilkan "Memproses..." selagi ini berjalan
    meetings_store.start_meeting(
        meeting_id, "upload", f"Upload: {file.filename}", estimated_participants=num_speakers, user_id=session["user_id"]
    )
    # durasi dibiarkan null, kita harus mendecode file lagi untuk mendapatkannya
    try:
        recording_key = storage.upload_recording(local_recording_path, meeting_id, keep_local=True)
        meetings_store.update_meeting(meeting_id, status="processing", recording=recording_key)
        job_queue.enqueue_transcription(meeting_id, recording_key, num_speakers)
    except Exception as e:
        print(f"[upload] {meeting_id} gagal disimpan: {e}")
        meetings_store.update_meeting(meeting_id, status="failed")
        return jsonify({"error": "Gagal menyimpan rekaman, coba unggah lagi."}), 503
    finally:
        try:
            os.remove(local_recording_path)
        except OSError:
            pass
    return jsonify({"meeting_id": meeting_id, "status": "processing"})
