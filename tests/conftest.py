import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app  # noqa: E402
from ml.data import clean, generate_synthetic  # noqa: E402
from simulation.engine import SimConfig  # noqa: E402

HEADERS = {"X-Requested-With": "STI"}
FAST_GA = {"population": 6, "generations": 3, "elitism": 1}
FAST_PSO = {"particles": 6, "iterations": 3}


@pytest.fixture
def cfg():
    return SimConfig(duration=300)


@pytest.fixture(scope="session")
def frame():
    return clean(generate_synthetic(30, 3))[0]


@pytest.fixture
def make_app(tmp_path):
    def build(**extra):
        return create_app({"TESTING": True, "DATABASE": tmp_path / "t.db", "UPLOAD_DIR": tmp_path / "up",
                           "MODEL_DIR": tmp_path / "models", **extra})
    return build


@pytest.fixture
def client(make_app):
    return make_app().test_client()
