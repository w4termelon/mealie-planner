from datetime import date
from functools import cached_property
from typing import Annotated

from fastapi import HTTPException, Query

from mealie.planner.repos import PlannerRepos
from mealie.planner.schemas import PlanDayOut, PlannerFilters
from mealie.planner.services.plan_service import PlanService
from mealie.routes._base.base_controllers import BaseUserController
from mealie.routes._base.controller import controller
from mealie.routes._base.routers import UserAPIRouter
from mealie.schema.recipe.recipe import RecipeSummary
from mealie.schema.smart_planner.smart_planner import PlanDayPatch, PlanGenerateRequest, PlanRange, check_range

router = UserAPIRouter(prefix="/households/smart-planner", tags=["Households: Smart Planner"])


@controller(router)
class PlannerPlanController(BaseUserController):
    @cached_property
    def service(self) -> PlanService:
        prepos = PlannerRepos(self.session, self.group_id, self.household_id)
        prepos.add_household_members()
        return PlanService(prepos, self.repos, self.user, self.locale_config.key)

    @router.get("/plan", response_model=list[PlanDayOut])
    def get_plan(self, start: date = Query(alias="from"), end: date = Query(alias="to")):
        try:
            check_range(start, end)
        except ValueError as e:
            raise HTTPException(422, detail=str(e)) from e
        return self.service.get(start, end)

    @router.post("/plan/generate", response_model=list[PlanDayOut])
    def generate(self, data: PlanGenerateRequest):
        return self.service.generate(data.start, data.end, data.filters, data.seed)

    @router.post("/plan/shuffle", response_model=list[PlanDayOut])
    def shuffle(self, data: PlanRange):
        return self.service.shuffle(data.start, data.end)

    @router.patch("/plan/{day}", response_model=PlanDayOut)
    def patch_day(self, day: date, data: PlanDayPatch):
        return self.service.patch_day(day, data.recipe_id, data.locked, data.note)

    @router.get("/plan/{day}/suggestions", response_model=list[RecipeSummary])
    def suggestions(self, day: date, filters: Annotated[PlannerFilters, Query()], limit: int = Query(20, ge=1, le=100)):
        return self.service.suggestions(day, filters, limit)

    @router.get("/recipes/search", response_model=list[RecipeSummary])
    def search(self, filters: Annotated[PlannerFilters, Query()]):
        return self.service.search(filters)
