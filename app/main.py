"""Field Desk: file stories from the scene, send photos and video, and let the editor review and publish."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .db import Base, make_engine, make_session_factory
from .routers import auth, stories
from .seed import seed

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    if settings.seed_demo_data:
        with factory() as session:
            seed(session)

    app = FastAPI(
        title="Field Desk API",
        version="1.0.0",
        description="Newsroom field reporting: stories, media upload and editorial review.",
    )
    app.state.settings = settings
    app.state.session_factory = factory
    app.include_router(auth.router)
    app.include_router(stories.router)

    @app.get("/api/health", tags=["meta"])
    def health():
        return {"status": "ok"}

    if WEB_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(WEB_DIR / "index.html")

    return app
