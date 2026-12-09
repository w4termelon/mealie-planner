"""Ranks recipes for a free-text mood with Mealie's AI provider. Any failure means "no ranking": the planner then
falls back to mood tags."""

import asyncio
from pathlib import Path
from uuid import UUID

from pydantic import UUID4

from mealie.core.root_logger import get_logger
from mealie.planner.engine.types import RecipeCandidate
from mealie.planner.repos import PlannerRepos
from mealie.planner.services.loader import load_recipes
from mealie.schema.openai._base import OpenAIBase
from mealie.services.openai.openai import OpenAIService

PROMPT_FILE = Path(__file__).resolve().parent.parent / "prompts" / "mood-ranking.txt"
MAX_CANDIDATES = 100
TIMEOUT_SECONDS = 15

logger = get_logger()


class MoodRanking(OpenAIBase):
    recipe_ids: list[UUID4]


def mood_candidates(prepos: PlannerRepos) -> list[RecipeCandidate]:
    """Group recipes without a tag any active member never eats, best rated first (a mood has no single cook day)."""
    members = {m.id for m in prepos.members.get_all() if m.active}
    never = {p.tag_id for p in prepos.preferences.get_all() if p.level == "never" and p.member_id in members}
    recipes = [r for r in load_recipes(prepos) if not r.tag_ids & never]
    recipes.sort(key=lambda r: (r.rating is None, -(r.rating or 0), r.name))
    return recipes[:MAX_CANDIDATES]


async def rank_for_mood(
    service: OpenAIService, prompt_text: str, candidates: list[RecipeCandidate], tag_names: dict[UUID, str]
) -> tuple[UUID, ...] | None:
    candidates = candidates[:MAX_CANDIDATES]
    lines = []
    for c in candidates:
        tags = ", ".join(sorted(tag_names[t] for t in c.tag_ids if t in tag_names))
        lines.append(f"{c.id} | {c.name} | {tags}")
    prompt = f"{PROMPT_FILE.read_text(encoding='utf-8')}\nMood: {prompt_text}"
    try:
        response = await asyncio.wait_for(
            service.get_response(prompt, "\n".join(lines), response_schema=MoodRanking), TIMEOUT_SECONDS
        )
    except Exception:  # not enabled, provider error, timeout: all mean "use mood tags instead"
        logger.warning("AI mood ranking unavailable", exc_info=True)
        return None

    known = {c.id for c in candidates}
    ranking = tuple(dict.fromkeys(i for i in (response.recipe_ids if response else []) if i in known))
    return ranking or None
