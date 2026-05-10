"""
Data quality report queries against StarRocks.
All table names come from config.TABLES — never hard-coded here.
"""

from __future__ import annotations
import pandas as pd
from .client import query_to_df
from config.settings import TABLES


def get_dq_summary(dataset_urn: str, last_n_runs: int = 10) -> pd.DataFrame:
    """
    Return the last N DQ run summaries for a dataset.
    Columns: run_id, run_date, total_rules, passed, failed, warning, score_pct
    """
    sql = f"""
        SELECT
            run_id,
            run_date,
            dataset_urn,
            total_rules,
            passed_rules,
            failed_rules,
            warning_rules,
            ROUND(passed_rules * 100.0 / NULLIF(total_rules, 0), 2) AS score_pct
        FROM {TABLES.dq_summary_table}
        WHERE dataset_urn = %s
        ORDER BY run_date DESC
        LIMIT %s
    """
    return query_to_df(sql, (dataset_urn, last_n_runs))


def get_dq_rule_results(dataset_urn: str, run_id: str | None = None) -> pd.DataFrame:
    """
    Return per-rule DQ results.  If run_id is None, returns the latest run.
    Columns: rule_name, column_name, status, actual_value, threshold, message
    """
    if run_id:
        sql = f"""
            SELECT
                rule_name,
                column_name,
                status,
                actual_value,
                threshold_value,
                failure_message
            FROM {TABLES.dq_rule_results_table}
            WHERE dataset_urn = %s AND run_id = %s
            ORDER BY status DESC, rule_name
        """
        params = (dataset_urn, run_id)
    else:
        # Latest run via subquery
        sql = f"""
            SELECT
                r.rule_name,
                r.column_name,
                r.status,
                r.actual_value,
                r.threshold_value,
                r.failure_message
            FROM {TABLES.dq_rule_results_table} r
            INNER JOIN (
                SELECT dataset_urn, MAX(run_id) AS latest_run
                FROM {TABLES.dq_summary_table}
                WHERE dataset_urn = %s
                GROUP BY dataset_urn
            ) s ON r.dataset_urn = s.dataset_urn AND r.run_id = s.latest_run
            ORDER BY r.status DESC, r.rule_name
        """
        params = (dataset_urn,)

    return query_to_df(sql, params)


def get_dq_anomalies(dataset_urn: str, last_n_days: int = 30) -> pd.DataFrame:
    """
    Return anomalies detected in the last N days.
    Columns: detected_at, column_name, anomaly_type, description, severity
    """
    sql = f"""
        SELECT
            detected_at,
            column_name,
            anomaly_type,
            description,
            severity
        FROM {TABLES.dq_anomaly_table}
        WHERE dataset_urn = %s
          AND detected_at >= DATE_SUB(NOW(), INTERVAL %s DAY)
        ORDER BY detected_at DESC
    """
    return query_to_df(sql, (dataset_urn, last_n_days))


def get_dq_trend(dataset_urn: str, last_n_runs: int = 30) -> pd.DataFrame:
    """
    Return DQ score trend over the last N runs — useful for a line chart.
    """
    sql = f"""
        SELECT
            run_date,
            ROUND(passed_rules * 100.0 / NULLIF(total_rules, 0), 2) AS score_pct
        FROM {TABLES.dq_summary_table}
        WHERE dataset_urn = %s
        ORDER BY run_date DESC
        LIMIT %s
    """
    df = query_to_df(sql, (dataset_urn, last_n_runs))
    return df.sort_values("run_date")
