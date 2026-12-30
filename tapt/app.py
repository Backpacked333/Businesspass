"""Entry point. Vercel and uvicorn both load `app` from here."""
from service.web import create_app

app = create_app()
