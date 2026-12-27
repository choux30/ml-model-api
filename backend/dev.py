"""Same-origin console and API for local development without a reverse proxy."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.contract import BASE
from app.main import app

site = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
site.mount("/api", app)
site.mount("/", StaticFiles(directory=BASE.parent / "frontend/dist", html=True))
