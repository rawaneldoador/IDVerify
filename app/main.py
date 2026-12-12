from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.test_ui import UI_DIRECTORY, router as test_ui_router
from app.api.v1.health import router as health_router
from app.api.v1.verification import router as verification_router
from app.infrastructure.verification import load_verifier
from app.settings import max_request_bytes


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.verifier = load_verifier()
    yield


app = FastAPI(title="IDVerify API", lifespan=lifespan, max_body_size=max_request_bytes())
app.include_router(health_router)
app.include_router(verification_router)
app.include_router(test_ui_router)
app.mount("/test-assets", StaticFiles(directory=UI_DIRECTORY), name="test-assets")
