from fastapi import FastAPI
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

app = FastAPI(title="Seguimiento de Salud Familiar", version="0.1.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


class Health(BaseModel):
    status: str = "ok"
    environment: str = "local"


@app.get("/api/v1/health", response_model=Health)
def health() -> Health:
    return Health()
