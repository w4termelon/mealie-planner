from datetime import date, datetime


def planner_today() -> date:
    """The server's local date; plans are scheduled in local calendar days."""
    return datetime.now().astimezone().date()
