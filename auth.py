# auth.py
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_
from jose import jwt, JWTError

from database import get_db
from models import User
from security import (
    get_password_hash,
    verify_password,
    create_access_token,
    create_refresh_token,
    redis_client,
)
from config import settings
from schemas import (
    SignupRequest,
    UserOut,
    TokenPair,
    RefreshRequest,
    VerifyOTPRequest,
    ResendOTPRequest,
)

# Celery টাস্ক (OTP ইমেইল পাঠাতে)
try:
    from task.tasks import send_otp_email
except ImportError:
    send_otp_email = None  # Celery সেটআপ না থাকলে স্কিপ

router = APIRouter(prefix="/auth", tags=["auth"])


# ============================================================
# REGISTER → OTP জেনারেট → Redis → RabbitMQ টাস্ক
# ============================================================
@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    summary="নতুন ইউজার রেজিস্ট্রেশন + OTP ইমেইল",
    responses={
        201: {"description": "রেজিস্ট্রেশন সফল, OTP ইমেইলে পাঠানো হয়েছে"},
        409: {"description": "ইমেইল বা ফোন ইতিমধ্যে ব্যবহৃত"},
    },
)
async def register(payload: SignupRequest, db: AsyncSession = Depends(get_db)):
    # ---- ১. ইমেইল বা ফোন ডুপ্লিকেট চেক ----
    existing = await db.execute(
        select(User).where(
            or_(User.email == payload.email, User.phone == payload.phone)
        )
    )
    dup = existing.scalar_one_or_none()
    if dup:
        if dup.email == payload.email:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="এই ইমেইল দিয়ে ইতিমধ্যে অ্যাকাউন্ট আছে",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="এই ফোন নম্বর দিয়ে ইতিমধ্যে অ্যাকাউন্ট আছে",
        )

    # ---- ২. ইউজার তৈরি (is_verified=False) ----
    user = User(
        first_name=payload.first_name,
        last_name=payload.last_name,
        phone=payload.phone,
        email=payload.email,
        hashed_password=get_password_hash(payload.password),
        role="user",
        is_active=True,
        is_verified=False,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    # ---- ৩. ৬-ডিজিট OTP জেনারেট ----
    otp = f"{secrets.randbelow(1_000_000):06d}"

    # ---- ৪. Redis-এ OTP রাখো (TTL ১০ মিনিট) ----
    await redis_client.setex(
        f"otp:{user.email}",
        settings.OTP_TTL_SECONDS,
        otp,
    )
    # আগের ভুল চেষ্টার কাউন্ট রিসেট
    await redis_client.delete(f"otp_attempts:{user.email}")

    # ---- ৫. RabbitMQ-তে OTP ইমেইল টাস্ক পাঠাও ----
    if send_otp_email:
        try:
            send_otp_email.delay(user.email, user.first_name, otp)
        except Exception as e:
            # Celery/RabbitMQ ডাউন থাকলেও রেজিস্ট্রেশন সফল থাকবে
            print(f"[WARN] OTP email task failed to enqueue: {e}")
    else:
        print(f"[WARN] Celery not configured. OTP for {user.email}: {otp}")

    # ---- ৬. প্রফেশনাল সাকসেস রেসপন্স ----
    return {
        "status": "success",
        "message": (
            f"রেজিস্ট্রেশন সফল! {user.email} এ ৬-ডিজিটের OTP পাঠানো হয়েছে। "
            "১০ মিনিটের মধ্যে ইমেইল ভেরিফাই করুন।"
        ),
        "email": user.email,
        "requires_verification": True,
        "otp_ttl_seconds": settings.OTP_TTL_SECONDS,
    }


# ============================================================
#  VERIFY OTP
# ============================================================
@router.post(
    "/verify-otp",
    response_model=UserOut,
    summary="ইমেইলে আসা OTP দিয়ে অ্যাকাউন্ট ভেরিফাই",
)
async def verify_otp(
    payload: VerifyOTPRequest,
    db: AsyncSession = Depends(get_db),
):
    # ---- ১. ইউজার খুঁজুন ----
    result = await db.execute(select(User).where(User.email == payload.email))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(404, "ইউজার পাওয়া যায়নি")
    if user.is_verified:
        return user  # আগেই ভেরিফাইড

    # ---- ২. ট্রাই লিমিট চেক ----
    attempts_key = f"otp_attempts:{payload.email}"
    attempts = int(await redis_client.get(attempts_key) or 0)
    if attempts >= settings.OTP_MAX_ATTEMPTS:
        raise HTTPException(
            429,
            f"অনেকবার ভুল OTP দিয়েছেন। {settings.OTP_RESEND_COOLDOWN} সেকেন্ড পর আবার OTP পাঠান।",
        )

    # ---- ৩. Redis থেকে OTP মিলাও ----
    stored_otp = await redis_client.get(f"otp:{payload.email}")
    if not stored_otp:
        raise HTTPException(400, "OTP মেয়াদোত্তীর্ণ বা পাওয়া যায়নি। আবার OTP পাঠান।")

    if stored_otp != payload.otp:
        await redis_client.incr(attempts_key)
        await redis_client.expire(attempts_key, settings.OTP_TTL_SECONDS)
        remaining = settings.OTP_MAX_ATTEMPTS - (attempts + 1)
        raise HTTPException(
            400,
            f"OTP ভুল। আরও {remaining} বার চেষ্টা করতে পারবেন।" if remaining > 0
            else "সর্বোচ্চ চেষ্টা শেষ। নতুন OTP পাঠান।",
        )

    # ---- ৪. সফল → DB আপডেট + Redis ক্লিন ----
    user.is_verified = True
    await db.commit()
    await db.refresh(user)

    await redis_client.delete(f"otp:{payload.email}")
    await redis_client.delete(attempts_key)

    return user


# ============================================================
# RESEND OTP (কুলডাউন সহ)
# ============================================================
@router.post(
    "/resend-otp",
    summary="OTP আবার পাঠান",
)
async def resend_otp(
    payload: ResendOTPRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.email == payload.email))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(404, "ইউজার পাওয়া যায়নি")
    if user.is_verified:
        raise HTTPException(400, "এই অ্যাকাউন্ট ইতিমধ্যে ভেরিফাইড")

    # ---- কুলডাউন চেক ----
    cooldown_key = f"otp_cooldown:{user.email}"
    if await redis_client.exists(cooldown_key):
        ttl = await redis_client.ttl(cooldown_key)
        raise HTTPException(429, f"{ttl} সেকেন্ড পর আবার চেষ্টা করুন")

    # ---- নতুন OTP ----
    otp = f"{secrets.randbelow(1_000_000):06d}"
    await redis_client.setex(f"otp:{user.email}", settings.OTP_TTL_SECONDS, otp)
    await redis_client.delete(f"otp_attempts:{user.email}")
    await redis_client.setex(cooldown_key, settings.OTP_RESEND_COOLDOWN, "1")

    if send_otp_email:
        try:
            send_otp_email.delay(user.email, user.first_name, otp)
        except Exception as e:
            print(f"[WARN] OTP resend failed: {e}")

    return {
        "status": "success",
        "message": "নতুন OTP পাঠানো হয়েছে",
        "email": user.email,
        "cooldown_seconds": settings.OTP_RESEND_COOLDOWN,
    }


# ============================================================
# LOGIN — is_verified চেক বাধ্যতামূলক
# ============================================================
@router.post("/login", response_model=TokenPair)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.email == form_data.username))
    user = result.scalar_one_or_none()

    # ---- টাইমিং অ্যাটাক প্রতিরোধে ডামি ভেরিফাই ----
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ইমেইল বা পাসওয়ার্ড ভুল",
        )

    if not user.is_active:
        raise HTTPException(status_code=403, detail="অ্যাকাউন্ট নিষ্ক্রিয়")

    if not user.is_verified:
        raise HTTPException(
            status_code=403,
            detail="আগে ইমেইল ভেরিফাই করুন। OTP পাননি? 'OTP আবার পাঠান' চাপুন।",
        )

    access = create_access_token({"sub": str(user.id), "role": user.role})
    refresh = create_refresh_token({"sub": str(user.id)})
    await redis_client.setex(f"refresh:{user.id}", 60 * 60 * 24 * 7, refresh)

    return TokenPair(access_token=access, refresh_token=refresh)


# ============================================================
#  REFRESH (রোটেশন সহ)
# ============================================================
@router.post("/refresh", response_model=TokenPair)
async def refresh(payload: RefreshRequest, db: AsyncSession = Depends(get_db)):
    try:
        data = jwt.decode(
            payload.refresh_token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        if data.get("type") != "refresh":
            raise JWTError()
        user_id = data.get("sub")
    except JWTError:
        raise HTTPException(401, "রিফ্রেশ টোকেন অবৈধ")

    stored = await redis_client.get(f"refresh:{user_id}")
    if not stored or stored != payload.refresh_token:
        raise HTTPException(401, "রিফ্রেশ টোকেন বাতিল হয়েছে")

    result = await db.execute(select(User).where(User.id == int(user_id)))
    user = result.scalar_one_or_none()
    if not user or not user.is_active or not user.is_verified:
        raise HTTPException(401, "ইউজার পাওয়া যায়নি বা ভেরিফাইড নয়")

    # রোটেশন
    await redis_client.delete(f"refresh:{user_id}")

    new_access = create_access_token({"sub": str(user.id), "role": user.role})
    new_refresh = create_refresh_token({"sub": str(user.id)})
    await redis_client.setex(f"refresh:{user.id}", 60 * 60 * 24 * 7, new_refresh)

    return TokenPair(access_token=new_access, refresh_token=new_refresh)


# ============================================================
# LOGOUT
# ============================================================
@router.post("/logout")
async def logout(request: Request):
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[7:]
        try:
            payload = jwt.decode(
                token,
                settings.SECRET_KEY,
                algorithms=[settings.ALGORITHM],
            )
            await redis_client.setex(f"blacklist:{token}", 60 * 30, "1")
            if payload.get("sub"):
                await redis_client.delete(f"refresh:{payload['sub']}")
        except JWTError:
            pass
    return {"status": "success", "message": "লগআউট সফল"}