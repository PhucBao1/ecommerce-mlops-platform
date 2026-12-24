"""A/B độ đa dạng của khối gợi ý trang chủ (US-1.13)."""

from functools import lru_cache

from ecom_common.experiments import Choice, Experiment, choose, load_experiments

from recommendation.settings import get_settings

EXPERIMENT_ID = "home-diversity-v1"
SURFACE = "storefront.home"
MAX_PER_CATEGORY = 4  # mặc định: không để một danh mục chiếm hết trang chủ


@lru_cache(maxsize=1)
def running() -> list[Experiment]:
    return load_experiments(get_settings().experiments_dir)


def home_variant(anonymous_id: str | None) -> tuple[int, Choice | None]:
    choice = choose(running(), EXPERIMENT_ID, {"anonymous_id": anonymous_id})
    return (choice.params["max_per_category"] if choice else MAX_PER_CATEGORY), choice
