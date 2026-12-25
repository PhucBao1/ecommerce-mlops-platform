"""Backtest rolling-origin: 8 điểm cắt cách nhau 28 ngày, mỗi điểm dự báo 14 ngày (US-3.5 AC3).

    python -m demand_forecast.backtest run    --demand data/forecast/demand --out data/forecast/backtest
    python -m demand_forecast.backtest report --demand data/forecast/demand --out data/forecast/backtest

`run` ghi dự báo từng (model, điểm cắt) ra .npz, chạy lại thì bỏ qua phần đã có. Chạy Chronos-2 ở
tiến trình riêng (`--models chronos2`) để không giữ torch và LightGBM trong bộ nhớ cùng lúc.
`--split tuning` dùng 3 điểm cắt cũ hơn để chỉnh tham số, không đụng 8 điểm báo cáo.
"""

import argparse
import json
import resource
import time
from pathlib import Path

import numpy as np

from demand_forecast import HORIZON, baselines
from demand_forecast.data import Demand, load
from demand_forecast.metrics import per_product, summarise

ORIGINS, SPACING, TUNING = 8, 28, 3
REFERENCE = "seasonal_naive"
MODELS = ("seasonal_naive", "croston", "tsb", "lgbm_quantile", "lgbm_tweedie", "chronos2", "zero")
CANDIDATES = MODELS[1:-1]  # `zero` chỉ là mốc đọc số, không phải ứng viên


def cutoffs(days: int, split: str = "report") -> list[int]:
    """Điểm cắt cuối cùng kết thúc đúng ngày cuối của dữ liệu."""
    last = days - HORIZON
    report = [last - SPACING * k for k in reversed(range(ORIGINS))]
    return report if split == "report" else [report[0] - SPACING * k for k in reversed(range(1, TUNING + 1))]


def forecast(model: str, demand: Demand, cut: int, *, threads: int = 6, pipeline=None) -> np.ndarray:
    """Dự báo (sản phẩm, 14, 3) chỉ từ dữ liệu trước `cut`."""
    # Cắt hẳn mảng để không model nào có đường đọc tương lai
    past = Demand(demand.product_ids, demand.units[:, :cut], demand.first, demand.start)
    if model.startswith("lgbm_"):
        from demand_forecast import gbm

        return gbm.fit_predict(past, cut, model.removeprefix("lgbm_"), threads=threads)
    if model == "chronos2":
        from demand_forecast import chronos2

        return chronos2.predict(pipeline or chronos2.load_pipeline(threads), past, cut)
    return getattr(baselines, model)(past.units, past.first)


def run(demand: Demand, out: Path, models: list[str], split: str, threads: int) -> None:
    out.mkdir(parents=True, exist_ok=True)
    pipeline = None
    for model in models:
        for cut in cutoffs(demand.days, split):
            path = out / f"{model}-{demand.day(cut)}.npz"
            if path.exists():
                continue
            if model == "chronos2" and pipeline is None:
                from demand_forecast import chronos2

                pipeline = chronos2.load_pipeline(threads)
            started = time.perf_counter()
            values = forecast(model, demand, cut, threads=threads, pipeline=pipeline)
            seconds = time.perf_counter() - started
            np.savez_compressed(path, forecast=values, seconds=seconds)
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
            print(f"{model} {demand.day(cut)}: {seconds:.1f}s, đỉnh RAM {peak:.0f} MB", flush=True)


def report(demand: Demand, out: Path, split: str) -> dict:
    cuts = cutoffs(demand.days, split)
    rows, seconds = {"regular": [], "sparse": []}, {}
    collected = {g: {m: [] for m in MODELS} for g in rows}
    keys = {g: ([], []) for g in rows}
    models = [m for m in MODELS if all((out / f"{m}-{demand.day(c)}.npz").exists() for c in cuts)]
    for cut in cuts:
        actual = demand.units[:, cut:cut + HORIZON].astype(np.float32)
        scale = baselines.seasonal_scale(demand.units[:, :cut], demand.first, 1)
        eligible, regular = demand.eligible(cut), demand.regular(cut)
        masks = {"regular": eligible & regular, "sparse": eligible & ~regular}
        for group, mask in masks.items():
            index = np.flatnonzero(mask)
            rows[group].append(len(index))
            keys[group][0].append(index)
            keys[group][1].append(np.full(len(index), cut))
        for model in models:
            with np.load(out / f"{model}-{demand.day(cut)}.npz") as saved:
                values = saved["forecast"]
                seconds.setdefault(model, []).append(round(float(saved["seconds"]), 2))
            for group, mask in masks.items():
                collected[group][model].append(per_product(actual[mask], values[mask], scale[mask]))
    groups = {}
    for group in rows:
        parts = {m: {k: np.concatenate([p[k] for p in collected[group][m]]) for k in collected[group][m][0]}
                 for m in models}
        product, origin = (np.concatenate(k) for k in keys[group])
        groups[group] = {
            "products_per_origin": rows[group],
            "units": int(parts[REFERENCE]["demand"].sum()),
            "mase_undefined": int((parts[REFERENCE]["mase_n"] == 0).sum()),
            "models": summarise(parts, product, origin, REFERENCE),
        }
    result = {
        "split": split, "cutoffs": [str(demand.day(c)) for c in cuts], "horizon": HORIZON,
        "reference": REFERENCE, "seconds_per_origin": seconds, "groups": groups,
        "choice": choose(groups),
    }
    (out / f"report-{split}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
    return result


def choose(groups: dict) -> dict:
    """Mỗi nhóm lấy ứng viên WQL thấp nhất **trong số thắng** seasonal naive; không có thì null."""
    choice = {}
    for group, result in groups.items():
        winners = [m for m in CANDIDATES if result["models"].get(m, {}).get("beats_reference")]
        choice[group] = min(winners, key=lambda m: result["models"][m]["wql"]["value"], default=None)
    return choice


def show(result: dict) -> None:
    def cell(x):
        return f"{x['value']:.3f} [{x['ci95'][0]:.3f}–{x['ci95'][1]:.3f}]"

    for group, data in result["groups"].items():
        print(f"\n### {group}: {data['products_per_origin']} sản phẩm/điểm cắt, {data['units']} lượt, "
              f"MASE không xác định {data['mase_undefined']}")
        print("| Model | WQL | Tỉ số WQL so với naive | Điểm cắt thắng | MASE | Phủ p90 | WQL p10/p50/p90 "
              "| Đáp ứng khi cùng lượng hàng | Đáp ứng (cộng p90) | Đủ hàng | Hàng/nhu cầu | Đáp ứng (gộp) | Đủ hàng | Hàng/nhu cầu |")
        print("|" + "---|" * 14)
        for m, r in data["models"].items():
            print(f"| {m} | {cell(r['wql'])} | {cell(r['wql_vs_' + REFERENCE])} | {r['origins_won']}/{len(result['cutoffs'])} "
                  f"| {cell(r['mase'])} | {r['coverage_p90']['value']:.3f} "
                  f"| {r['wql_p10']['value']:.3f}/{r['wql_p50']['value']:.3f}/{r['wql_p90']['value']:.3f} "
                  f"| {cell(r['fill_rate_equal_stock'])} "
                  f"| {cell(r['fill_rate_sum_p90'])} | {r['full_rate_sum_p90']['value']:.3f} | {r['stock_ratio_sum_p90']['value']:.2f} "
                  f"| {cell(r['fill_rate_pooled'])} | {r['full_rate_pooled']['value']:.3f} | {r['stock_ratio_pooled']['value']:.2f} |")
    print("\nGiây mỗi điểm cắt:", {m: round(float(np.mean(s)), 1) for m, s in result["seconds_per_origin"].items()})
    print("Model chọn:", result["choice"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("run", "report"))
    parser.add_argument("--demand", type=Path, default=Path("data/forecast/demand"))
    parser.add_argument("--out", type=Path, default=Path("data/forecast/backtest"))
    parser.add_argument("--models", nargs="+", choices=MODELS, default=[m for m in MODELS if m != "chronos2"])
    parser.add_argument("--split", choices=("report", "tuning"), default="report")
    parser.add_argument("--threads", type=int, default=6)
    args = parser.parse_args()
    demand = load(args.demand)
    if args.action == "run":
        run(demand, args.out, args.models, args.split, args.threads)
    else:
        show(report(demand, args.out, args.split))


if __name__ == "__main__":
    main()
