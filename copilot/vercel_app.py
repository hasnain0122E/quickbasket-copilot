"""Vercel ASGI entrypoint exporting the unified FastAPI app."""

from copilot.api import create_app

app = create_app()
