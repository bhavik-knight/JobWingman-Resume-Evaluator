from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.core.database import init_db
from app.routes.compilation import router as compilation_router
from app.routes.email import router as email_router
from app.routes.evaluate import router as evaluate_router
from app.routes.parse import router as parse_router
from app.routes.extract import router as extract_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="JobWingman ML Service", version="1.0.0", lifespan=lifespan)


# Mount modular route controllers
app.include_router(parse_router)
app.include_router(evaluate_router)
app.include_router(email_router)
app.include_router(compilation_router)
app.include_router(extract_router)


@app.get("/")
def read_root():
    return {"status": "ok", "service": "jobwingman-ml"}

