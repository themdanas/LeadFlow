from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from app.storage import initialize
from app.webhooks import router


def create_app(path: Path = Path("leadflow.sqlite3")) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        initialize(path)
        app.state.database = path
        yield

    app = FastAPI(title="LeadFlow", lifespan=lifespan)
    app.include_router(router)
    return app


app = create_app()
