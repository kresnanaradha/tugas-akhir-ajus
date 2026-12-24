import os
import threading

bind = "0.0.0.0:5050"
workers = 1
worker_class = "gthread"
threads = int(os.getenv("GUNICORN_THREADS", "16"))
timeout = 120
accesslog = "-"


def post_worker_init(worker):
    if os.getenv("RECORDER", "1") != "0":
        import join_worker

        threading.Thread(target=join_worker.join_worker_loop, daemon=True).start()
