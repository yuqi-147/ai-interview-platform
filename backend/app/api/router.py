"""业务总路由。
功能：集中挂载认证、用户与权益子路由，供应用入口一次性注册。"""

from fastapi import APIRouter

from app.api.routes import (
    admin,
    admin_question_bank,
    auth,
    entitlements,
    interviewer_profiles,
    interviews,
    orders,
    question_bank,
    report_shares,
    resumes,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(admin.router)
api_router.include_router(admin_question_bank.router)
api_router.include_router(entitlements.router)
api_router.include_router(resumes.router)
api_router.include_router(orders.router)
api_router.include_router(question_bank.router)
api_router.include_router(report_shares.router)
api_router.include_router(interviewer_profiles.router)
api_router.include_router(interviews.router)
