import secrets
import uuid
from datetime import datetime, timedelta

from . import auth_store
from .db import execute, fetch_all, fetch_one, register_schema, system

_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS teams (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS team_invites (
    token TEXT PRIMARY KEY,
    team_id TEXT NOT NULL,
    email TEXT,
    created_by TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL,
    expires_at TIMESTAMP NOT NULL,
    used_at TIMESTAMP
);
"""
register_schema(_TABLE_SQL)

_INVITE_VALID_DAYS = 7


def _set_membership(user_id: str, team_id: str | None, role: str | None) -> None:
    execute("UPDATE users SET team_id = %s, team_role = %s WHERE id = %s", (team_id, role, user_id))


def get_team(team_id: str) -> dict | None:
    row = fetch_one("SELECT * FROM teams WHERE id = %s", (team_id,))
    if row is None:
        return None
    row["created_at"] = row["created_at"].strftime("%Y-%m-%dT%H:%M:%S")
    return row


def list_members(team_id: str) -> list[dict]:
    rows = fetch_all("SELECT id, name, email, team_role, created_at FROM users WHERE team_id = %s ORDER BY created_at", (team_id,))
    return [{**r, "created_at": r["created_at"].strftime("%Y-%m-%dT%H:%M:%S")} for r in rows]


def create_team(name: str, owner_id: str) -> dict:
    team_id = uuid.uuid4().hex
    record = {"id": team_id, "name": name.strip(), "owner_id": owner_id, "created_at": datetime.now()}

    execute("INSERT INTO teams (id, name, owner_id, created_at) VALUES (%(id)s, %(name)s, %(owner_id)s, %(created_at)s)", record)
    _set_membership(owner_id, team_id, "admin")
    return get_team(team_id)


def rename_team(team_id: str, name: str) -> None:
    execute("UPDATE teams SET name = %s WHERE id = %s", (name.strip(), team_id))


def create_invite(team_id: str, created_by: str, email: str | None = None) -> dict:
    token = secrets.token_urlsafe(24)
    record = {
        "token": token,
        "team_id": team_id,
        "email": email.strip().lower() if email else None,
        "created_by": created_by,
        "created_at": datetime.now(),
        "expires_at": datetime.now() + timedelta(days=_INVITE_VALID_DAYS),
    }

    execute(
        "INSERT INTO team_invites (token, team_id, email, created_by, created_at, expires_at) "
        "VALUES (%(token)s, %(team_id)s, %(email)s, %(created_by)s, %(created_at)s, %(expires_at)s)",
        record,
    )
    return record


@system()
def get_invite(token: str) -> dict | None:
    return fetch_one("SELECT * FROM team_invites WHERE token = %s AND used_at IS NULL AND expires_at > %s", (token, datetime.now()))


@system()
def accept_invite(token: str, user_id: str) -> dict | None:
    invite = get_invite(token)
    if invite is None:
        return None

    execute("UPDATE team_invites SET used_at = %s WHERE token = %s", (datetime.now(), token))
    _set_membership(user_id, invite["team_id"], "member")
    return get_team(invite["team_id"])


@system()
def remove_member(user_id: str) -> None:
    user = auth_store.get_user(user_id)
    team_id = user["team_id"] if user else None
    _set_membership(user_id, None, None)
    execute("UPDATE meetings SET shared_with_team = FALSE WHERE user_id = %s", (user_id,))
    if team_id and not list_members(team_id):
        execute("DELETE FROM teams WHERE id = %s", (team_id,))


def set_role(user_id: str, team_id: str, role: str) -> None:
    _set_membership(user_id, team_id, role)
