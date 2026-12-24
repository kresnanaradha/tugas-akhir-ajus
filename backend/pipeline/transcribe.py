from . import replicate_transcribe


def transcribe(local_recording_path: str, meeting_id: str, num_speakers: int | None = None, recording_key: str | None = None) -> str:
    if not recording_key:
        raise RuntimeError("Transkripsi butuh rekaman di R2 (recording_key kosong)")
    return replicate_transcribe.transcribe(local_recording_path, meeting_id, recording_key, num_speakers)
