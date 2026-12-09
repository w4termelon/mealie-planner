"""Backend strings of the planner (Mealie entry titles).

They live here, read by Mealie's own JSON provider, so Mealie's Crowdin-managed message files stay untouched.
"""

from functools import lru_cache
from pathlib import Path

from mealie.pkgs.i18n import JsonProvider, ProviderFactory


@lru_cache
def _factory() -> ProviderFactory:
    return ProviderFactory(directory=Path(__file__).parent, fallback_locale="en-US")


def planner_translator(locale: str) -> JsonProvider:
    """The planner's strings in `locale` (a Mealie locale key such as "de-DE"); unknown locales fall back to English."""
    return _factory().get(locale)


def all_planner_translators() -> list[JsonProvider]:
    return [_factory().get(locale) for locale in _factory().supported_locales]
