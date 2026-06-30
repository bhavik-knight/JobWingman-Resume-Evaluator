from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.core.database import init_db
from app.api.router import api_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="JobWingman ML Service", version="1.0.0", lifespan=lifespan)


# Mount modular route controllers
app.include_router(api_router)


@app.get("/")
def read_root():
    return {"status": "ok", "service": "jobwingman-ml"}

