import hmac
import os
import uuid
from datetime import datetime

import requests
from flask import Blueprint, jsonify, request, session

from pipeline import auth_store, billing_store, mailer
from pipeline.xendit_client import create_subscription_session, deactivate_recurring_plan, get_saved_card

from . import common
from .common import login_required

bp = Blueprint("billing", __name__)


@bp.get("/billing/status")
@login_required
def billing_status():
    plan, inherited = billing_store.effective_plan(session["user_id"])
    return jsonify(
        {
            **billing_store.get_subscription(session["user_id"]),
            "plan": plan,
            "inherited_from_team": inherited,
            "weekly_quota": common.weekly_quota(session["user_id"]),
        }
    )


@bp.post("/billing/checkout")
@login_required
def billing_checkout():
    plan = (request.get_json(force=True) or {}).get("plan")
    if plan not in billing_store.PLAN_PRICES:
        return jsonify({"error": f"unknown plan '{plan}', expected one of {list(billing_store.PLAN_PRICES)}"}), 400

    user_id = session["user_id"]
    reference_id = f"{user_id}-{plan}-{uuid.uuid4().hex[:8]}"
    try:
        checkout_session = create_subscription_session(
            reference_id=reference_id,
            plan_amount=billing_store.PLAN_PRICES[plan],
            email=auth_store.get_user(user_id)["email"],
            origin=common.LOCAL_FRONTEND_URL,
            start=billing_store.paid_team_until(user_id),
        )
    except requests.RequestException as e:
        print(f"[billing] checkout Xendit gagal: {getattr(e.response, 'text', e)}")
        return jsonify({"error": "Gagal memulai checkout"}), 424

    billing_store.start_checkout(
        plan, checkout_session["payment_session_id"], account_id=user_id, plan_id=checkout_session.get("recurring_plan_id")
    )
    return jsonify({"components_sdk_key": checkout_session["components_sdk_key"]})


@bp.post("/billing/checkout/cancel")
@login_required
def billing_checkout_cancel():
    billing_store.clear_pending(session["user_id"])
    return jsonify(billing_store.get_subscription(session["user_id"]))


@bp.post("/billing/cancel")
@login_required
def billing_cancel():
    return stop_billing(session["user_id"]) or jsonify(billing_store.get_subscription(session["user_id"]))


def stop_billing(user_id):
    sub = billing_store.get_subscription(user_id)
    plan_id = sub.get("xendit_plan_id")
    if not plan_id or sub["cancel_at_period_end"]:
        return None
    try:
        deactivate_recurring_plan(plan_id)
    except requests.RequestException as e:
        print(f"[billing] failed to deactivate Xendit plan {plan_id}: {e}")
        return jsonify({"error": "Gagal menghentikan tagihan di Xendit, belum ada yang diubah. Coba lagi."}), 424
    billing_store.cancel_subscription(user_id)
    return None


@bp.get("/billing/card")
@login_required
def billing_card():
    sub = billing_store.get_subscription(session["user_id"])
    plan_id = sub.get("xendit_plan_id")
    if not plan_id or sub["plan"] == "free" or sub["cancel_at_period_end"]:
        return jsonify({"card": None})
    try:
        return jsonify({"card": get_saved_card(plan_id)})
    except requests.RequestException as e:
        print(f"[billing] gagal membaca kartu tersimpan: {e}")
        return jsonify({"card": None})


@bp.get("/billing/transactions")
@login_required
def billing_transactions():
    rows = billing_store.list_transactions(session["user_id"])
    return jsonify([{**r, "created_at": r["created_at"].isoformat()} for r in rows])


def _event_ref(event: dict) -> str:
    ref = (event.get("data") or {}).get("id") or event.get("created") or datetime.now().isoformat()
    return f"{event.get('event')}:{ref}"


def _email_payment_failed(account: dict):
    try:
        user = auth_store.get_user(account["id"])
        mailer.send_payment_failed_email(user["email"], user["name"], account["plan"], f"{common.LOCAL_FRONTEND_URL}/billing")
    except Exception as e:
        print(f"[billing] email gagal bayar tidak terkirim: {e}")


@bp.post("/billing/webhook")
def billing_webhook():
    token = request.headers.get("x-callback-token") or ""
    expected = os.environ.get("XENDIT_WEBHOOK_TOKEN") or ""
    if not expected or not hmac.compare_digest(token.encode(), expected.encode()):
        return jsonify({"error": "invalid webhook token"}), 401

    event = request.get_json(force=True) or {}
    print(f"[billing] webhook received: {event}")
    event_type = event.get("event")
    data = event.get("data", {})

    if event_type == "payment_session.completed":
        session_id = data.get("payment_session_id") or data.get("id")
        plan_id = data.get("recurring_plan_id")
        if session_id:
            user_id, old_plan_id = billing_store.activate_subscription(session_id, plan_id)
            if user_id:
                billing_store.record_activation(user_id, _event_ref(event), data.get("amount"))
            if old_plan_id:
                try:
                    deactivate_recurring_plan(old_plan_id)
                except requests.RequestException as e:
                    print(f"[billing] PERINGATAN: plan lama {old_plan_id} belum nonaktif, hentikan manual di Xendit: {e}")
    elif event_type == "recurring.cycle.succeeded":
        plan_id = data.get("recurring_plan_id") or data.get("plan_id")
        if plan_id:
            billing_store.extend_subscription(plan_id)
            billing_store.record_transaction(plan_id, "paid", _event_ref(event), data.get("amount"))
    elif event_type == "recurring.cycle.failed":
        plan_id = data.get("recurring_plan_id") or data.get("plan_id")
        if plan_id:
            account = billing_store.mark_past_due(plan_id)
            billing_store.record_transaction(plan_id, "failed", _event_ref(event), data.get("amount"))
            if account:
                _email_payment_failed(account)

    return jsonify({"received": True})
