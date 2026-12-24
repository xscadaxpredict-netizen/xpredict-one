"""The store's own tests: what they make is made in E-commerce."""

import pytest

from shared.base_models import app_scope


@pytest.fixture(autouse=True)
def made_in_the_store(made_in_dms):
    with app_scope("ecommerce"):
        yield
