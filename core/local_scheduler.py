"""Local zero-cost update schedule inspector.

Uses local database job timestamps (never paid cloud schedulers).
Detects pending updates on app startup if the computer was previously offline.
Never claims updates happen while the machine is powered off.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from database.models import IngestionJob


@dataclass(frozen=True)
class ScheduleTaskStatus:
    task_key: str
    label: str
    cadence_label: str
    last_success_at: datetime | None
    is_due: bool
    status_note: str


DEFAULT_CADENCES = [
    ("sync_nse_master", "NSE Company Master (EQUITY_L.csv)", "Daily (24h)", timedelta(hours=24)),
    (
        "sync_nse_mcp_prices",
        "NSE MCP Delayed Market Prices (1–3 min delay)",
        "Every 15 min when online",
        timedelta(minutes=15),
    ),
    (
        "sync_nse_mcp_history",
        "NSE Bhavcopy EOD Historical Prices",
        "Daily after market close (24h)",
        timedelta(hours=24),
    ),
]


def get_local_schedule_status(session: Session) -> list[ScheduleTaskStatus]:
    """Evaluate which local zero-cost sync tasks are up-to-date or due on startup."""
    now = datetime.now(UTC)
    statuses: list[ScheduleTaskStatus] = []

    for job_key, label, cadence_lbl, interval in DEFAULT_CADENCES:
        last_job = session.scalar(
            select(IngestionJob)
            .where(IngestionJob.job_name == job_key, IngestionJob.status == "completed")
            .order_by(desc(IngestionJob.completed_at))
            .limit(1)
        )
        if last_job is None or last_job.completed_at is None:
            statuses.append(
                ScheduleTaskStatus(
                    task_key=job_key,
                    label=label,
                    cadence_label=cadence_lbl,
                    last_success_at=None,
                    is_due=True,
                    status_note="Pending initial sync (run locally when online).",
                )
            )
            continue

        last_dt = last_job.completed_at
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=UTC)
        age = now - last_dt
        is_due = age >= interval
        statuses.append(
            ScheduleTaskStatus(
                task_key=job_key,
                label=label,
                cadence_label=cadence_lbl,
                last_success_at=last_dt,
                is_due=is_due,
                status_note=(
                    f"Update due (last completed {last_dt.strftime('%Y-%m-%d %H:%M UTC')})."
                    if is_due
                    else f"Up to date (synced {last_dt.strftime('%Y-%m-%d %H:%M UTC')})."
                ),
            )
        )
    return statuses
