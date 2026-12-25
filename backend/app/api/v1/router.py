"""Versioned API routes."""

from fastapi import APIRouter

from backend.app.api.v1.customers import router as customers_router
from backend.app.api.v1.dashboard import router as dashboard_router
from backend.app.api.v1.etl import router as etl_router
from backend.app.api.v1.health import router as health_router
from backend.app.api.v1.models import router as models_router
from backend.app.api.v1.network import router as network_router
from backend.app.api.v1.prediction_jobs import router as prediction_jobs_router

router = APIRouter()
router.include_router(health_router, tags=["health"])
router.include_router(dashboard_router)
router.include_router(etl_router)
router.include_router(models_router)
router.include_router(customers_router)
router.include_router(network_router)
router.include_router(prediction_jobs_router)
