"""Thống kê A/B từ các tổng theo đơn vị (tracking-and-experiment 4.4). Không phụ thuộc Spark."""

import math
from dataclasses import dataclass

from scipy.stats import chi2, norm

SRM_P_VALUE = 0.0005  # ngưỡng của US-1.13 AC1
Z95 = 1.959964


@dataclass(frozen=True)
class Totals:
    """Tổng trên các đơn vị của một biến thể: mỗi đơn vị góp (tử x, mẫu y)."""

    n: int
    x: float
    y: float
    xx: float
    yy: float
    xy: float

    @property
    def ratio(self) -> float:
        return self.x / self.y

    @property
    def variance(self) -> float:
        """Phương sai của x/y bằng phương pháp delta. Các lượt của cùng một người không độc lập, nên
        coi từng lượt là một mẫu sẽ ra khoảng tin cậy hẹp giả."""
        n, mx, my = self.n, self.x / self.n, self.y / self.n
        bessel = n / (n - 1)
        vx = (self.xx / n - mx * mx) * bessel
        vy = (self.yy / n - my * my) * bessel
        cov = (self.xy / n - mx * my) * bessel
        r = mx / my
        return max((vx - 2 * r * cov + r * r * vy) / (n * my * my), 0.0)


def srm_p_value(observed: dict[str, int], allocation: dict[str, int]) -> float:
    """Kiểm chi-bình-phương số đơn vị thực tế so với tỉ lệ đã khai báo."""
    total, weight = sum(observed.values()), sum(allocation.values())
    if total == 0:
        return 1.0
    statistic = sum((observed.get(v, 0) - total * w / weight) ** 2 / (total * w / weight) for v, w in allocation.items())
    return float(chi2.sf(statistic, len(allocation) - 1))


def compare(control: Totals, treatment: Totals) -> dict:
    """Thay đổi tương đối so với control, khoảng tin cậy 95% (Fieller) và p hai phía. None khi không tính được.

    Fieller chứa 0 khi và chỉ khi p ≥ 0,05. Khoảng delta của t/c thì không: control ít và nhiễu cho ra khoảng
    không chứa 0 dù p lớn.
    """
    nothing = {"control": None, "value": None, "relative_change": None, "ci_low": None, "ci_high": None, "p_value": None}
    if min(control.n, treatment.n) < 2 or not control.y or not treatment.y:
        return nothing
    c, t, vc, vt = control.ratio, treatment.ratio, control.variance, treatment.variance
    out = {**nothing, "control": c, "value": t}
    if vc + vt == 0:
        return {**out, "relative_change": 0.0 if c == t else None}
    out["p_value"] = float(2 * norm.sf(abs(t - c) / math.sqrt(vc + vt)))
    if c:
        out["relative_change"] = t / c - 1
        a = c * c - Z95**2 * vc
        if a > 0:  # a ≤ 0: control chưa khác 0 rõ ràng, tỉ số không có khoảng hữu hạn
            root = math.sqrt(max((t * c) ** 2 - a * (t * t - Z95**2 * vt), 0.0))
            out.update(ci_low=(t * c - root) / a - 1, ci_high=(t * c + root) / a - 1)
    return out


def verdict(effect: dict, *, lower_is_better: bool, guardrail: float | None = None) -> str:
    """`guardrail`: mức thay đổi tương đối còn chấp nhận, ví dụ -0,01 hoặc +0,2.

    Guardrail chỉ đạt khi **cả khoảng tin cậy** nằm trong ngưỡng: mẫu nhỏ thì là "chưa kết luận", không phải "an toàn".
    """
    low, high = effect["ci_low"], effect["ci_high"]
    if low is None:
        return "inconclusive"
    if guardrail is not None:
        inside = high <= guardrail if lower_is_better else low >= guardrail
        outside = low > guardrail if lower_is_better else high < guardrail
        return "guardrail_ok" if inside else "guardrail_breached" if outside else "inconclusive"
    if low <= 0 <= high:
        return "inconclusive"
    return "better" if (low > 0) != lower_is_better else "worse"
