"""Start the Civic Issue Reporting System:  python run.py"""
from civic import create_app

app = create_app()

if __name__ == "__main__":
    print("\n  Civic Issue Reporting System is running.")
    print("  Open this address in your browser:  http://127.0.0.1:5000")
    print("  Admin login:  admin@civic.local  /  Admin@123")
    print("  Press CTRL+C to stop.\n")
    app.run(host="127.0.0.1", port=5000, debug=False)
