from pydantic import BaseModel, EmailStr, Field, field_validator
import re

BD_PHONE_REGEX = re.compile(
    r"^(?:\+?88|0088)?0?1[3-9]\d{8}$"
)


class SignupRequest(BaseModel):
    first_name: str = Field(min_length=2, max_length=80)
    last_name: str = Field(min_length=2, max_length=80)
    phone: str = Field(min_length=10, max_length=20)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    confirm_password: str

    @field_validator("confirm_password")
    @classmethod
    def passwords_match(cls, v, info):
        if "password" in info.data and v != info.data["password"]:
            raise ValueError("পাসওয়ার্ড এবং কনফার্ম পাসওয়ার্ড মিলছে না")
        return v

    
    @field_validator("phone", mode="before")
    @classmethod
    def validate_bd_phone(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("ফোন নম্বর স্ট্রিং হতে হবে")

        # সব স্পেস, ড্যাশ, ব্র্যাকেট সরিয়ে ফেলি
        cleaned = re.sub(r"[\s\-\(\)]", "", v.strip())

        # খালি?
        if not cleaned:
            raise ValueError("ফোন নম্বর দিন")

        # শুধু ডিজিট, +, এবং শুরুতে 00 থাকতে পারবে
        if not re.fullmatch(r"\+?\d+", cleaned):
            raise ValueError("ফোন নম্বরে শুধু ডিজিট ও '+' থাকতে পারবে")

        # রেগুলার এক্সপ্রেশন ম্যাচ
        if not BD_PHONE_REGEX.fullmatch(cleaned):
            raise ValueError(
                "সঠিক বাংলাদেশি মোবাইল নম্বর দিন (যেমন: 01712345678 বা +8801712345678)"
            )

        # ---------- নরমালাইজ → সবসময় 01XXXXXXXXX ফরম্যাটে সংরক্ষণ ----------
        digits = re.sub(r"\D", "", cleaned)         # শুধু ডিজিট
        if digits.startswith("0088"):
            digits = digits[4:]
        elif digits.startswith("88"):
            digits = digits[2:]
        # এখন digits = 01XXXXXXXXX (১১ ডিজিট)

        return digits  # DB-তে সবসময় ১১ ডিজিট হিসেবে সেভ হবে ✅

class VerifyOTPRequest(BaseModel):
    email: EmailStr
    otp: str = Field(min_length=6, max_length=6)

class ResendOTPRequest(BaseModel):
    email: EmailStr

class UserOut(BaseModel):
    id: int
    first_name: str
    last_name: str
    email: EmailStr
    phone: str
    role: str
    is_verified: bool

    class Config:
        from_attributes = True

class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

class RefreshRequest(BaseModel):
    refresh_token: str