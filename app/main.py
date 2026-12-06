from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.exception_handlers import register_exception_handlers
from app.router import authentication, google

app = FastAPI(
    title="Google Integration API",
    description="This API integrates with Google services.",
    version="1.0.0",
)

register_exception_handlers(app)

app.include_router(authentication.router)
app.include_router(google.router)
app.include_router(google.drive_router)

# simple demo frontend, open http://localhost:8000/ui/
app.mount(
    "/ui",
    StaticFiles(directory=Path(__file__).parent / "static", html=True),
    name="ui",
)
