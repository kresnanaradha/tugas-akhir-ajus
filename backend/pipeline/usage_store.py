from datetime import datetime

from .db import execute, fetch_all, fetch_one, register_schema

_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS api_usage (
    id SERIAL PRIMARY KEY,
    meeting_id TEXT,
    call_type TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL,
    completion_tokens INTEGER NOT NULL,
    created_at TIMESTAMP NOT NULL
);
"""
register_schema(_TABLE_SQL)
register_schema(
    """
CREATE TABLE IF NOT EXISTS replicate_usage (
    id SERIAL PRIMARY KEY,
    meeting_id TEXT,
    gpu_seconds REAL NOT NULL,
    created_at TIMESTAMP NOT NULL
);
"""
)

GPU_USD_PER_SECOND = 0.000975

_PRICING_PER_1M_USD = {
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
}


def log_usage(meeting_id: str | None, call_type: str, model: str, usage) -> None:
    execute(
        "INSERT INTO api_usage (meeting_id, call_type, model, prompt_tokens, completion_tokens, created_at) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (meeting_id, call_type, model, usage.prompt_tokens, usage.completion_tokens, datetime.now()),
    )


def log_gpu(meeting_id: str | None, gpu_seconds: float) -> None:
    execute(
        "INSERT INTO replicate_usage (meeting_id, gpu_seconds, created_at) VALUES (%s, %s, %s)",
        (meeting_id, gpu_seconds, datetime.now()),
    )


def gpu_cost() -> dict:
    row = fetch_one("SELECT COALESCE(SUM(gpu_seconds), 0) AS seconds, COUNT(*) AS n, MIN(created_at) AS since FROM replicate_usage")
    seconds, count, since = row["seconds"], row["n"], row["since"]
    return {
        "total_usd": round(float(seconds) * GPU_USD_PER_SECOND, 4),
        "call_count": count,
        "since": since.strftime("%Y-%m-%dT%H:%M:%S") if since else None,
    }


def total_cost() -> dict:
    rows = fetch_all(
        "SELECT model, SUM(prompt_tokens) AS pt, SUM(completion_tokens) AS ct, "
        "COUNT(*) AS n, MIN(created_at) AS since FROM api_usage GROUP BY model"
    )
    total_usd = 0.0
    call_count = 0
    since = None
    for row in rows:
        pricing = _PRICING_PER_1M_USD.get(row["model"], {"input": 0, "output": 0})
        total_usd += (row["pt"] or 0) / 1_000_000 * pricing["input"] + (row["ct"] or 0) / 1_000_000 * pricing["output"]
        call_count += row["n"]
        if row["since"] and (since is None or row["since"] < since):
            since = row["since"]
    return {
        "total_usd": round(total_usd, 4),
        "call_count": call_count,
        "since": since.strftime("%Y-%m-%dT%H:%M:%S") if since else None,
    }
