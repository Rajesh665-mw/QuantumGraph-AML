import os
import sys
from pathlib import Path

os.environ["QG_SKIP_WARMUP"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.data.providers import SyntheticDataProvider  # noqa: E402


@pytest.fixture(scope="session")
def provider(tmp_path_factory):
    d = tmp_path_factory.mktemp("qg")
    settings.artifacts_dir = str(d / "artifacts")
    p = SyntheticDataProvider(path=d / "tx.csv", n_transactions=4000, n_accounts=350, seed=7)
    p.regenerate()
    return p


@pytest.fixture(scope="session")
def ctx(provider):
    from app.services.context import AnalysisContext
    return AnalysisContext(provider)


@pytest.fixture(scope="session")
def client(provider):
    from app.main import app
    from app.services.context import manager
    manager.set_provider(provider)
    return TestClient(app)
