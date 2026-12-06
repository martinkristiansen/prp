import os
import sys
from flask import Flask, jsonify, request, send_from_directory, abort
from flask_cors import CORS
from app.database import close_db_session
from app.api.auth import auth_bp
from app.api.spaces import spaces_bp
from app.api.people import people_bp
from app.api.memberships import memberships_bp
from app.api.containers import containers_bp
from app.api.items import items_bp
from app.api.integrations import integrations_bp
from app.api.events import events_bp
from app.api.tasks import tasks_bp
from app.api.procurement import procurement_bp
from app.api.templates import templates_bp
from app.api.lifecycle import lifecycle_bp
from app.api.food import food_bp
from app.api.recipes import recipes_bp
from app.api.media import media_bp
from app.api.quests import quests_bp

__version__ = "0.1.0"


def create_app(test_config: dict | None = None) -> Flask:
    """
    Application factory for the Personal Resource Planner REST API.
    Enforces security guards: CORS restrictions, CSRF protection, and fail-closed auth mode check.
    """
    app = Flask(__name__)

    # Default configurations
    app.config["JSON_SORT_KEYS"] = False
    app.config.setdefault("MAX_CONTENT_LENGTH", 12 * 1024 * 1024)

    if test_config:
        app.config.update(test_config)

    @app.errorhandler(413)
    def handle_request_entity_too_large(_err):
        return jsonify({"error": "File exceeds maximum allowed upload size (10 MB)"}), 413

    from urllib.parse import urlparse

    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development")).lower()
    is_production = app_env in ("production", "staging", "prod")
    auth_mode = os.getenv("PRP_AUTH_MODE", "").lower()

    # Fail fast if unsafe development settings are attempted in production or staging
    if is_production and auth_mode == "development":
        raise RuntimeError(
            f"FATAL SECURITY REFUSAL: Development authentication mode is strictly forbidden in '{app_env}' environment."
        )

    flask_debug = os.getenv("FLASK_DEBUG", "0").lower() in ("true", "1", "yes")
    if is_production and flask_debug:
        raise RuntimeError(
            f"FATAL SECURITY REFUSAL: FLASK_DEBUG is strictly forbidden in '{app_env}' environment."
        )

    if is_production and os.getenv("PRP_ALLOW_REMOTE_DEV", "0").lower() in ("1", "true", "yes"):
        raise RuntimeError(
            f"FATAL SECURITY REFUSAL: PRP_ALLOW_REMOTE_DEV is strictly forbidden in '{app_env}' environment."
        )

    if is_production and os.getenv("PRP_ALLOW_SQLITE_FALLBACK", "0").lower() in ("1", "true", "yes"):
        raise RuntimeError(
            f"FATAL SECURITY REFUSAL: PRP_ALLOW_SQLITE_FALLBACK is strictly forbidden in '{app_env}' environment."
        )

    if is_production and os.getenv("PRP_ALLOW_LEGACY_EMAIL_AUTH", "0").lower() in ("1", "true", "yes"):
        raise RuntimeError(
            f"FATAL SECURITY REFUSAL: PRP_ALLOW_LEGACY_EMAIL_AUTH is strictly forbidden in '{app_env}' environment. "
            "Production authentication requires stable provider-issued subject identifiers."
        )

    if is_production and os.getenv("PRP_ALLOW_LEGACY_UUID_AUTH", "0").lower() in ("1", "true", "yes"):
        raise RuntimeError(
            f"FATAL SECURITY REFUSAL: PRP_ALLOW_LEGACY_UUID_AUTH is strictly forbidden in '{app_env}' environment. "
            "Production authentication requires stable provider-issued subject identifiers."
        )

    if auth_mode == "development" and not is_production:
        print(
            "[PRP SECURITY NOTICE] Running with DEVELOPMENT authentication mode. "
            "Identity spoofing guards are relaxed for local development. DO NOT EXPOSE TO UNTRUSTED NETWORKS.",
            file=sys.stderr,
        )

    # Resolve allowed origins
    configured_origins = os.getenv("PRP_ALLOWED_ORIGINS")
    if configured_origins:
        raw_origins = [o.strip() for o in configured_origins.split(",") if o.strip()]
        if is_production and any(o == "*" for o in raw_origins):
            raise RuntimeError("FATAL SECURITY REFUSAL: Wildcard origin '*' is strictly forbidden in production.")
        allowed_origins = raw_origins
    elif not is_production:
        allowed_origins = [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5000",
            "http://127.0.0.1:5000",
        ]
    else:
        raise RuntimeError(
            "FATAL SECURITY REFUSAL: PRP_ALLOWED_ORIGINS must be explicitly configured in production."
        )

    def _normalize_origin(val: str) -> str:
        v = val.strip().rstrip("/")
        parsed = urlparse(v)
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
        return v.lower()

    allowed_origins_set = {_normalize_origin(o) for o in allowed_origins if o}

    # Configure CORS with explicit origin whitelist (no wildcard in production)
    if allowed_origins:
        CORS(app, resources={r"/api/*": {"origins": allowed_origins}}, supports_credentials=True)

    # CSRF & Origin validation for state-changing browser requests
    @app.before_request
    def csrf_and_origin_guard():
        if request.method in ("POST", "PATCH", "PUT", "DELETE"):
            # 1. Reject cross-site requests indicated by modern browser Sec-Fetch-Site metadata
            sec_fetch_site = request.headers.get("Sec-Fetch-Site", "").lower()
            if sec_fetch_site == "cross-site":
                return jsonify({"error": "Forbidden: CSRF check failed - cross-site request rejected"}), 403

            origin = request.headers.get("Origin")
            referer = request.headers.get("Referer")
            custom_header = request.headers.get("X-Requested-With")

            # 2. Strict Origin validation
            if origin:
                parsed_orig = urlparse(origin.strip())
                norm_orig = f"{parsed_orig.scheme.lower()}://{parsed_orig.netloc.lower()}".rstrip("/")
                if norm_orig not in allowed_origins_set:
                    return jsonify({"error": "Forbidden: CSRF check failed - untrusted origin"}), 403

            # 3. Strict Referer validation (exact parsed origin match - NO permissive prefix matching)
            elif referer:
                parsed_ref = urlparse(referer.strip())
                if not parsed_ref.scheme or not parsed_ref.netloc:
                    return jsonify({"error": "Forbidden: CSRF check failed - invalid referer format"}), 403
                norm_ref_orig = f"{parsed_ref.scheme.lower()}://{parsed_ref.netloc.lower()}".rstrip("/")
                if norm_ref_orig not in allowed_origins_set:
                    return jsonify({"error": "Forbidden: CSRF check failed - untrusted referer"}), 403

            # 4. Neither Origin nor Referer provided:
            # Do NOT assume missing headers prove a request is safe!
            # Require custom anti-CSRF request header that cross-origin simple requests cannot send.
            else:
                if custom_header != "XMLHttpRequest":
                    return jsonify({
                        "error": "Forbidden: CSRF check failed - missing origin, referer, or custom request header"
                    }), 403

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(spaces_bp)
    app.register_blueprint(people_bp)
    app.register_blueprint(memberships_bp)
    app.register_blueprint(containers_bp)
    app.register_blueprint(items_bp)
    app.register_blueprint(integrations_bp)
    app.register_blueprint(events_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(procurement_bp)
    app.register_blueprint(templates_bp)
    app.register_blueprint(lifecycle_bp)
    app.register_blueprint(food_bp)
    app.register_blueprint(recipes_bp)
    app.register_blueprint(media_bp)
    app.register_blueprint(quests_bp)

    # Global HTTP defense-in-depth security headers (DISC-008)
    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response

    # Global JSON error handlers for /api/* routes (DISC-008: prevent Werkzeug HTML leaks)
    @app.errorhandler(404)
    def handle_not_found(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Not found"}), 404
        return err

    @app.errorhandler(405)
    def handle_method_not_allowed(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Method not allowed"}), 405
        return err

    @app.errorhandler(500)
    def handle_internal_server_error(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Internal server error"}), 500
        return err

    # Healthcheck endpoint
    @app.route("/health", methods=["GET"])
    def healthcheck():
        return jsonify({
            "status": "healthy",
            "version": __version__,
            "service": "personal-resource-planner"
        }), 200

    # Serve compiled React SPA static bundle in production container if frontend/dist exists
    frontend_dist_dir = os.path.abspath(
        os.getenv(
            "PRP_FRONTEND_DIST",
            os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend", "dist"),
        )
    )
    if os.path.isdir(frontend_dist_dir) and os.path.isfile(os.path.join(frontend_dist_dir, "index.html")):
        @app.route("/", defaults={"path": ""}, methods=["GET"])
        @app.route("/<path:path>", methods=["GET"])
        def serve_spa(path: str):
            if path.startswith("api/") or path == "api":
                abort(404)
            candidate = os.path.normpath(os.path.join(frontend_dist_dir, path))
            if (
                path
                and os.path.commonpath([frontend_dist_dir, candidate]) == frontend_dist_dir
                and os.path.isfile(candidate)
            ):
                return send_from_directory(frontend_dist_dir, path)
            return send_from_directory(frontend_dist_dir, "index.html")

    # Teardown database session at the end of each request
    app.teardown_appcontext(close_db_session)

    return app
