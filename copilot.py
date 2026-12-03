
import json
import numpy as np
import pandas as pd
from typing import Literal
from pydantic import BaseModel, Field

class RetentionBrief(BaseModel):
    subscriber_id: str
    risk_band: Literal["High", "Medium", "Low"]
    recommended_action: str
    policy_source: str

print("Copilot file created successfully!")

def get_subscriber_facts(conn, subscriber_id):

    query = """
    SELECT
        s.subscriber_id,
        s.tenure_months,
        COALESCE(
            SUM(
                CASE
                    WHEN LOWER(r.status) = 'failed'
                    AND DATE(r.recharge_date)
                        BETWEEN '2025-10-01' AND '2026-03-31'
                    THEN 1
                    ELSE 0
                END
            ), 0
        ) AS n_failed_6m
    FROM subscribers s
    LEFT JOIN recharges r
        ON s.subscriber_id = r.subscriber_id
    WHERE s.subscriber_id = ?
    GROUP BY s.subscriber_id, s.tenure_months
    """

    result = pd.read_sql_query(
        query, conn, params=(subscriber_id,)
    )

    if result.empty:
        raise ValueError(f"Subscriber not found: {subscriber_id}")

    return result.iloc[0]

FEATURE_COLUMNS = [
    "tenure_months", "age", "add_on_count",
    "monthly_recharge_inr", "hours_watched_per_week",
    "hd_hours_per_week", "sports_hours_per_week",
    "channels_watched", "support_calls_90d",
    "n_success_6m", "n_failed_6m", "recency_days",
    "city", "plan_id", "payment_mode", "auto_renew"
]

def rescore_subscriber(model, subscribers, subscriber_id, original_probability):

    row = subscribers[
        subscribers["subscriber_id"] == subscriber_id
    ].copy()

    if row.empty:
        raise ValueError("Subscriber not found in feature data")

    X = row[FEATURE_COLUMNS].replace({None: np.nan})

    new_probability = float(model.predict_proba(X)[0, 1])

    assert round(new_probability, 4) == round(float(original_probability), 4), \
        "Re-scored probability does not match Part B probability"

    if new_probability >= 0.40:
        risk_band = "High"
    elif new_probability >= 0.20:
        risk_band = "Medium"
    else:
        risk_band = "Low"

    return new_probability, risk_band

def get_segment(segments, subscriber_id):

    result = segments.loc[
        segments["subscriber_id"] == subscriber_id,
        "segment_name"
    ]

    if result.empty:
        raise ValueError("Segment not found")

    return result.iloc[0]

def get_policy_context(question, retrieve_fn):
    results = retrieve_fn(question, k=3)

    if not results:
        raise ValueError("No policy chunks retrieved")

    context = "\n\n".join(
        f"[{item['source']}]\n{item['text']}"
        for item in results
    )

    return context, results

def generate_retention_brief(subscriber_id, risk_band, tenure_months,
                             n_failed, segment, policy_context,
                             policy_files, call_llm):

    system_message = """
RETENTION BRIEF

You are a Tata Play retention assistant.
Use ONLY the provided policy context.
Return exactly one valid JSON object and nothing else.
Do not invent policies or recommendations.
"""

    user_message = f"""FACTS:
subscriber_id: {subscriber_id}
risk_band: {risk_band}
tenure_months: {int(tenure_months)}
failed_recharges_6m: {int(n_failed)}
segment: {segment}

POLICY CONTEXT:
{policy_context}
"""

    for attempt in range(3):
        try:
            response = call_llm([
                {"role": "system", "content": system_message},
                {"role": "user", "content": user_message}
            ])

            data = json.loads(response)
            brief = RetentionBrief.model_validate(data)

            if brief.subscriber_id != subscriber_id:
                raise ValueError("Incorrect subscriber ID")

            if brief.risk_band != risk_band:
                raise ValueError("Incorrect risk band")

            if brief.policy_source not in policy_files:
                raise ValueError("Invalid policy filename")

            return brief

        except Exception as error:
            if attempt == 2:
                raise ValueError(
                    f"Brief generation failed after 3 attempts: {error}"
                )

def build_brief(subscriber_id):

    import sqlite3
    import joblib
    from pathlib import Path
    from features import build_recharge_features
    from llm_client import call_llm

    # Load project files
    conn = sqlite3.connect("/content/tataplay.db")

    subscribers = pd.read_csv("/content/subscribers.csv")
    recharges = pd.read_csv("/content/recharges.csv")
    priority = pd.read_csv("/content/retention_priority.csv")
    segments = pd.read_csv("/content/segments.csv")
    model = joblib.load("/content/churn_model.joblib")

    # Get subscriber facts from SQL
    facts = get_subscriber_facts(conn, subscriber_id)

    tenure_months = int(facts["tenure_months"])
    n_failed = int(facts["n_failed_6m"])

    # Build features and rescore
    subscribers = build_recharge_features(recharges, subscribers)

    original_probability = priority.loc[
        priority["subscriber_id"] == subscriber_id,
        "churn_probability"
    ].iloc[0]

    probability, risk_band = rescore_subscriber(
        model, subscribers, subscriber_id, original_probability
    )

    # Get segment
    segment = get_segment(segments, subscriber_id)

    # Retrieve relevant policies
    question = (
        f"retention offer for a {risk_band} risk subscriber "
        f"with {tenure_months} months tenure and "
        f"{n_failed} failed recharges"
    )

    policy_context, results = get_policy_context(
        question, retrieve_fn
    )

    policy_files = {
        path.name for path in Path("/content").glob("*.txt")
    }

    # Generate validated brief
    brief = generate_retention_brief(
        subscriber_id,
        risk_band,
        tenure_months,
        n_failed,
        segment,
        policy_context,
        policy_files,
        call_llm
    )

    conn.close()

    return {
        "subscriber_id": subscriber_id,
        "churn_probability": float(probability),
        "tenure_months": tenure_months,
        "n_failed_6m": n_failed,
        "risk_band": risk_band,
        "segment": segment,
        "brief": brief.model_dump()
    }
