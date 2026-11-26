"""Optional: fill the database with sample data for a demo.   python seed_demo.py
Safe to run once on a fresh database. Sample citizen password: Citizen@123"""
from civic import create_app
from civic.db import get_db
from civic.demo import seed_demo

app = create_app()

with app.app_context():
    if seed_demo(get_db()):
        print("Demo data added. Citizens: asha@example.com, ravi@example.com  password: Citizen@123")
    else:
        raise SystemExit("Database already has issues - demo data not added.")
