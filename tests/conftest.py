import pytest

from backend.core.config import Config, load_config
from backend.simulation.world import World


@pytest.fixture(scope="session")
def cfg() -> Config:
    return load_config()


@pytest.fixture
def world(cfg: Config) -> World:
    return World(cfg)
