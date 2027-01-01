"""Unit and API tests run against an empty data folder and need no models."""
import os
import tempfile

os.environ["TOWNTALES_DATA"] = tempfile.mkdtemp(prefix="towntales-test-")
os.environ["TOWNTALES_NO_WORKER"] = "1"
os.environ.pop("TOWNTALES_MODELS", None)

import pytest  # noqa: E402

from towntales import db  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    db.init()
    with db.connect() as c:
        for t in ("projects", "assets", "jobs", "settings", "devices", "pairing", "push_subs", "used_ideas"):
            c.execute(f"DELETE FROM {t}")
