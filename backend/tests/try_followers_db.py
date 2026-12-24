import os
import uuid
from datetime import datetime, timedelta

assert os.getenv("DATABASE_URL"), "isi DATABASE_URL dengan database sementara"

from pipeline import auth_store, db, meetings_store as ms  # noqa: E402

tag = uuid.uuid4().hex[:6]
u1 = auth_store.create_user(f"a{tag}@x.id", "password1", "A")["id"]
u2 = auth_store.create_user(f"b{tag}@x.id", "password1", "B")["id"]
url = f"https://us02web.zoom.us/j/{tag}"
m1 = f"m1{tag}"


def row(mid):
    return ms.get_meeting(mid)


ms.start_meeting(m1, "zoom", "Rapat Zoom", url=url, user_id=u1)
assert ms.find_meeting_by_url(url)["id"] == m1
f = ms.create_follower(row(m1), u2)
r = row(f)
assert r["source_meeting_id"] == m1 and r["user_id"] == u2 and r["status"] == "joining" and r["recording"] == ""
assert ms.find_follower(m1, u2) == f and [x["id"] for x in ms.list_followers(m1)] == [f]
assert ms.find_meeting_by_url(url)["id"] == m1

ms.update_meeting(m1, status="recording")
assert row(f)["status"] == "recording"

ms.update_meeting(m1, status="processing", recording=f"{m1}/recording.webm", duration_minutes=5.0, ended_at=datetime.now())
r = row(f)
assert (r["status"], r["recording"], r["duration_minutes"]) == ("processing", f"{m1}/recording.webm", 5.0)
assert ms.find_meeting_by_url(url)["id"] == m1

db.execute("UPDATE meetings SET ended_at = %s WHERE id = %s", (datetime.now() - timedelta(minutes=31), m1))
assert ms.find_meeting_by_url(url) is None

ms.update_meeting(m1, status="completed")
assert row(f)["status"] == "processing" and [x["id"] for x in ms.list_followers(m1)] == [f]
ms.update_meeting(f, status="completed")
assert ms.list_followers(m1) == []
ms.update_meeting(m1, status="processing")
assert row(f)["status"] == "completed"

assert ms.recording_refs(f"{m1}/recording.webm", m1) == 1 and ms.recording_refs(f"{m1}/recording.webm", f) == 1
ms.delete_meeting(m1)
assert row(f)["source_meeting_id"] is None and ms.recording_refs(f"{m1}/recording.webm", f) == 0

m2 = f"m2{tag}"
url2 = f"https://us02web.zoom.us/j/{tag}2"
ms.start_meeting(m2, "zoom", "Rapat Zoom", url=url2, user_id=u1)
f2 = ms.create_follower(row(m2), u2)
ms.update_meeting(m2, status="failed")
assert row(f2)["status"] == "failed" and ms.find_meeting_by_url(url2) is None

m3 = f"m3{tag}"
ms.start_meeting(m3, "zoom", "Rapat Zoom", url=f"{url}3", user_id=u1)
f3 = ms.create_follower(row(m3), u2)
ms.update_meeting(m3, status="limited", duration_minutes=10.0)
ms.update_meeting(m3, status="processing", duration_minutes=10.0)
since = datetime.now() - timedelta(days=1)
assert ms.recorded_minutes_since(u1, since) >= 10.0 and ms.recorded_minutes_since(u2, since) == 5.0
assert row(f3)["duration_minutes"] == 10.0
print("ok")
