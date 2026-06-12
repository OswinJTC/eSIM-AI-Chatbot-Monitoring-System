from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class MarketplaceService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def products(self) -> dict:
        rows = (
            await self._session.execute(
                text(
                    """
                    SELECT id, country, plan_name, data_limit_mb, duration_days,
                           price, currency, is_active, created_at, updated_at
                    FROM esim_products
                    WHERE is_active = TRUE
                    ORDER BY country, data_limit_mb, duration_days
                    """
                )
            )
        ).mappings().all()
        return {"products": [self._public(row) for row in rows]}

    async def account(self, user: dict) -> dict:
        user_id = user["sub"]
        order_rows = (
            await self._session.execute(
                text(
                    """
                    SELECT id, plan_name, price, currency, payment_status, created_at
                    FROM orders
                    WHERE user_id = :user_id
                    ORDER BY created_at DESC
                    """
                ),
                {"user_id": user_id},
            )
        ).mappings().all()
        profile_rows = (
            await self._session.execute(
                text(
                    """
                    SELECT id, iccid, country, plan_name, data_limit_mb, data_used_mb,
                           activation_status, expired_at
                    FROM esim_profiles
                    WHERE user_id = :user_id
                    ORDER BY expired_at DESC NULLS LAST, country
                    """
                ),
                {"user_id": user_id},
            )
        ).mappings().all()
        return {
            "orders": [self._public(row) for row in order_rows],
            "profiles": [self._profile(row) for row in profile_rows],
        }

    async def purchase(self, user: dict, product_id: str) -> dict:
        product = (
            await self._session.execute(
                text(
                    """
                    SELECT id, country, plan_name, data_limit_mb, duration_days,
                           price, currency
                    FROM esim_products
                    WHERE id = :product_id AND is_active = TRUE
                    """
                ),
                {"product_id": product_id},
            )
        ).mappings().first()
        if product is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "product not found")

        now = datetime.now(timezone.utc)
        order_id = str(uuid.uuid4())
        profile_id = str(uuid.uuid4())
        iccid = self._iccid()
        expires_at = now + timedelta(days=int(product["duration_days"]))
        display_name = f"{product['plan_name']} {product['country']}"

        order = (
            await self._session.execute(
                text(
                    """
                    INSERT INTO orders
                      (id, user_id, plan_name, price, currency, payment_status, created_at)
                    VALUES
                      (:id, :user_id, :plan_name, :price, :currency, 'paid', :created_at)
                    RETURNING id, plan_name, price, currency, payment_status, created_at
                    """
                ),
                {
                    "id": order_id,
                    "user_id": user["sub"],
                    "plan_name": display_name,
                    "price": product["price"],
                    "currency": product["currency"],
                    "created_at": now,
                },
            )
        ).mappings().one()
        profile = (
            await self._session.execute(
                text(
                    """
                    INSERT INTO esim_profiles
                      (id, user_id, iccid, country, plan_name, data_limit_mb,
                       data_used_mb, activation_status, expired_at)
                    VALUES
                      (:id, :user_id, :iccid, :country, :plan_name, :data_limit_mb,
                       0, 'active', :expired_at)
                    RETURNING id, iccid, country, plan_name, data_limit_mb, data_used_mb,
                              activation_status, expired_at
                    """
                ),
                {
                    "id": profile_id,
                    "user_id": user["sub"],
                    "iccid": iccid,
                    "country": product["country"],
                    "plan_name": product["plan_name"],
                    "data_limit_mb": product["data_limit_mb"],
                    "expired_at": expires_at,
                },
            )
        ).mappings().one()
        await self._session.commit()
        return {"order": self._public(order), "profile": self._profile(profile)}

    @staticmethod
    def _iccid() -> str:
        return "89" + "".join(str(uuid.uuid4().int % 10) for _ in range(17))

    @staticmethod
    def _public(row: Any) -> dict:
        out = {}
        for key, value in dict(row).items():
            if hasattr(value, "isoformat"):
                out[key] = value.isoformat()
            elif key.endswith("id") and value is not None:
                out[key] = str(value)
            elif key == "price":
                out[key] = float(value)
            else:
                out[key] = value
        return out

    @classmethod
    def _profile(cls, row: Any) -> dict:
        out = cls._public(row)
        out["data_remaining_mb"] = max(out["data_limit_mb"] - out["data_used_mb"], 0)
        if cls._is_expired(row.expired_at):
            out["activation_status"] = "expired"
        return out

    @staticmethod
    def _is_expired(expired_at: Any) -> bool:
        if expired_at is None:
            return False
        if expired_at.tzinfo is None:
            expired_at = expired_at.replace(tzinfo=timezone.utc)
        return expired_at <= datetime.now(timezone.utc)
