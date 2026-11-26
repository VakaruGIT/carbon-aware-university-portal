"""One scan, end to end (decision 042): read the records, build the features, let the Isolation
Forest flag rows, write the reasons, store the run with its warnings. Plus the night loop that
decides when the scan runs. Docs: services/anomaly-service/README.md -> How a scan works."""

import logging
import threading
import time
from datetime import datetime, timedelta
from datetime import time as clock_time

from sqlalchemy import Connection, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app import clients, clock, config, db, features, model, reasons, window
from app.metrics import (
    LAST_SCAN,
    REASON_FALLBACKS,
    REASONS,
    ROWS_SCORED,
    SCAN_CARBON,
    SCAN_FAILURES,
    SCAN_SECONDS,
    SCANS,
    WARNINGS,
)
from app.models import Flag, Run

log = logging.getLogger("anomaly-service")

LOCK_KEY = 42_042  # pg advisory lock: one scan at a time, also with several replicas


class ScanBusy(Exception):
    """Another scan holds the lock."""


def session() -> Session:
    return sessionmaker(db.get_engine(), expire_on_commit=False)()


def scanned_since(db_session: Session, begin: datetime) -> bool:
    """A green or deadline scan started in this night already (manual ones do not count)."""
    count = db_session.scalar(
        select(func.count())
        .select_from(Run)
        .where(
            Run.started_at >= begin,
            Run.trigger.in_([window.Trigger.GREEN, window.Trigger.DEADLINE]),
        )
    )
    return bool(count)


def history_start(now: datetime) -> datetime:
    """HISTORY_WEEKS full weeks before this week's Monday 00:00 UTC, plus this week so far: the
    same weeks the seed writes, whatever day the scan runs."""
    monday = datetime.combine(now.date() - timedelta(days=now.weekday()), clock_time(0), now.tzinfo)
    return monday - timedelta(weeks=config.history_weeks())


def release(lock: Connection) -> None:
    """Give the scan lock back. If that fails (database gone), close the connection instead of
    returning it to the pool: PostgreSQL then drops its locks, and the next scan is not stuck
    as "busy" until the pod restarts."""
    try:
        lock.execute(text("select pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
    except Exception:
        log.warning("scan lock not released, dropping the connection")
        lock.invalidate()


def run_scan(
    trigger: window.Trigger,
    region: clients.Region | None,
    carbon: float | None,
    night_begin: datetime | None = None,
) -> Run:
    """Scan now. Raises ScanBusy when another scan runs, clients.ServiceError when attendance
    cannot be read (nothing is stored then). With `night_begin`, a night scan is skipped if
    another replica did it a moment ago (checked under the lock)."""
    started = clock.now()
    began = time.monotonic()
    # AUTOCOMMIT: the lock is held by the connection, not by a transaction left open for the
    # whole scan.
    with db.get_engine().connect().execution_options(isolation_level="AUTOCOMMIT") as lock:
        if not lock.scalar(text("select pg_try_advisory_lock(:key)"), {"key": LOCK_KEY}):
            raise ScanBusy
        try:
            with session() as db_session:
                if night_begin is not None and scanned_since(db_session, night_begin):
                    raise ScanBusy
            records = clients.fetch_records(history_start(started), started)
            rows = features.build_rows(records)
            flags = model.find(rows, config.contamination())
            texts = reasons.explain([flag.row for flag in flags])
            with session() as db_session:
                run = Run(
                    started_at=started,
                    finished_at=clock.now(),
                    trigger=trigger,
                    region=region,
                    carbon=carbon,
                    rows_scored=len(rows),
                    flagged=len(flags),
                )
                db_session.add(run)
                db_session.flush()
                db_session.add_all(
                    Flag(
                        run_id=run.id,
                        student_id=flag.row.student_id,
                        course_id=flag.row.course_id,
                        teacher_id=flag.row.teacher_id,
                        score=round(flag.score, 4),
                        features=flag.row.numbers(),
                        reason=reason.text,
                        reason_source=reason.source,
                    )
                    for flag, reason in zip(flags, texts, strict=True)
                )
                db_session.commit()
        finally:
            release(lock)
    SCANS.labels(trigger=trigger).inc()
    ROWS_SCORED.set(len(rows))
    WARNINGS.set(len(flags))
    REASON_FALLBACKS.inc(sum(r.source == reasons.ReasonSource.TEMPLATE for r in texts))
    for source in reasons.ReasonSource:
        REASONS.labels(source=source).inc(sum(r.source == source for r in texts))
    SCAN_SECONDS.set(time.monotonic() - began)
    if carbon is not None:
        SCAN_CARBON.set(carbon)
    LAST_SCAN.set(clock.timestamp())
    log.info("scan %s: %d rows, %d warnings", trigger, len(rows), len(flags))
    return run


def tick() -> window.Trigger | None:
    """One loop round: inside the night window and not scanned yet, ask the grid, maybe scan.
    Returns the trigger of a scan that ran, else None."""
    now = clock.now()
    begin = window.night_start(now, config.night_start(), config.night_end())
    if begin is None:
        return None
    with session() as db_session:
        if scanned_since(db_session, begin):
            return None
    region, carbon = clients.best_region()
    trigger = window.decide(
        now,
        False,
        carbon,
        config.night_start(),
        config.night_end(),
        config.deadline(),
        config.green_threshold(),
    )
    if trigger is None:
        return None
    try:
        run_scan(trigger, region, carbon, night_begin=begin)
    except ScanBusy:
        return None
    except clients.ServiceError as error:
        SCAN_FAILURES.inc()
        log.warning("scan failed, next try in the next round: %s", error)
        return None
    return trigger


def run_forever(stop: threading.Event) -> None:
    """The night loop (decision 042, the pattern of decision 011): a round now, then every
    LOOP_SECONDS. An error in one round is logged; the loop goes on."""
    while not stop.is_set():
        try:
            tick()
        except Exception:
            SCAN_FAILURES.inc()
            log.exception("loop round failed")
        stop.wait(config.loop_seconds())
