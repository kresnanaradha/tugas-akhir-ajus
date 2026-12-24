import json
import os
import socket
import time

from pipeline.job_queue import _get_client

WORKER_ID = os.getenv("WORKER_ID", socket.gethostname())
PLATFORMS = [p.strip() for p in os.getenv("WORKER_PLATFORMS", "google_meet,zoom").split(",") if p.strip()]
MAX_WAIT_S = float(os.getenv("JOIN_QUEUE_MAX_WAIT_SECONDS", "600"))
LIVE = ("joining", "recording", "stopping")
_JOB_TTL_S = 6 * 3600
_WORKER_TTL_S = 15
google_expired = False


def active_platforms() -> list[str]:
    return [p for p in PLATFORMS if not (p == "google_meet" and google_expired)]


def _queue_key(platform: str) -> str:
    return f"notulis:join_jobs:{platform}"


def _job_key(job_id: str) -> str:
    return f"notulis:job:{job_id}"


def _stop_key(job_id: str) -> str:
    return f"notulis:job_stop:{job_id}"


def _worker_key(worker_id: str) -> str:
    return f"notulis:worker:{worker_id}"


def enqueue(job: dict) -> None:
    client = _get_client()
    job = {**job, "enqueued_at": time.time()}
    client.hset(_job_key(job["job_id"]), mapping={"status": "queued", "error": "", "worker": "", "started_at": ""})
    client.expire(_job_key(job["job_id"]), _JOB_TTL_S)
    client.rpush(_queue_key(job["platform"]), json.dumps(job))


def claim(timeout: int = 5) -> dict | None:
    platforms = active_platforms()
    if not platforms:
        time.sleep(timeout)
        return None
    got = _get_client().blpop([_queue_key(p) for p in platforms], timeout)
    return json.loads(got[1]) if got else None


def set_job(job_id: str, **fields) -> None:
    client = _get_client()
    client.hset(_job_key(job_id), mapping={k: "" if v is None else v for k, v in fields.items()})
    client.expire(_job_key(job_id), _JOB_TTL_S)


def get_job(job_id: str) -> dict | None:
    client = _get_client()
    job = client.hgetall(_job_key(job_id))
    if not job:
        return None
    if job.get("status") in LIVE and job.get("worker") and not client.exists(_worker_key(job["worker"])):
        job.update(status="failed", error="Worker perekam berhenti di tengah rapat")
    return job


def orphans(include_self: bool = False) -> list[str]:
    client = _get_client()
    found = []
    for key in client.scan_iter("notulis:job:*"):
        job = client.hgetall(key)
        worker = job.get("worker")
        if job.get("status") in LIVE and worker and (
            not client.exists(_worker_key(worker)) or (include_self and worker == WORKER_ID)
        ):
            found.append(key.split(":", 2)[2])
    return found


def finish(job_id: str) -> None:
    _get_client().delete(_job_key(job_id), _stop_key(job_id))


def request_stop(job_id: str) -> None:
    _get_client().set(_stop_key(job_id), 1, ex=_JOB_TTL_S)


def stop_requested(job_id: str) -> bool:
    return bool(_get_client().exists(_stop_key(job_id)))


def heartbeat(busy: bool) -> None:
    info = {"platforms": active_platforms(), "busy": busy, "google_expired": google_expired}
    _get_client().set(_worker_key(WORKER_ID), json.dumps(info), ex=_WORKER_TTL_S)


def workers() -> list[dict]:
    client = _get_client()
    found = []
    for key in client.scan_iter("notulis:worker:*"):
        raw = client.get(key)
        if raw:
            found.append({"id": key.split(":", 2)[2], **json.loads(raw)})
    return found


def queue_lengths() -> dict:
    client = _get_client()
    return {p: client.llen(_queue_key(p)) for p in ("google_meet", "zoom")}


def has_worker(platform: str) -> bool:
    return any(platform in w["platforms"] for w in workers())
