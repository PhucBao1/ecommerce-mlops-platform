"""US-1.13 AC3: recsys chia nhóm bằng thư viện chung, không còn `md5 % 100`."""

import re
from pathlib import Path

from ecom_common.experiments import choose, load_experiments

SRC = Path(__file__).resolve().parents[1] / "src"


def test_no_md5_split():
    code = "\n".join(p.read_text(encoding="utf-8") for p in SRC.rglob("*.py"))
    assert not re.search(r"%\s*100\b", code) and "_get_experiment_group" not in code


def test_variants_keep_the_two_diversity_limits():
    exps = load_experiments("configs/experiments")
    picks = [choose(exps, "recsys-diversity-v1", {"user_id": str(i)}) for i in range(5000)]
    assert {p.variant: p.params["diversity_limit"] for p in picks} == {"control": 5, "treatment": 4}
    assert 0.08 < sum(p.variant == "treatment" for p in picks) / len(picks) < 0.12
