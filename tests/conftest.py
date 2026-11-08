import pytest

from v2g_optimizer.params import RunOptions, load_params
from v2g_optimizer.simulate import Context


@pytest.fixture(scope="session")
def params():
    return load_params()


@pytest.fixture(scope="session")
def ctx(params):
    return Context.build(params)
