"""A/B ranker (US-1.13): biến thể lấy từ configs/experiments, tính tại chỗ."""

from functools import lru_cache

from ecom_common.experiments import Choice, Experiment, choose, load_experiments

from search.settings import get_settings

EXPERIMENT_ID = "search-ranker-hybrid-v3"
SURFACE = "storefront.search"


@lru_cache(maxsize=1)
def running() -> list[Experiment]:
    return load_experiments(get_settings().experiments_dir)


def ranker_for(anonymous_id: str | None, session_id: str | None) -> tuple[str, Choice | None]:
    """(ranker, biến thể). Không có cookie khách thì dùng mặc định và không tính vào thí nghiệm."""
    choice = choose(running(), EXPERIMENT_ID, {"anonymous_id": anonymous_id, "session_id": session_id})
    return (choice.params["ranker"] if choice else get_settings().default_ranker), choice
