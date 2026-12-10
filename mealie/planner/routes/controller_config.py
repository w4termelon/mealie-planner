import asyncio
from datetime import date, timedelta
from functools import cached_property
from typing import Any

from fastapi import HTTPException, Query
from pydantic import UUID4

from mealie.db.models.users.users import User
from mealie.planner import schemas as s
from mealie.planner.engine.classify import rule_dates
from mealie.planner.engine.types import EatOutRule
from mealie.planner.repos import PlannerRepos
from mealie.planner.services.ai_mood import mood_candidates, rank_for_mood
from mealie.planner.services.plan_service import PlanService
from mealie.planner.services.today import planner_today
from mealie.routes._base.base_controllers import BaseUserController
from mealie.routes._base.controller import controller
from mealie.routes._base.permissions import Perm, not_found, require
from mealie.routes._base.routers import UserAPIRouter
from mealie.services.openai.openai import OpenAIService

router = UserAPIRouter(prefix="/households/smart-planner", tags=["Households: Smart Planner"])

MANAGE = [require(Perm.HOUSEHOLD_MANAGE)]


def _unprocessable(message: str) -> HTTPException:
    return HTTPException(422, detail=message)


@controller(router)
class PlannerConfigController(BaseUserController):
    @cached_property
    def planner(self) -> PlannerRepos:
        planner = PlannerRepos(self.session, self.group_id, self.household_id)
        planner.add_household_members()
        return planner

    def on_config_changed(self, from_day: date) -> None:
        """Called after every config write with the earliest date it affects: re-plans the stored plan from there.

        The write is already saved, so a failed recalculation is logged and never fails the request (Ruling 13).
        """
        PlanService(self.planner, self.repos, self.user, self.locale_config.key).recalculate_quietly(from_day)

    @property
    def _scope(self) -> dict[str, Any]:
        return {"group_id": self.group_id, "household_id": self.household_id}

    # helpers
    def _one(self, repo, item_id):
        if not (item := repo.get_one(item_id)):
            raise not_found("Not found.")
        return item

    def _member(self, member_id: UUID4):
        return self._one(self.planner.members, member_id)

    def _check_account(self, data: s.PlannerMemberCreate, member_id: UUID4 | None = None) -> None:
        """A member's linked account must be a user of this household, linked to no other member."""
        if data.user_id is None:
            return
        user = self.session.get(User, data.user_id)
        if user is None or user.household_id != self.household_id:
            raise _unprocessable("The linked account must belong to this household.")
        if any(m.user_id == data.user_id and m.id != member_id for m in self.planner.members.get_all()):
            raise _unprocessable("Another member is already linked to this account.")

    def _check_keeps_account(self, member: s.PlannerMemberOut, user_id: UUID4 | None = None) -> None:
        """A member linked to an account of this household stays linked: it would be added again at once."""
        if member.user_id and member.user_id != user_id and member.user_id in self.planner.household_accounts():
            raise _unprocessable("Members linked to an account of this household stay linked. Switch them off instead.")

    def _tag(self, tag_id: UUID4) -> None:
        if not self.repos.tags.get_one(tag_id):
            raise not_found("Tag not found.")

    def _create(self, repo, save_cls, data, **extra):
        return repo.create(save_cls(**data.model_dump(), **self._scope, **extra))

    def _update(self, repo, save_cls, item_id, data, **extra):
        self._one(repo, item_id)
        return repo.update(item_id, save_cls(**data.model_dump(), **self._scope, **extra))

    def _delete(self, repo, item_id):
        self._one(repo, item_id)
        return repo.delete(item_id)

    # settings
    @router.get("/settings", response_model=s.PlannerHouseholdSettingsOut)
    def get_settings(self):
        if existing := self.planner.settings.get_all(limit=1):
            return existing[0]
        return self._create(self.planner.settings, s.PlannerHouseholdSettingsSave, s.PlannerHouseholdSettingsCreate())

    @router.put("/settings", response_model=s.PlannerHouseholdSettingsOut, dependencies=MANAGE)
    def put_settings(self, data: s.PlannerHouseholdSettingsCreate):
        current = self.get_settings()
        out = self._update(self.planner.settings, s.PlannerHouseholdSettingsSave, current.id, data)
        self.on_config_changed(planner_today())
        return out

    # members
    def _detail(self, member: s.PlannerMemberOut, prefs: list[s.PlannerMemberPreferenceOut]) -> s.PlannerMemberDetail:
        mine = [s.PlannerPreferenceItem(tag_id=p.tag_id, level=p.level) for p in prefs if p.member_id == member.id]
        return s.PlannerMemberDetail(**member.model_dump(), preferences=mine)

    @router.get("/members", response_model=list[s.PlannerMemberDetail])
    def get_members(self):
        prefs = self.planner.preferences.get_all()
        return [self._detail(m, prefs) for m in self.planner.members.get_all()]

    @router.post("/members", response_model=s.PlannerMemberDetail, status_code=201, dependencies=MANAGE)
    def create_member(self, data: s.PlannerMemberCreate):
        self._check_account(data)
        out = self._create(self.planner.members, s.PlannerMemberSave, data)
        self.on_config_changed(planner_today())
        return self._detail(out, [])

    @router.get("/members/{member_id}", response_model=s.PlannerMemberDetail)
    def get_member(self, member_id: UUID4):
        return self._detail(self._member(member_id), self.planner.preferences.get_all())

    @router.put("/members/{member_id}", response_model=s.PlannerMemberDetail, dependencies=MANAGE)
    def update_member(self, member_id: UUID4, data: s.PlannerMemberCreate):
        self._check_keeps_account(self._member(member_id), data.user_id)
        self._check_account(data, member_id)
        out = self._update(self.planner.members, s.PlannerMemberSave, member_id, data)
        self.on_config_changed(planner_today())
        return self._detail(out, self.planner.preferences.get_all())

    @router.delete("/members/{member_id}", response_model=s.PlannerMemberOut, dependencies=MANAGE)
    def delete_member(self, member_id: UUID4):
        self._check_keeps_account(self._member(member_id))
        out = self._delete(self.planner.members, member_id)
        self.on_config_changed(planner_today())
        return out

    @router.put("/members/{member_id}/preferences", response_model=s.PlannerMemberDetail, dependencies=MANAGE)
    def put_preferences(self, member_id: UUID4, data: list[s.PlannerPreferenceItem]):
        member = self._member(member_id)
        if len({p.tag_id for p in data}) != len(data):
            raise _unprocessable("Duplicate tag in preferences.")
        for p in data:
            self._tag(p.tag_id)

        repo = self.planner.preferences
        repo.delete_many([p.id for p in repo.get_all() if p.member_id == member_id])
        for p in data:
            repo.create(s.PlannerMemberPreferenceSave(member_id=member_id, **p.model_dump(), **self._scope))
        self.on_config_changed(planner_today())
        return self._detail(member, repo.get_all())

    # attendance
    @router.get("/attendance/pattern", response_model=list[s.PlannerAttendancePatternOut])
    def get_pattern(self):
        return self.planner.pattern.get_all()

    @router.put("/attendance/pattern", response_model=list[s.PlannerAttendancePatternOut])
    def put_pattern(self, data: list[s.PlannerAttendancePatternCreate]):
        if len({(p.member_id, p.weekday) for p in data}) != len(data):
            raise _unprocessable("Duplicate member and weekday in pattern.")
        for member_id in {p.member_id for p in data}:
            self._member(member_id)

        repo = self.planner.pattern
        repo.delete_many([p.id for p in repo.get_all()])
        out = [self._create(repo, s.PlannerAttendancePatternSave, p) for p in data]
        self.on_config_changed(planner_today())
        return out

    @router.get("/attendance/exceptions", response_model=list[s.PlannerAttendanceExceptionOut])
    def get_exceptions(self):
        return self.planner.exceptions.get_all()

    @router.post("/attendance/exceptions", response_model=s.PlannerAttendanceExceptionOut, status_code=201)
    def create_exception(self, data: s.PlannerAttendanceExceptionCreate):
        self._member(data.member_id)
        out = self._create(self.planner.exceptions, s.PlannerAttendanceExceptionSave, data)
        self.on_config_changed(data.date_from)
        return out

    @router.put("/attendance/exceptions/{item_id}", response_model=s.PlannerAttendanceExceptionOut)
    def update_exception(self, item_id: UUID4, data: s.PlannerAttendanceExceptionCreate):
        old = self._one(self.planner.exceptions, item_id)
        self._member(data.member_id)
        out = self._update(self.planner.exceptions, s.PlannerAttendanceExceptionSave, item_id, data)
        self.on_config_changed(min(old.date_from, data.date_from))
        return out

    @router.delete("/attendance/exceptions/{item_id}", response_model=s.PlannerAttendanceExceptionOut)
    def delete_exception(self, item_id: UUID4):
        out = self._delete(self.planner.exceptions, item_id)
        self.on_config_changed(out.date_from)
        return out

    # eat-out rules
    @router.get("/rules", response_model=list[s.PlannerEatOutRuleOut])
    def get_rules(self):
        return self.planner.rules.get_all()

    @router.post("/rules", response_model=s.PlannerEatOutRuleOut, status_code=201)
    def create_rule(self, data: s.PlannerEatOutRuleCreate):
        out = self._create(self.planner.rules, s.PlannerEatOutRuleSave, data)
        self.on_config_changed(planner_today())
        return out

    @router.put("/rules/{item_id}", response_model=s.PlannerEatOutRuleOut)
    def update_rule(self, item_id: UUID4, data: s.PlannerEatOutRuleCreate):
        out = self._update(self.planner.rules, s.PlannerEatOutRuleSave, item_id, data)
        self.on_config_changed(planner_today())
        return out

    @router.delete("/rules/{item_id}", response_model=s.PlannerEatOutRuleOut)
    def delete_rule(self, item_id: UUID4):
        out = self._delete(self.planner.rules, item_id)
        self.on_config_changed(planner_today())
        return out

    @router.get("/rules/{item_id}/preview", response_model=list[date])
    def preview_rule(
        self, item_id: UUID4, count: int = Query(5, ge=1, le=50), from_: date | None = Query(None, alias="from")
    ):
        rule = self._one(self.planner.rules, item_id)
        engine_rule = EatOutRule(rule.kind, rule.rrule, rule.start_date, rule.end_date, rule.label)
        start = from_ or max(planner_today(), rule.start_date)
        for years in (1, 3, 10):  # sparse rules (yearly...) need a wider window to fill `count`
            dates = sorted(rule_dates(engine_rule, start, start + timedelta(days=366 * years)))
            if len(dates) >= count:
                break
        return dates[:count]

    # day overrides
    @router.get("/overrides", response_model=list[s.PlannerDayOverrideOut])
    def get_overrides(self):
        return self.planner.overrides.get_all()

    @router.post("/overrides", response_model=s.PlannerDayOverrideOut, status_code=201)
    def create_override(self, data: s.PlannerDayOverrideCreate):
        repo = self.planner.overrides
        repo.delete_many([o.id for o in repo.get_all() if o.date == data.date])  # one override per day
        out = self._create(repo, s.PlannerDayOverrideSave, data)
        self.on_config_changed(data.date)
        return out

    @router.delete("/overrides/{day}", response_model=s.PlannerDayOverrideOut)
    def delete_override(self, day: date):
        match = next((o for o in self.planner.overrides.get_all() if o.date == day), None)
        if not match:
            raise not_found("Not found.")
        out = self.planner.overrides.delete(match.id)
        self.on_config_changed(day)
        return out

    # moods
    @router.get("/moods", response_model=list[s.PlannerMoodPeriodOut])
    def get_moods(self):
        return self.planner.moods.get_all()

    def _check_mood_tags(self, data: s.PlannerMoodPeriodCreate) -> None:
        for tag_id in data.mood_tag_ids:
            self._tag(tag_id)

    def _rank_mood(self, data: s.PlannerMoodPeriodCreate) -> tuple[list[UUID4] | None, bool]:
        """The AI ranking for the mood and whether the AI was meant to run but gave nothing (-> mood-tag fallback)."""
        if not (data.ai_prompt and data.ai_prompt.strip() and self.get_settings().ai_mood_enabled):
            return None, False
        names = {t.id: t.name for t in self.repos.tags.get_all()}
        # the route is sync (threadpool), so there is no running loop here
        ranking = asyncio.run(
            rank_for_mood(OpenAIService(self.repos), data.ai_prompt, mood_candidates(self.planner), names)
        )
        return (list(ranking) if ranking else None), ranking is None

    @router.post("/moods", response_model=s.PlannerMoodPeriodOut, status_code=201)
    def create_mood(self, data: s.PlannerMoodPeriodCreate):
        self._check_mood_tags(data)
        ranking, fallback = self._rank_mood(data)
        out = self._create(self.planner.moods, s.PlannerMoodPeriodSave, data, ai_ranking=ranking)
        self.on_config_changed(data.date_from)
        return out.model_copy(update={"ai_fallback": fallback})

    @router.put("/moods/{item_id}", response_model=s.PlannerMoodPeriodOut)
    def update_mood(self, item_id: UUID4, data: s.PlannerMoodPeriodCreate):
        old = self._one(self.planner.moods, item_id)
        self._check_mood_tags(data)
        ranking, fallback = self._rank_mood(data)
        out = self._update(self.planner.moods, s.PlannerMoodPeriodSave, item_id, data, ai_ranking=ranking)
        self.on_config_changed(min(old.date_from, data.date_from))
        return out.model_copy(update={"ai_fallback": fallback})

    @router.delete("/moods/{item_id}", response_model=s.PlannerMoodPeriodOut)
    def delete_mood(self, item_id: UUID4):
        out = self._delete(self.planner.moods, item_id)
        self.on_config_changed(out.date_from)
        return out

    # convenience food
    @router.get("/convenience", response_model=list[s.PlannerConvenienceItemOut])
    def get_convenience(self):
        return self.planner.convenience.get_all()

    @router.post("/convenience", response_model=s.PlannerConvenienceItemOut, status_code=201)
    def create_convenience(self, data: s.PlannerConvenienceItemCreate):
        out = self._create(self.planner.convenience, s.PlannerConvenienceItemSave, data)
        self.on_config_changed(planner_today())
        return out

    @router.put("/convenience/{item_id}", response_model=s.PlannerConvenienceItemOut)
    def update_convenience(self, item_id: UUID4, data: s.PlannerConvenienceItemCreate):
        out = self._update(self.planner.convenience, s.PlannerConvenienceItemSave, item_id, data)
        self.on_config_changed(planner_today())
        return out

    @router.delete("/convenience/{item_id}", response_model=s.PlannerConvenienceItemOut)
    def delete_convenience(self, item_id: UUID4):
        out = self._delete(self.planner.convenience, item_id)
        self.on_config_changed(planner_today())
        return out

    @router.post("/convenience/{item_id}/adjust", response_model=s.PlannerConvenienceItemOut)
    def adjust_convenience(self, item_id: UUID4, data: s.PlannerConvenienceAdjust):
        item = self._one(self.planner.convenience, item_id)
        out = self.planner.convenience.patch(item_id, {"stock": max(0, item.stock + data.delta)})
        self.on_config_changed(planner_today())
        return out
