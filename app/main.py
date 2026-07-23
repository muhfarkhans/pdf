"""FastAPI application entry point."""

from fastapi import FastAPI

from app.routers.pdf import router as pdf_router


app = FastAPI(
    title="PDF Processor API",
    description="REST API untuk memproses file PDF.",
    version="0.8.0",
)

app.include_router(pdf_router)


@app.get("/", tags=["General"])
async def root() -> dict[str, str]:
    """Return basic API information."""
    return {
        "message": "PDF Processor API",
        "docs": "/docs",
    }


@app.get("/health", tags=["General"])
async def health() -> dict[str, str]:
    """Report whether the application is available."""
    return {"status": "healthy"}
