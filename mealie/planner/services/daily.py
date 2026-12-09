from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mealie.core.root_logger import get_logger
from mealie.db.db_setup import session_context
from mealie.planner import models as m
from mealie.planner.services.today import planner_today
from mealie.repos.all_repositories import get_repositories
from mealie.routes.households.controller_shopping_lists import publish_list_item_events
from mealie.schema.household.group_shopping_list import ShoppingListItemCreate
from mealie.schema.response.pagination import OrderDirection, PaginationQuery
from mealie.services.event_bus_service.event_bus_service import EventBusService
from mealie.services.household_services.shopping_lists import ShoppingListService
from mealie.services.scheduler.tasks.delete_old_checked_shopping_list_items import _create_publish_event

logger = get_logger()


def _consume_past_days(session: Session, household_id, today: date) -> None:
    days = session.scalars(
        select(m.PlannerPlanDay).where(
            m.PlannerPlanDay.household_id == household_id,
            m.PlannerPlanDay.kind == "convenience",
            m.PlannerPlanDay.date < today,
            m.PlannerPlanDay.convenience_item_id.is_not(None),
            m.PlannerPlanDay.consumed.is_(False),
        )
    ).all()
    for day in days:
        item = session.get(m.PlannerConvenienceItem, day.convenience_item_id)
        if item is not None:
            item.stock = max(0, item.stock - day.convenience_units)
        day.consumed = True
    session.commit()


def _restock(session: Session, group_id, household_id, today: date) -> None:
    repos = get_repositories(session, group_id=group_id, household_id=household_id)
    settings = session.scalars(
        select(m.PlannerHouseholdSettings).where(m.PlannerHouseholdSettings.household_id == household_id)
    ).one_or_none()  # no row: the defaults, i.e. no target list

    shopping_list_id = None
    target = settings.shopping_list_id if settings else None
    if target is not None and repos.group_shopping_lists.get_one(target):
        shopping_list_id = target
    else:
        first = repos.group_shopping_lists.page_all(
            PaginationQuery(page=1, per_page=1, order_by="created_at", order_direction=OrderDirection.asc)
        ).items
        if first:
            shopping_list_id = first[0].id
    if shopping_list_id is None:
        return

    service = ShoppingListService(repos)
    open_notes = {
        i.note
        for i in service.list_items.page_all(
            PaginationQuery(
                page=1, per_page=-1, query_filter=f'shopping_list_id="{shopping_list_id}" AND checked=false'
            )
        ).items
    }

    new_items: list[ShoppingListItemCreate] = []
    for item in session.scalars(
        select(m.PlannerConvenienceItem).where(m.PlannerConvenienceItem.household_id == household_id)
    ):
        reserved = session.scalar(
            select(func.coalesce(func.sum(m.PlannerPlanDay.convenience_units), 0)).where(
                m.PlannerPlanDay.convenience_item_id == item.id,
                m.PlannerPlanDay.date >= today,
                m.PlannerPlanDay.consumed.is_(False),
            )
        )
        available = item.stock - (reserved or 0)
        note = f"{item.name} ({item.brand})" if item.brand else item.name
        if available < item.min_stock and note not in open_notes:
            new_items.append(
                ShoppingListItemCreate(
                    shopping_list_id=shopping_list_id, note=note, quantity=item.min_stock - available
                )
            )

    if new_items:
        publish_list_item_events(
            _create_publish_event(EventBusService(session=session)), service.bulk_create_items(new_items)
        )


def planner_daily(today: date | None = None) -> None:
    """Deduct convenience stock used on past days, then put low items on the shopping list."""
    today = today or planner_today()
    with session_context() as session:
        # households that use the planner: those with settings or with members (settings default without a row)
        households = set(
            session.execute(select(m.PlannerHouseholdSettings.group_id, m.PlannerHouseholdSettings.household_id))
        )
        households |= set(session.execute(select(m.PlannerMember.group_id, m.PlannerMember.household_id)))
        for group_id, household_id in households:
            try:
                _consume_past_days(session, household_id, today)
                _restock(session, group_id, household_id, today)
            except Exception:
                session.rollback()
                logger.exception("planner daily job failed for household %s", household_id)
