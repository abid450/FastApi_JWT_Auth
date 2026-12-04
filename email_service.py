# email_service.py
import aiosmtplib
from email.message import EmailMessage
from email.utils import formataddr
from config import settings


async def send_email_async(
    to: str,
    subject: str,
    html_body: str,
    text_body: str = "",
) -> None:
    """
    SMTP দিয়ে অ্যাসিনক্রোনাস ইমেইল পাঠায়।
    aiosmtplib ব্যবহার করে, তাই Celery worker-এ asyncio.run() দিয়ে কল করতে হবে।
    """
    msg = EmailMessage()
    msg["From"] = formataddr((settings.APP_NAME, settings.SMTP_FROM))
    msg["To"] = to
    msg["Subject"] = subject

    # প্লেইন টেক্সট ফলব্যাক
    msg.set_content(text_body or "এই ইমেইলটি HTML সাপোর্টকারী ক্লায়েন্টে দেখুন।")
    # HTML ভার্সন
    msg.add_alternative(html_body, subtype="html")

    await aiosmtplib.send(
        msg,
        hostname=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        start_tls=settings.SMTP_USE_TLS,
        username=settings.SMTP_USER,
        password=settings.SMTP_PASSWORD,
        timeout=20,
    )


# ============================================================
# HTML টেমপ্লেট
# ============================================================
def build_otp_html(first_name: str, otp: str, ttl_minutes: int = 10) -> str:
    """সুন্দর, রেসপন্সিভ OTP ইমেইল টেমপ্লেট।"""
    return f"""
    <!DOCTYPE html>
    <html>
    <body style="margin:0;padding:0;background:#eef3f1;font-family:Arial,sans-serif">
      <table width="100%" cellpadding="0" cellspacing="0" style="background:#eef3f1;padding:24px 0">
        <tr><td align="center">
          <table width="480" cellpadding="0" cellspacing="0"
                 style="background:#ffffff;border-radius:12px;overflow:hidden;
                        box-shadow:0 4px 16px rgba(0,0,0,.08)">
            <!-- Header -->
            <tr><td style="background:#0b6e4f;padding:24px;text-align:center">
              <h1 style="margin:0;color:#ffffff;font-size:20px">
                {settings.APP_NAME}
              </h1>
            </td></tr>

            <!-- Body -->
            <tr><td style="padding:32px 28px">
              <h2 style="margin:0 0 12px;color:#10231e;font-size:18px">
                ইমেইল ভেরিফিকেশন
              </h2>
              <p style="margin:0 0 20px;color:#5d716a;line-height:1.6">
                হ্যালো <b style="color:#10231e">{first_name}</b>,<br>
                আপনার অ্যাকাউন্ট ভেরিফাই করতে নিচের OTP কোডটি ব্যবহার করুন।
              </p>

              <!-- OTP Box -->
              <div style="background:#f3f8f5;border:1px solid #d3ded9;
                          border-radius:8px;padding:20px;text-align:center;margin:24px 0">
                <div style="font-size:34px;letter-spacing:10px;font-weight:bold;
                            color:#0b6e4f;font-family:'Courier New',monospace">
                  {otp}
                </div>
              </div>

              <p style="margin:20px 0 0;color:#5d716a;font-size:14px;line-height:1.6">
                ⏱️ কোডটির মেয়াদ <b>{ttl_minutes} মিনিট</b>।<br>
                আপনি যদি এই রেজিস্ট্রেশন না করে থাকেন, এই ইমেইলটি উপেক্ষা করুন।
              </p>
            </td></tr>

            <!-- Footer -->
            <tr><td style="background:#f8faf9;padding:16px 28px;text-align:center;
                          border-top:1px solid #e5ede9">
              <p style="margin:0;color:#8fa69d;font-size:12px">
                © {settings.APP_NAME} · স্বয়ংক্রিয় ইমেইল, উত্তর দেবেন না।
              </p>
            </td></tr>
          </table>
        </td></tr>
      </table>
    </body>
    </html>
    """


def build_welcome_html(first_name: str) -> str:
    """ওয়েলকাম ইমেইল টেমপ্লেট।"""
    return f"""
    <div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;
                background:#ffffff;border-radius:12px;padding:32px;
                border:1px solid #d3ded9">
      <h1 style="color:#0b6e4f;margin:0 0 16px">স্বাগতম, {first_name}! 🎉</h1>
      <p style="color:#10231e;line-height:1.6">
        আপনার অ্যাকাউন্ট সফলভাবে ভেরিফাই হয়েছে।
        এখন আপনি {settings.APP_NAME}-এ লগইন করতে পারবেন।
      </p>
      <p style="color:#5d716a;font-size:14px;margin-top:24px">
        ধন্যবাদ,<br>{settings.APP_NAME} টিম
      </p>
    </div>
    """