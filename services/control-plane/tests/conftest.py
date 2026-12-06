import os
import tempfile

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "controlplane.settings")
os.environ["ENVIRONMENT"] = "test"
os.environ["CONTROLPLANE_DB"] = "sqlite"
os.environ["CONTROLPLANE_SQLITE"] = os.path.join(tempfile.gettempdir(), "meridian_test.sqlite3")

import django  # noqa: E402

django.setup()

import pytest  # noqa: E402
from django.core.management import call_command  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _migrate():
    call_command("migrate", verbosity=0, run_syncdb=True, interactive=False)
    yield
    call_command("flush", verbosity=0, interactive=False)


@pytest.fixture(autouse=True)
def _flush():
    yield
    call_command("flush", verbosity=0, interactive=False)


@pytest.fixture
def api():
    return APIClient()
