from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text


async def get_user_profile(*, user_id: str, session: Any) -> dict[str, Any]:
    row = (
        await session.execute(
            text("SELECT id, email, name, role, created_at FROM users WHERE id = :id"),
            {"id": user_id},
        )
    ).first()
    if row is None:
        return {"found": False}
    return {
        "found": True,
        "user": {
            "id": str(row.id),
            "email": row.email,
            "name": row.name,
            "role": row.role,
            "created_at": row.created_at.isoformat(),
        },
    }


async def get_esim_status(*, user_id: str, session: Any) -> dict[str, Any]:
    rows = (
        await session.execute(
            text(
                "SELECT id, iccid, country, plan_name, data_limit_mb, data_used_mb, "
                "       activation_status, expired_at "
                "FROM esim_profiles WHERE user_id = :uid ORDER BY expired_at DESC NULLS LAST"
            ),
            {"uid": user_id},
        )
    ).all()
    profiles = []
    for r in rows:
        status = "expired" if _is_expired(r.expired_at) else r.activation_status
        profiles.append(
            {
                "id": str(r.id),
                "iccid": r.iccid,
                "country": r.country,
                "plan_name": r.plan_name,
                "data_limit_mb": r.data_limit_mb,
                "data_used_mb": r.data_used_mb,
                "data_remaining_mb": max(r.data_limit_mb - r.data_used_mb, 0),
                "activation_status": status,
                "expired_at": r.expired_at.isoformat() if r.expired_at else None,
            }
        )
    return {"count": len(profiles), "profiles": profiles}


def _is_expired(expired_at: Any) -> bool:
    if expired_at is None:
        return False
    if expired_at.tzinfo is None:
        expired_at = expired_at.replace(tzinfo=timezone.utc)
    return expired_at <= datetime.now(timezone.utc)


async def get_order_history(*, user_id: str, limit: int = 20, session: Any) -> dict[str, Any]:
    rows = (
        await session.execute(
            text(
                "SELECT id, plan_name, price, currency, payment_status, created_at "
                "FROM orders WHERE user_id = :uid "
                "ORDER BY created_at DESC LIMIT :lim"
            ),
            {"uid": user_id, "lim": limit},
        )
    ).all()
    return {
        "count": len(rows),
        "orders": [
            {
                "id": str(r.id),
                "plan_name": r.plan_name,
                "price": float(r.price),
                "currency": r.currency,
                "payment_status": r.payment_status,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


async def create_support_ticket(
    *,
    user_id: str,
    subject: str,
    description: str,
    priority: str = "normal",
    session: Any,
) -> dict[str, Any]:
    ticket_id = str(uuid.uuid4())
    await session.execute(
        text(
            "INSERT INTO support_tickets "
            "(id, user_id, subject, description, priority, status, created_at) "
            "VALUES (:id, :uid, :subj, :desc, :pri, 'open', NOW())"
        ),
        {
            "id": ticket_id,
            "uid": user_id,
            "subj": subject,
            "desc": description,
            "pri": priority,
        },
    )
    await session.commit()
    return {"ticket_id": ticket_id, "status": "open"}


async def update_user_preferences(
    *,
    user_id: str,
    preferences: dict[str, Any],
    session: Any,
) -> dict[str, Any]:
    await session.execute(
        text(
            "INSERT INTO user_preferences (user_id, prefs, updated_at) "
            "VALUES (:uid, CAST(:prefs AS JSONB), NOW()) "
            "ON CONFLICT (user_id) DO UPDATE SET "
            "  prefs = user_preferences.prefs || EXCLUDED.prefs, "
            "  updated_at = NOW()"
        ),
        {"uid": user_id, "prefs": json.dumps(preferences)},
    )
    await session.commit()
    return {"updated": True, "user_id": user_id, "applied_fields": list(preferences.keys())}
