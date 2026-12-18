from fastapi import FastAPI

from app.webhooks import router


app = FastAPI(title="LeadFlow")
app.include_router(router)
