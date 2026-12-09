import asyncio
from uuid import uuid4

import pytest

from mealie.planner.services import ai_mood
from mealie.planner.services.ai_mood import MoodRanking, rank_for_mood
from mealie.services.openai.openai import OpenAINotEnabledException

from .conftest import recipe


class FakeService:
    def __init__(self, ids=None, error: Exception | None = None, delay: float = 0):
        self.ids, self.error, self.delay = ids, error, delay
        self.prompt = self.message = None

    async def get_response(self, prompt, message, *, response_schema):
        self.prompt, self.message = prompt, message
        await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return None if self.ids is None else MoodRanking(recipe_ids=self.ids)


@pytest.mark.asyncio
async def test_ranking_keeps_only_known_ids_in_order_deduped():
    a, b = recipe(name="A"), recipe(name="B")
    svc = FakeService([b.id, uuid4(), a.id, b.id])
    assert await rank_for_mood(svc, "cozy", [a, b], {}) == (b.id, a.id)  # type: ignore[arg-type]
    assert "cozy" not in svc.message and "{" in svc.prompt  # prompt file loaded, mood text is in the prompt


@pytest.mark.asyncio
async def test_timeout_returns_none(monkeypatch):
    monkeypatch.setattr(ai_mood, "TIMEOUT_SECONDS", 0.05)
    assert await rank_for_mood(FakeService([], delay=1), "x", [recipe()], {}) is None  # type: ignore[arg-type]


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [OpenAINotEnabledException(), RuntimeError("boom")])
async def test_errors_return_none(error):
    assert await rank_for_mood(FakeService(error=error), "x", [recipe()], {}) is None  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_empty_or_unknown_result_returns_none():
    assert await rank_for_mood(FakeService([uuid4()]), "x", [recipe()], {}) is None  # type: ignore[arg-type]
    assert await rank_for_mood(FakeService(None), "x", [recipe()], {}) is None  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_sends_at_most_100_candidates_with_tags():
    tag = uuid4()
    candidates = [recipe(name=f"R{i}", tag_ids=frozenset({tag})) for i in range(120)]
    svc = FakeService([candidates[0].id])
    await rank_for_mood(svc, "x", candidates, {tag: "cozy"})  # type: ignore[arg-type]
    assert svc.message.count("\n") + 1 == 100
    assert svc.message.splitlines()[0] == f"{candidates[0].id} | R0 | cozy"
