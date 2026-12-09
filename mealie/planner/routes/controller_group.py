from functools import cached_property

from fastapi import HTTPException

from mealie.planner import schemas as s
from mealie.planner.repos import PlannerRepos
from mealie.routes._base.base_controllers import BaseUserController
from mealie.routes._base.controller import controller
from mealie.routes._base.permissions import Perm, not_found, require
from mealie.routes._base.routers import UserAPIRouter

router = UserAPIRouter(prefix="/groups/smart-planner", tags=["Groups: Smart Planner"])

ORGANIZE = [require(Perm.GROUP_ORGANIZE)]


@controller(router)
class PlannerGroupController(BaseUserController):
    @cached_property
    def planner(self) -> PlannerRepos:
        return PlannerRepos(self.session, self.group_id, self.household_id)

    @router.get("/tag-dimensions", response_model=list[s.PlannerTagDimensionOut])
    def get_tag_dimensions(self):
        return self.planner.tag_dimensions.get_all()

    @router.put("/tag-dimensions", response_model=list[s.PlannerTagDimensionOut], dependencies=ORGANIZE)
    def put_tag_dimensions(self, data: list[s.PlannerTagDimensionCreate]):
        """Replaces the group's tag to dimension assignments."""
        if len({d.tag_id for d in data}) != len(data):
            raise HTTPException(422, detail="A tag can have only one dimension.")
        for d in data:
            if not self.repos.tags.get_one(d.tag_id):
                raise not_found("Tag not found.")

        repo = self.planner.tag_dimensions
        repo.delete_many([d.id for d in repo.get_all()])
        return [repo.create(s.PlannerTagDimensionSave(**d.model_dump(), group_id=self.group_id)) for d in data]

    @router.get("/recipe-profiles", response_model=list[s.PlannerRecipeProfileOut])
    def get_recipe_profiles(self):
        return self.planner.recipe_profiles.get_all()

    @router.put("/recipe-profiles", response_model=list[s.PlannerRecipeProfileOut], dependencies=ORGANIZE)
    def put_recipe_profiles(self, data: list[s.PlannerRecipeProfileCreate]):
        """Upserts profiles by recipe; recipes not in the list keep theirs."""
        repo = self.planner.recipe_profiles
        existing = {p.recipe_id: p.id for p in repo.get_all()}
        out = []
        for p in data:
            if not self.repos.recipes.get_one(p.recipe_id, "id"):
                raise not_found("Recipe not found.")
            save = s.PlannerRecipeProfileSave(**p.model_dump(), group_id=self.group_id)
            out.append(repo.update(existing[p.recipe_id], save) if p.recipe_id in existing else repo.create(save))
        return out
