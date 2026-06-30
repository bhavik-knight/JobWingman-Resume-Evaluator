from fastapi import APIRouter
from app.api.v1.parse import router as parse_router
from app.api.v1.evaluate import router as evaluate_router
from app.api.v1.email import router as email_router
from app.api.v1.compilation import router as compilation_router
from app.api.v1.extract import router as extract_router

api_router = APIRouter()
api_router.include_router(parse_router)
api_router.include_router(evaluate_router)
api_router.include_router(email_router)
api_router.include_router(compilation_router)
api_router.include_router(extract_router)
