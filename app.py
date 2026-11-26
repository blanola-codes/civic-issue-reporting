"""Entry point for Vercel (and any WSGI server): Vercel looks for a Flask object named `app` here."""
from civic import create_app

app = create_app()
