"""Root API v1 router aggregator."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.ai import router as ai_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.auth import router as auth_router
from app.api.v1.automations import router as automations_router
from app.api.v1.billing import router as billing_router
from app.api.v1.customers import router as customers_router
from app.api.v1.employees import router as employees_router
from app.api.v1.health import router as health_router
from app.api.v1.inventory import router as inventory_router
from app.api.v1.operations import router as operations_router
from app.api.v1.organizations import router as organizations_router
from app.api.v1.pos import router as pos_router
from app.api.v1.telegram import router as telegram_router
from app.api.v1.vision import router as vision_router
from app.api.v1.whatsapp import router as whatsapp_router
from app.api.v1.workforce_equipment import router as workforce_equipment_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(organizations_router)
api_v1_router.include_router(employees_router)
api_v1_router.include_router(operations_router)
api_v1_router.include_router(pos_router)
api_v1_router.include_router(inventory_router)
api_v1_router.include_router(workforce_equipment_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(ai_router)
api_v1_router.include_router(automations_router)
api_v1_router.include_router(customers_router)
api_v1_router.include_router(vision_router)
api_v1_router.include_router(billing_router)
api_v1_router.include_router(whatsapp_router)
api_v1_router.include_router(telegram_router)
