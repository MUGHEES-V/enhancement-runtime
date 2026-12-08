import pytest

from enhancement_runtime import Settings


def test_defaults():
    s = Settings.from_env({})
    assert s.api_key is None and s.max_pixels == 25_000_000 and s.time_budget_s == 30.0


def test_values_from_the_environment():
    s = Settings.from_env({"ENHANCE_API_KEY": "k", "ENHANCE_MAX_PIXELS": "500", "ENHANCE_TIME_BUDGET_S": "2.5"})
    assert (s.api_key, s.max_pixels, s.time_budget_s) == ("k", 500, 2.5)


def test_an_empty_key_means_open():
    assert Settings.from_env({"ENHANCE_API_KEY": ""}).api_key is None


@pytest.mark.parametrize("env", [{"ENHANCE_MAX_PIXELS": "0"}, {"ENHANCE_TIME_BUDGET_S": "0"}, {"ENHANCE_MAX_PIXELS": "many"}])
def test_bad_values_stop_startup(env):
    with pytest.raises(ValueError):
        Settings.from_env(env)
