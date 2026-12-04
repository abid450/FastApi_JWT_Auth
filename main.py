from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from database import engine, Base
from auth import router as auth_router
from sqladmin import Admin, ModelView
from models import User

# 🔥 Lifespan ব্যবহার করা হলো (on_event deprecated)
@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()

app = FastAPI(title="JWT Auth API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5500", "http://127.0.0.1:5500"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ✅ API রাউটার ইনক্লুড করুন
app.include_router(auth_router)

# ✅ SQLAdmin সেটআপ
admin = Admin(app, engine)

class UserAdmin(ModelView, model=User):
    column_list = [User.id, User.email]
    column_searchable_list = [User.email]
    can_create = True
    can_edit = True
    can_delete = True

admin.add_view(UserAdmin)