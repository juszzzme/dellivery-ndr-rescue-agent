"""Per-brand config CRUD routes (G2): `GET /api/brands` & `PUT /api/brands/{brand_name}`."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.orchestrator_types import utc_now
from app.api.deps import DbSession
from app.api.schemas import BrandConfigOut, BrandConfigUpdate
from app.api.security import rate_limit_dependency
from app.db.models import BrandConfig
from app.safety.pii import sanitize_untrusted_field

brand_router = APIRouter(prefix="/api/brands", tags=["brands"])


async def ensure_default_brand(session: AsyncSession) -> BrandConfig:
    """Ensure the mandatory `'default'` fallback row exists in `brand_configs`."""
    row = (
        await session.execute(select(BrandConfig).where(BrandConfig.brand_name == "default"))
    ).scalar_one_or_none()
    if row is None:
        row = BrandConfig(brand_name="default")
        session.add(row)
        await session.commit()
        await session.refresh(row)
    return row


@brand_router.get("", response_model=list[BrandConfigOut])
async def list_brands(session: DbSession) -> list[BrandConfigOut]:
    """List all brand policies with `'default'` sorted first."""
    await ensure_default_brand(session)
    order_default_first = case((BrandConfig.brand_name == "default", 0), else_=1)
    rows = (
        (
            await session.execute(
                select(BrandConfig).order_by(order_default_first, BrandConfig.brand_name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [BrandConfigOut.model_validate(row) for row in rows]


@brand_router.put(
    "/{brand_name}",
    response_model=BrandConfigOut,
    dependencies=[Depends(rate_limit_dependency("ops"))],
)
async def upsert_brand(
    brand_name: str,
    req: BrandConfigUpdate,
    session: DbSession,
) -> BrandConfigOut:
    """Create or update a brand's tone, allowed actions, languages, and reminder cap (G2)."""
    clean_name = sanitize_untrusted_field(brand_name, max_len=80)
    if not clean_name:
        raise HTTPException(status_code=422, detail="brand_name must be non-empty")

    clean_tone = sanitize_untrusted_field(req.tone, max_len=80)
    clean_phone = req.escalation_phone.strip()
    if not clean_tone or not clean_phone:
        raise HTTPException(status_code=422, detail="tone and escalation_phone must be non-empty")

    deduped_actions = list(dict.fromkeys(req.allowed_actions))
    deduped_langs = list(dict.fromkeys(req.supported_languages))

    row = (
        await session.execute(select(BrandConfig).where(BrandConfig.brand_name == clean_name))
    ).scalar_one_or_none()
    if row is None:
        row = BrandConfig(
            brand_name=clean_name,
            tone=clean_tone,
            allowed_actions=deduped_actions,
            supported_languages=deduped_langs,
            max_reminders=req.max_reminders,
            escalation_phone=clean_phone,
            allow_voice_fallback=req.allow_voice_fallback,
            updated_at=utc_now(),
        )
        session.add(row)
    else:
        row.tone = clean_tone
        row.allowed_actions = deduped_actions
        row.supported_languages = deduped_langs
        row.max_reminders = req.max_reminders
        row.escalation_phone = clean_phone
        row.allow_voice_fallback = req.allow_voice_fallback
        row.updated_at = utc_now()

    await session.commit()
    await session.refresh(row)
    return BrandConfigOut.model_validate(row)
