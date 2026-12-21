"""Offline cost projection for Engawa multi-character dialogue; not a billing implementation."""
import argparse
from decimal import Decimal as D

# DeepSeek Flash pricing verified 2026-12-22 (USD per million tokens).
PRICE_OFF = (D("0.003"), D("0.15"), D("0.6"))
FX = D("165")
LEGACY_CHAT_BUCKET = D("120")  # Existing app, not a research target.
LEGACY_MONTH_CAP = D("500")


def project(hours, calls_per_min, hit, miss, output, peak_fraction, fx=FX, chat_budget=None, month_budget=None):
    hours, calls_per_min, peak_fraction, fx = map(lambda x: D(str(x)), (hours, calls_per_min, peak_fraction, fx))
    if hours < 0 or calls_per_min < 0 or min(hit, miss, output) < 0 or not 0 <= peak_fraction <= 1 or fx <= 0:
        raise ValueError("invalid projection inputs")
    chat_budget = None if chat_budget is None else D(str(chat_budget))
    month_budget = None if month_budget is None else D(str(month_budget))
    if any(b is not None and b < 0 for b in (chat_budget, month_budget)):
        raise ValueError("negative budget")
    calls = hours * 60 * calls_per_min
    per_call = sum(D(n)*p for n, p in zip((hit, miss, output), PRICE_OFF)) / 1_000_000 * (1 + peak_fraction) * fx
    total = per_call * calls
    return {
        "calls": calls,
        "yen_per_call": per_call,
        "yen": total,
        "chat_bucket_max_calls_per_min": chat_budget / (per_call * hours * 60) if chat_budget is not None and per_call and hours else None,
        "all_other_features_yen_before_total_cap": max(D(0), month_budget - total) if month_budget is not None else None,
    }


def self_test():
    assert project(60, 2, 2000, 600, 200, 0)["yen"] == D("256.608")
    assert project(60, 2, 2000, 600, 200, 1)["yen"] == D("513.216")
    assert project(60, 2, 0, 2600, 200, 0)["yen"] == D("605.88")
    assert project(60, 2, 2400, 200, 100, 0)["yen"] == D("115.4736")
    assert project(0, 1, 1, 1, 1, 0, chat_budget=120)["chat_bucket_max_calls_per_min"] is None
    assert project(60, 2, 2000, 600, 200, 0)["all_other_features_yen_before_total_cap"] is None
    assert project(60, 2, 2000, 600, 200, 0, month_budget=500)["all_other_features_yen_before_total_cap"] == D("243.392")
    try:
        project(60, 1, 1, 1, 1, 2)
        raise AssertionError("invalid peak fraction accepted")
    except ValueError:
        pass


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--hours", default="60")
    p.add_argument("--calls-per-min", default="6")
    p.add_argument("--hit", type=int, default=2000)
    p.add_argument("--miss", type=int, default=600)
    p.add_argument("--output", type=int, default=200)
    p.add_argument("--peak-fraction", default="0.5")
    p.add_argument("--fx", default="165")
    p.add_argument("--chat-budget", help="optional JPY planning scenario (not enforced)")
    p.add_argument("--month-budget", help="optional JPY planning scenario (not enforced)")
    p.add_argument("--legacy-budget", action="store_true", help="show existing app 120/500 ceilings for comparison only")
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        self_test()
        print("8 offline assertions passed")
        return
    for key, value in project(a.hours, a.calls_per_min, a.hit, a.miss, a.output, a.peak_fraction, a.fx, a.chat_budget if a.chat_budget is not None else (LEGACY_CHAT_BUCKET if a.legacy_budget else None), a.month_budget if a.month_budget is not None else (LEGACY_MONTH_CAP if a.legacy_budget else None)).items():
        print(f"{key}: {value:.4f}" if value is not None else f"{key}: n/a")


if __name__ == "__main__":
    main()
