from datetime import date
from uuid import uuid4

from sqlalchemy.orm import Session

from mealie.core.config import get_app_settings
from mealie.planner.repos import PlannerRepos
from mealie.planner.schemas import PlanDaySave, PlannerHouseholdSettingsSave, PlannerMoodPeriodSave
from mealie.services.backups_v2.backup_v2 import BackupV2
from tests.utils.fixture_schemas import TestUser


def test_planner_data_survives_backup_restore(session: Session, unique_user: TestUser):
    repos = PlannerRepos(session, unique_user._group_id, unique_user._household_id)
    scope = {"group_id": unique_user._group_id, "household_id": unique_user._household_id}
    mood_ids, ranking = [uuid4(), uuid4()], [uuid4(), uuid4()]

    mood = repos.moods.create(
        PlannerMoodPeriodSave(
            date_from=date(2026, 3, 1), date_to=date(2026, 3, 7), mood_tag_ids=mood_ids, ai_ranking=ranking, **scope
        )
    )
    day = repos.plan_days.create(
        PlanDaySave(
            date=date(2026, 3, 2), kind="cook", portions=2.0, recipe_scale=1.0, flags=["missing_servings"], **scope
        )
    )
    effort = {str(d): ["fast"] for d in range(7)}
    settings = repos.settings.create(PlannerHouseholdSettingsSave(effort_by_weekday=effort, **scope))
    # Reading the created rows back left this session in an open transaction; on PostgreSQL its
    # table locks would block the restore's DROP statements forever.
    session.commit()

    backup_v2 = BackupV2(get_app_settings().DB_URL)
    path = backup_v2.backup()
    backup_v2.restore(path)

    session.expire_all()
    repos = PlannerRepos(session, unique_user._group_id, unique_user._household_id)
    assert repos.moods.get_one(mood.id).mood_tag_ids == mood_ids
    assert repos.moods.get_one(mood.id).ai_ranking == ranking
    assert repos.plan_days.get_one(day.id).flags == ["missing_servings"]
    assert repos.settings.get_one(settings.id).effort_by_weekday == effort
