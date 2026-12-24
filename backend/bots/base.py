import base64
import os
import threading
import time
import uuid
from pathlib import Path

from . import audio_backup

_RECORD_JS = """
async ({ secretId, mimeType }) => {
  document.title = secretId;
  const stream = await navigator.mediaDevices.getDisplayMedia({
    video: true,
    audio: { autoGainControl: false, echoCancellation: false, noiseSuppression: false },
    preferCurrentTab: true,
  });
  console.log('[notulis] got stream, tracks:', stream.getTracks().map((t) => `${t.kind}:${t.readyState}:${t.enabled}`).join(','));
  const recorder = new MediaRecorder(stream, { mimeType });
  recorder.addEventListener('error', (e) => console.error('[notulis] MediaRecorder error:', e.error));
  let chunkChain = Promise.resolve();
  recorder.ondataavailable = (e) => {
    if (!e.data.size) return;
    const blob = e.data;
    chunkChain = chunkChain.then(async () => {
      try {
        const buf = await blob.arrayBuffer();
        const bytes = new Uint8Array(buf);
        let binary = '';
        const CHUNK = 0x8000;
        for (let i = 0; i < bytes.length; i += CHUNK) {
          binary += String.fromCharCode.apply(null, bytes.subarray(i, i + CHUNK));
        }
        await window.sendChunk(secretId, btoa(binary));
      } catch (err) {
        console.error('[notulis] sendChunk failed:', err);
      }
    });
  };
  window.__notulisLastSound = Date.now();
  const track = stream.getAudioTracks()[0];
  if (track) {
    const ctx = new AudioContext({ sampleRate: 8000, latencyHint: 'playback' });
    const analyser = ctx.createAnalyser();
    ctx.createMediaStreamSource(new MediaStream([track])).connect(analyser);
    const buf = new Float32Array(analyser.fftSize);
    setInterval(() => {
      if (ctx.state !== 'running') { ctx.resume(); window.__notulisLastSound = Date.now(); return; }
      analyser.getFloatTimeDomainData(buf);
      let sum = 0;
      for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
      if (Math.sqrt(sum / buf.length) > 0.003) window.__notulisLastSound = Date.now();
    }, 1000);
  }
  recorder.start(2000);
  window.__notulisRecorder = { recorder, stream, getChunkChain: () => chunkChain };
}
"""

_STOP_JS = """
() => new Promise((resolve) => {
  const r = window.__notulisRecorder;
  if (!r || r.recorder.state === 'inactive') { resolve(); return; }
  r.recorder.addEventListener('stop', async () => {
    await r.getChunkChain();
    resolve();
  }, { once: true });
  r.recorder.stop();
  r.stream.getTracks().forEach(t => t.stop());
})
"""


_STATE_CHECK_EVERY_S = 3
_ALONE_STOP_S = float(os.getenv("EMPTY_MEETING_MINUTES", "10")) * 60 or float("inf")
_SILENCE_STOP_S = float(os.getenv("SILENCE_MINUTES", "30")) * 60 or float("inf")


class MeetBotBase:
    MIME_TYPE = "video/webm;codecs=vp8,opus"

    def __init__(self, url: str, name: str, max_duration_min: float | None, on_status_change=None):
        self.url = url
        self.name = name
        self.max_duration_min = max_duration_min
        self.secret_id = uuid.uuid4().hex
        self.page = None
        self._chunk_count = 0
        self.status = "joining"
        self.record_started_at: float | None = None
        self.record_ended_at: float | None = None
        self.stop_event = threading.Event()
        self._on_status_change = on_status_change

    def _set_status(self, status: str) -> None:
        self.status = status
        if self._on_status_change:
            try:
                self._on_status_change(status)
            except Exception as e:
                print(f"[status] on_status_change callback failed: {e}")

    def join(self) -> str:
        raise NotImplementedError

    def _silent_for(self) -> float:
        try:
            v = self.page.evaluate("() => (Date.now() - window.__notulisLastSound) / 1000")
            return v if isinstance(v, (int, float)) else 0.0
        except Exception:
            return 0.0

    def meeting_state(self) -> str:
        return "active"

    def _safe_meeting_state(self) -> str:
        try:
            return self.meeting_state()
        except Exception:
            return "active"

    def record(self) -> str:
        out_dir = Path(os.getenv("RECORDINGS_DIR", "recordings")) / "videos"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{self.__class__.__name__}_{int(time.time())}.webm"

        out_file = open(out_path, "wb")
        backup = None

        def on_chunk(secret_id: str, b64data: str):
            if secret_id != self.secret_id or out_file.closed:
                return
            out_file.write(base64.b64decode(b64data))
            out_file.flush()
            self._chunk_count += 1

        try:
            self.page.expose_function("sendChunk", on_chunk)
            self.page.bring_to_front()
            self.page.mouse.click(5, 5)
            self.page.wait_for_timeout(300)
            backup = audio_backup.start(out_path.with_suffix(".backup.ogg"))
            self.page.evaluate(_RECORD_JS, {"secretId": self.secret_id, "mimeType": self.MIME_TYPE})

            self._set_status("recording")
            self.record_started_at = time.time()
            deadline = self.record_started_at + self.max_duration_min * 60 if self.max_duration_min else float("inf")
            last_check = 0.0
            ended_hits = 0
            alone_since = None
            while time.time() < deadline and not self.stop_event.is_set():
                time.sleep(1)
                now = time.time()
                if now - last_check < _STATE_CHECK_EVERY_S:
                    continue
                last_check = now
                state = self._safe_meeting_state()
                ended_hits = ended_hits + 1 if state == "ended" else 0
                if ended_hits >= 2:
                    print("[record] meeting ended, stopping early")
                    break
                alone_since = (alone_since or now) if state == "alone" else None
                if alone_since and now - alone_since >= _ALONE_STOP_S:
                    print(f"[record] alone in the meeting for {int(now - alone_since)}s, stopping early")
                    break
                silent_for = self._silent_for()
                if silent_for >= _SILENCE_STOP_S:
                    print(f"[record] no sound for {int(silent_for)}s, stopping early")
                    break
            else:
                if not self.stop_event.is_set():
                    print(f"[record] time cap of {self.max_duration_min} min reached, stopping")

            self.record_ended_at = time.time()
            self._set_status("stopping")
            self.page.evaluate(_STOP_JS)
        finally:
            print(f"[record] {self._chunk_count} chunks received")
            out_file.close()
            try:
                audio_backup.finish(backup, out_path, self.record_started_at)
            except Exception as e:
                print(f"[audio_backup] unexpected error, original kept: {e}")

        return str(out_path)
