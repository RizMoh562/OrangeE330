# ==============================================================================
# WSGI ENTRY POINT FOR GUNICORN WEB SERVER
# Description: Imports the Flask application instance 'app' from app.py
#              so Gunicorn can serve HTTP requests in production.
# ==============================================================================

from app import app

if __name__ == "__main__":
    # Fallback to run directly with standard Python if executed manually
    app.run()