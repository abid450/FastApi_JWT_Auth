# task/celery.py  (inside the task/ package, NOT in the project root)
from celery import Celery
from celery.signals import worker_ready, worker_shutdown
from config import settings

celery_app = Celery(
    "attendance_worker",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["task.tasks"],   # worker must import the module that defines the tasks
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Dhaka",
    enable_utc=True,

    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,

    task_soft_time_limit=60,
    task_time_limit=90,

    broker_connection_retry_on_startup=True,
    broker_heartbeat=30,
    broker_connection_max_retries=10,

    result_expires=3600,
    task_ignore_result=False,

    task_default_queue="default",
    # Keys must match the task names declared in @celery_app.task(name="...")
    task_routes={
        "tasks.send_otp_email":            {"queue": "emails"},
        "tasks.send_welcome_email":        {"queue": "emails"},
        "tasks.send_generic_email":        {"queue": "emails"},
        "tasks.send_password_reset_email": {"queue": "emails"},
    },
)


@worker_ready.connect
def on_worker_ready(**kwargs):
    print("Celery worker ready - connected to RabbitMQ")


@worker_shutdown.connect
def on_worker_shutdown(**kwargs):
    print("Celery worker shutdown")