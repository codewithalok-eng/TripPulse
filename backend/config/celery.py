import os

from celery import Celery
from celery.schedules import crontab
from kombu import Queue

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")

app = Celery("trippulse")
app.config_from_object("django.conf:settings", namespace="CELERY")

app.conf.task_queues = (
    Queue("default"),
    Queue("search"),
    Queue("collection"),
    Queue("extraction"),
    Queue("intelligence"),
    Queue("reporting"),
)
app.conf.task_default_queue = "default"
app.conf.beat_schedule = {
    "dispatch-scheduled-hotel-searches": {
        "task": "apps.search.tasks.dispatch_scheduled_searches_task",
        "schedule": crontab(minute="*"),
    },
}

app.autodiscover_tasks()
