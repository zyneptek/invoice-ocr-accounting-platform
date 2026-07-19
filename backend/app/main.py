from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, partnerships, documents, accountant, messages, tax, notifications

app = FastAPI(title="Artı API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:5174"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(partnerships.router)
app.include_router(documents.router)
app.include_router(accountant.router)
app.include_router(messages.router)
app.include_router(tax.router)
app.include_router(notifications.router)


@app.get("/health")
def health():
    return {"status": "ok"}
