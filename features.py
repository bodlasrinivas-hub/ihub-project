import pandas as pd

def build_recharge_features(recharges, subscribers):

    recharges = recharges.copy()
    subscribers = subscribers.copy()

    recharges["recharge_date"] = pd.to_datetime(
        recharges["recharge_date"]
    )

    as_of_date = pd.Timestamp("2026-03-31")
    start_date = pd.Timestamp("2025-10-01")

    last_6m = recharges[
        (recharges["recharge_date"] >= start_date) &
        (recharges["recharge_date"] <= as_of_date)
    ].copy()

    success = last_6m[
        last_6m["status"].str.lower() == "success"
    ]

    failed = last_6m[
        last_6m["status"].str.lower() == "failed"
    ]

    success_count = success.groupby("subscriber_id").size()
    failed_count = failed.groupby("subscriber_id").size()

    all_success = recharges[
        (recharges["status"].str.lower() == "success") &
        (recharges["recharge_date"] <= as_of_date)
    ]

    last_success_date = all_success.groupby(
        "subscriber_id"
    )["recharge_date"].max()

    subscribers["n_success_6m"] = (
        subscribers["subscriber_id"].map(success_count).fillna(0)
    )

    subscribers["n_failed_6m"] = (
        subscribers["subscriber_id"].map(failed_count).fillna(0)
    )

    subscribers["recency_days"] = (
        as_of_date -
        subscribers["subscriber_id"].map(last_success_date)
    ).dt.days

    return subscribers