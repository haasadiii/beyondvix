import os

import pytest

from beyondvix.providers.synthetic import SyntheticProvider


@pytest.fixture(scope="session")
def synth():
    return SyntheticProvider()


def pytest_collection_modifyitems(config, items):
    if os.environ.get("BEYONDVIX_RESEARCH_DIR") or os.environ.get("BEYONDVIX_RESEARCH_ZIP"):
        return
    skip = pytest.mark.skip(reason="private research archive not configured (expected in CI)")
    for item in items:
        if "research" in item.keywords:
            item.add_marker(skip)
