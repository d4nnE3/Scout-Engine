import pytest

from c9hack.config import DataMissing, data_dir
from c9hack.pipeline.match import Match, read_match


@pytest.fixture(scope="session")
def data():
    try:
        return data_dir()
    except DataMissing as problem:
        pytest.skip(f"needs the match data. {problem}")


@pytest.fixture(scope="session")
def himmers_c9(data) -> Match:
    """Series 2972936, HIMMERS vs Cloud9 GC, 2 Sep 2026."""
    return read_match(data, "2972936")
