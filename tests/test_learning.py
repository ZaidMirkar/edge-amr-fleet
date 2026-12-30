"""The learned policy may change preferences, never safety."""

from backend.core.config import load_config
from backend.learning.policy import Situation, crowding_factor, rank_bonus, switch_factor
from experiments.trial import Spec, run_trial

WILD = {"enabled": True, "rank_queue": -9.0, "rank_nearby": 7.0, "rank_remaining": -8.0,
        "switch_base": 5.0, "switch_nearby": -3.0, "crowd_base": -4.0, "crowd_nearby": 3.0}


def test_zero_weights_change_nothing():
    cfg, s = load_config().learning, Situation(3, 4, 20)
    assert (rank_bonus(cfg, s), switch_factor(cfg, s), crowding_factor(cfg, s)) == (0, 1, 1)
    plain = run_trial(Spec("P", 4, 6, 5, limit=200))
    zero = run_trial(Spec("P", 4, 6, 5, limit=200, overrides={"learning": {"enabled": True}}))
    assert plain == zero


def test_extreme_weights_stay_safe():
    row = run_trial(Spec("P", 8, 12, 6, limit=150, overrides={"learning": WILD}))
    assert row["robot_collisions"] == row["rack_collisions"] == row["double_holds"] == 0
    assert row["completed"] > 0
