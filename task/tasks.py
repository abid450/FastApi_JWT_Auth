# tasks.py
import asyncio
import logging
from celery import shared_task
from celery.exceptions import MaxRetriesExceededError

from celery import celery_app
from email_service import (
    send_email_async,
    build_otp_html,
    build_welcome_html,
)
from config import settings

logger = logging.getLogger(__name__)


# ============================================================
# ✅ ১. OTP ইমেইল টাস্ক
# ============================================================
@celery_app.task(
    name="tasks.send_otp_email",
    bind=True,
    max_retries=3,
    default_retry_delay=15,        # ১৫ সেকেন্ড পর retry
    autoretry_for=(Exception,),
    retry_backoff=True,            # exponential backoff
    retry_backoff_max=120,         # সর্বোচ্চ ২ মিনিট
    retry_jitter=True,
)
def send_otp_email(self, to_email: str, first_name: str, otp: str):
    """
    OTP ইমেইল পাঠানোর টাস্ক।
    ব্যর্থ হলে ৩ বার retry করবে (backoff সহ)।
    """
    task_id = self.request.id
    logger.info(f"[OTP] Task {task_id} started → {to_email}")

    try:
        html = build_otp_html(
            first_name=first_name,
            otp=otp,
            ttl_minutes=settings.OTP_TTL_SECONDS // 60,
        )
        text = (
            f"আপনার OTP: {otp}\n"
            f"মেয়াদ: {settings.OTP_TTL_SECONDS // 60} মিনিট।"
        )

        asyncio.run(
            send_email_async(
                to=to_email,
                subject=f"{settings.APP_NAME} — ইমেইল ভেরিফিকেশন OTP",
                html_body=html,
                text_body=text,
            )
        )

        logger.info(f"[OTP] ✅ Email sent to {to_email}")
        return {"status": "sent", "to": to_email, "task_id": task_id}

    except Exception as exc:
        logger.exception(f"[OTP] ❌ Failed for {to_email} (attempt {self.request.retries + 1})")
        try:
            raise self.retry(exc=exc)
        except MaxRetriesExceededError:
            logger.error(f"[OTP] Max retries exceeded for {to_email}")
            return {"status": "failed", "to": to_email, "error": str(exc)}


# ============================================================
# ✅ ২. Welcome ইমেইল টাস্ক
# ============================================================
@celery_app.task(
    name="tasks.send_welcome_email",
    bind=True,
    max_retries=2,
    default_retry_delay=30,
)
def send_welcome_email(self, to_email: str, first_name: str):
    """
    OTP ভেরিফাই হওয়ার পর ওয়েলকাম ইমেইল।
    ব্যর্থ হলেও non-critical — max 2 retry।
    """
    try:
        html = build_welcome_html(first_name)
        asyncio.run(
            send_email_async(
                to=to_email,
                subject=f"স্বাগতম {settings.APP_NAME}-এ 🎉",
                html_body=html,
                text_body=f"স্বাগতম {first_name}! আপনার অ্যাকাউন্ট ভেরিফাইড।",
            )
        )
        logger.info(f"[WELCOME] ✅ Sent to {to_email}")
        return {"status": "sent", "to": to_email}

    except Exception as exc:
        logger.exception(f"[WELCOME] ❌ Failed for {to_email}")
        try:
            raise self.retry(exc=exc)
        except MaxRetriesExceededError:
            return {"status": "failed", "to": to_email, "error": str(exc)}


# ============================================================
# ✅ ৩. জেনেরিক ইমেইল টাস্ক (ভবিষ্যতে ব্যবহারের জন্য)
# ============================================================
@celery_app.task(
    name="tasks.send_generic_email",
    bind=True,
    max_retries=3,
    default_retry_delay=20,
)
def send_generic_email(self, to_email: str, subject: str, html_body: str, text_body: str = ""):
    """
    যেকোনো ইমেইল পাঠানোর জেনেরিক টাস্ক।
    পাসওয়ার্ড রিসেট, নোটিফিকেশন ইত্যাদিতে ব্যবহার করা যাবে।
    """
    try:
        asyncio.run(
            send_email_async(
                to=to_email,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
            )
        )
        logger.info(f"[GENERIC] ✅ Sent '{subject}' to {to_email}")
        return {"status": "sent", "to": to_email, "subject": subject}

    except Exception as exc:
        logger.exception(f"[GENERIC] ❌ Failed for {to_email}")
        try:
            raise self.retry(exc=exc)
        except MaxRetriesExceededError:
            return {"status": "failed", "to": to_email, "error": str(exc)}


# ============================================================
# ✅ ৪. পাসওয়ার্ড রিসেট টাস্ক (ভবিষ্যতের জন্য)
# ============================================================
@celery_app.task(
    name="tasks.send_password_reset_email",
    bind=True,
    max_retries=3,
    default_retry_delay=15,
)
def send_password_reset_email(self, to_email: str, reset_link: str):
    html = f"""
    <div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;
                background:#fff;padding:32px;border-radius:12px;
                border:1px solid #d3ded9">
      <h2 style="color:#0b6e4f;margin:0 0 16px">পাসওয়ার্ড রিসেট</h2>
      <p style="color:#10231e;line-height:1.6">
        নিচের বাটনে ক্লিক করে পাসওয়ার্ড রিসেট করুন। লিংকটি ১৫ মিনিটের জন্য বৈধ।
      </p>
      <div style="text-align:center;margin:28px 0">
        <a href="{reset_link}"
           style="display:inline-block;background:#0b6e4f;color:#fff;
                  text-decoration:none;padding:12px 28px;border-radius:8px;
                  font-weight:600">
          পাসওয়ার্ড রিসেট করুন
        </a>
      </div>
      <p style="color:#8fa69d;font-size:12px">
        আপনি যদি অনুরোধ না করে থাকেন, এই ইমেইল উপেক্ষা করুন।
      </p>
    </div>
    """
    try:
        asyncio.run(
            send_email_async(
                to=to_email,
                subject="পাসওয়ার্ড রিসেট লিংক",
                html_body=html,
                text_body=f"রিসেট লিংক: {reset_link}",
            )
        )
        logger.info(f"[RESET] ✅ Sent to {to_email}")
        return {"status": "sent", "to": to_email}

    except Exception as exc:
        logger.exception(f"[RESET] ❌ Failed for {to_email}")
        try:
            raise self.retry(exc=exc)
        except MaxRetriesExceededError:
            return {"status": "failed", "to": to_email}