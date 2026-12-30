"""Who takes which task. Every robot runs this on its own data and claims only for itself."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from backend.task_allocation.tasks import Task


@dataclass(frozen=True)
class Offer:
    """Our own estimate for one task."""

    task: Task
    completion: float   # seconds until we would have delivered it; this is the bid
    rank: float         # which task we prefer; lower is better


def pick_task(
    offers: Sequence[Offer], rivals: Mapping[str, Mapping[str, float]], own_id: str
) -> Offer | None:
    """The task we should claim now, or None.

    We may claim a task only if nobody else bid less for it. Among those, take the one we prefer.
    ``rivals`` maps robot ID to its bids by task ID. Ties go to the first ID.
    """
    for offer in sorted(offers, key=lambda o: (o.rank, o.task.id)):
        mine = (round(offer.completion, 2), own_id)
        if all(mine < (bids[offer.task.id], robot) for robot, bids in rivals.items()
               if offer.task.id in bids):
            return offer
    return None


def nearest_idle(
    tasks: Sequence[Task], idle: Sequence[str], travel: Callable[[str, Task], float], own_id: str
) -> Task | None:
    """Baseline rule: tasks in order of arrival, each to the nearest idle robot.

    Everybody can compute the whole assignment from the peers' positions, so no bids are needed.
    """
    free = list(idle)
    for task in sorted(tasks, key=lambda t: (round(t.released), t.id)):
        if not free:
            return None
        winner = min(free, key=lambda r: (round(travel(r, task), 1), r))
        if winner == own_id:
            return task
        free.remove(winner)
    return None
