# Mealie Smart Planner

A fork of [Mealie](https://github.com/mealie-recipes/mealie), the self-hosted recipe manager, that adds a Smart Planner. For everything about Mealie itself (features, documentation, contributing, sponsors), see the [official Mealie repository](https://github.com/mealie-recipes/mealie) and the [Mealie documentation](https://docs.mealie.io).

## Smart Planner

The Smart Planner plans dinners for one or more households, from 1 to 12 weeks or months ahead, inside Mealie. Open it under **Household › Smart Planner**.

- **Who's home:** a weekly pattern per household member, plus away or home exceptions. Portions follow who is home, with a portion factor per person (for example 0.5 for a child).
- **Cook once, eat for several days:** batches cover the following days within each recipe's shelf life. Leftovers never land on a takeout day or a day nobody is home, and shelf life keeps counting across those days.
- **Eat-out, takeout and lazy days:** recurring rules such as "every Friday" or "last Wednesday of the month", one-off days, and lazy days covered by leftovers or by convenience food from a tracked stock.
- **Choosing recipes:** favorites, kitchen style, flavor profile, mood (with optional AI ranking through Mealie's AI providers) and prep effort (fast, normal or elaborate) can all be combined. Each person can mark tags as love, like, dislike or never.
- **Stays in sync with Mealie:** the plan is written into Mealie's own meal planner with scaled portions, so shopping lists and calendar feeds keep working. Days you edit in Mealie's planner are locked and left alone.
- **Docker and OIDC:** one container, with sign-in through your own OIDC provider.

## Install

Pull the image and use it in place of Mealie's image (port 9000, data folder `/app/data`):

```bash
docker pull ghcr.io/w4termelon/mealie-planner:latest
```

Docker setup, OIDC variables, AI mood and how to merge new Mealie releases are covered in the [Smart Planner guide](docs/docs/documentation/smart-planner.md).

The design spec and implementation plan are in [docs/superpowers](docs/superpowers).

## License

Distributed under the GNU Affero General Public License v3.0, the same license as Mealie. See [`LICENSE`](LICENSE) for the full text. Mealie is © its contributors; the original source is at [github.com/mealie-recipes/mealie](https://github.com/mealie-recipes/mealie).
