import os
from dotenv import load_dotenv
from app import create_app

# Load environment variables
load_dotenv()
if os.getenv("TESTING") != "true":
    load_dotenv(".env.local", override=False)

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development")).lower()
    is_production = app_env in ("production", "staging", "prod")
    debug = os.getenv("FLASK_DEBUG", "False").lower() in ("true", "1", "yes")
    if is_production and debug:
        raise RuntimeError("FATAL SECURITY REFUSAL: FLASK_DEBUG is strictly forbidden in production.")
    if not is_production:
        os.environ.setdefault("PRP_AUTH_MODE", "development")
    # Initialize Flask application AFTER development auth mode is set (DISC-008)
    app = create_app()
    if not is_production:
        from app.database import bootstrap_database, get_engine
        bootstrap_database(get_engine(), is_production=False)
    host = "127.0.0.1" if is_production else os.getenv("HOST", "0.0.0.0")
    app.run(host=host, port=port, debug=debug)
else:
    # WSGI import path (e.g., gunicorn main:app)
    app = create_app()
