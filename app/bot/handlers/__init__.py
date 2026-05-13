from aiogram import Router

from . import account, admin, payment, start


def setup_routers() -> Router:
    root = Router(name="root")
    root.include_router(start.router)
    root.include_router(account.router)
    root.include_router(admin.router)
    root.include_router(payment.router)
    return root
