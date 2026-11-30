from pathlib import Path
import sys
import pytest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))


@pytest.fixture(scope='session')
def bundle():
    from data_access import load_bundle
    return load_bundle(BASE)


@pytest.fixture
def local_access(monkeypatch):
    monkeypatch.setenv('DASHBOARD_ACCESS_MODE', 'local_only')
    monkeypatch.setenv('DASHBOARD_BIND_HOST', '127.0.0.1')
    yield
