"""
Profiling result queries against StarRocks.
All table names come from config.TABLES — never hard-coded here.
"""

from __future__ import annotations
import pandas as pd
from .client import query_to_df
from config.settings import TABLES


def get_latest_table_profile(dataset_urn: str) -> pd.DataFrame:
    """
    Return the most recent table-level profile stats.
    Columns: profiled_at, row_count, column_count, size_bytes, duplicate_rows, null_rows
    """
    sql = f"""
        SELECT
            profiled_at,
            row_count,
            column_count,
            size_bytes,
            duplicate_row_count,
            null_row_count
        FROM {TABLES.table_stats_table}
        WHERE dataset_urn = %s
        ORDER BY profiled_at DESC
        LIMIT 1
    """
    return query_to_df(sql, (dataset_urn,))


def get_column_profiles(dataset_urn: str) -> pd.DataFrame:
    """
    Return per-column profiling stats from the latest profiling run.
    Columns: column_name, data_type, null_pct, unique_count, min, max, mean, stddev,
             top_values (JSON string)
    """
    sql = f"""
        SELECT
            c.column_name,
            c.data_type,
            c.null_count,
            c.unique_count,
            c.row_count,
            ROUND(c.null_count * 100.0 / NULLIF(c.row_count, 0), 2)  AS null_pct,
            ROUND(c.unique_count * 100.0 / NULLIF(c.row_count, 0), 2) AS unique_pct,
            c.min_value,
            c.max_value,
            c.mean_value,
            c.stddev_value,
            c.median_value,
            c.top_values_json
        FROM {TABLES.column_stats_table} c
        INNER JOIN (
            SELECT dataset_urn, MAX(profiled_at) AS latest_run
            FROM {TABLES.profiling_runs_table}
            WHERE dataset_urn = %s
            GROUP BY dataset_urn
        ) r ON c.dataset_urn = r.dataset_urn AND c.profiled_at = r.latest_run
        ORDER BY c.column_name
    """
    return query_to_df(sql, (dataset_urn,))


def get_profiling_history(dataset_urn: str, last_n_runs: int = 10) -> pd.DataFrame:
    """
    Return row-count trend across profiling runs — good for spotting data drops/spikes.
    """
    sql = f"""
        SELECT
            profiled_at,
            row_count,
            size_bytes
        FROM {TABLES.table_stats_table}
        WHERE dataset_urn = %s
        ORDER BY profiled_at DESC
        LIMIT %s
    """
    df = query_to_df(sql, (dataset_urn, last_n_runs))
    return df.sort_values("profiled_at")


def get_pipeline_runs(dataset_urn: str, last_n_runs: int = 10) -> pd.DataFrame:
    """
    Return recent pipeline / ingestion run history for a dataset.
    Columns: run_id, started_at, finished_at, status, records_ingested, error_message
    """
    sql = f"""
        SELECT
            run_id,
            started_at,
            finished_at,
            status,
            records_ingested,
            records_failed,
            error_message
        FROM {TABLES.pipeline_runs_table}
        WHERE dataset_urn = %s
        ORDER BY started_at DESC
        LIMIT %s
    """
    return query_to_df(sql, (dataset_urn, last_n_runs))
