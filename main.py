from fastapi import FastAPI
from database import init_db
from routes import router

app = FastAPI(
    title="Event Registration System",
    description="Innovaxel Backend Assessment – Summer Intern",
    version="1.0.0",
)

# Initialize DB on startup
@app.on_event("startup")
def startup():
    init_db()

app.include_router(router, prefix="/api")

@app.get("/")
def root():
    return {"message": "Event Registration API is running. Visit /docs for Swagger UI."}
