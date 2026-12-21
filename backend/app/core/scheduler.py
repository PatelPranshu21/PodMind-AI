from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import get_settings
from app.services.email_digest_service import email_digest_service
from app.services.monitoring_service import monitoring_service


class MonitoringScheduler:
    def __init__(self) -> None:
        self._scheduler: BackgroundScheduler | None = None
        self._paused: bool = False
        self._last_error: str | None = None

    @property
    def is_running(self) -> bool:
        return bool(self._scheduler and self._scheduler.running)

    @property
    def last_error(self) -> str | None:
        return self._last_error

    def get_runtime_status(self) -> dict[str, object]:
        has_job = bool(
            self.is_running
            and self._scheduler is not None
            and self._scheduler.get_job("podmind_episode_monitoring") is not None
        )
        enabled = bool(has_job and not self._paused)
        if enabled:
            return {"enabled": True, "status": "enabled", "error": None}
        if self._last_error:
            return {"enabled": False, "status": "not_enabled", "error": self._last_error}
        return {
            "enabled": False,
            "status": "not_enabled",
            "error": "Automatic monitoring scheduler is not running.",
        }

    @property
    def is_paused(self) -> bool:
        return self._paused

    @property
    def next_run_time(self) -> datetime | None:
        if not self.is_running or self._paused or self._scheduler is None:
            return None
        job = self._scheduler.get_job("podmind_episode_monitoring")
        return job.next_run_time if job is not None else None

    def pause(self) -> bool:
        self._paused = True
        if self._scheduler is not None and self._scheduler.running:
            job = self._scheduler.get_job("podmind_episode_monitoring")
            if job is not None:
                job.pause()
        return True

    def resume(self) -> bool:
        self._paused = False
        if self._scheduler is not None and self._scheduler.running:
            job = self._scheduler.get_job("podmind_episode_monitoring")
            if job is not None:
                job.resume()
            return True
        return self.start(enabled=True)

    def start(self, enabled: bool | None = None, interval_hours: int | None = None) -> bool:
        settings = get_settings()
        should_enable_monitoring = settings.MONITORING_ENABLED if enabled is None else enabled
        should_enable_email = settings.EMAIL_SCHEDULER_ENABLED and settings.EMAIL_ENABLED
        hours = settings.MONITORING_INTERVAL_HOURS if interval_hours is None else interval_hours
        hours = max(4, min(hours, 24))

        if not should_enable_monitoring and not should_enable_email:
            return False

        if self._scheduler is not None and self._scheduler.running:
            return True

        self._paused = False
        scheduler = BackgroundScheduler(timezone="UTC")
        if should_enable_monitoring:
            scheduler.add_job(
                monitoring_service.run_scheduled_check,
                trigger=IntervalTrigger(hours=hours),
                id="podmind_episode_monitoring",
                replace_existing=True,
                max_instances=1,
                coalesce=True,
            )
        if should_enable_email:
            scheduler.add_job(
                email_digest_service.run_scheduled_batch,
                trigger=IntervalTrigger(minutes=15),
                id="podmind_email_digest_scheduler",
                replace_existing=True,
                max_instances=1,
                coalesce=True,
            )
        try:
            scheduler.start()
            self._scheduler = scheduler
            self._last_error = None
            return True
        except Exception as exc:
            self._last_error = f"Monitoring scheduler failed to start: {exc}"
            self._scheduler = None
            return False

    def shutdown(self) -> None:
        self._paused = False
        if self._scheduler is not None:
            if self._scheduler.running:
                self._scheduler.shutdown(wait=False)
            self._scheduler = None


monitoring_scheduler = MonitoringScheduler()
