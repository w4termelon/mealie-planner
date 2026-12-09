from fastapi import APIRouter

from . import controller_config, controller_plan
from .controller_group import router as group_router

household_router = APIRouter()
household_router.include_router(controller_config.router)
household_router.include_router(controller_plan.router)

__all__ = ["group_router", "household_router"]
