import os

from flask import Flask, jsonify
from werkzeug.exceptions import RequestEntityTooLarge

from config import MAX_CONTENT_LENGTH, MAX_UPLOAD_MB
from routes.quiz_api import quiz_bp
from routes.summarizer_api import summarizer_bp
from routes.tools_api import tools_bp
from routes.views import views_bp


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
    app.config["JSON_SORT_KEYS"] = False

    # Register blueprints
    app.register_blueprint(views_bp)
    app.register_blueprint(summarizer_bp)
    app.register_blueprint(quiz_bp)
    app.register_blueprint(tools_bp)

    @app.errorhandler(RequestEntityTooLarge)
    def handle_file_too_large(_err):
        return (
            jsonify({"error": f"File is too large. Maximum allowed size is {MAX_UPLOAD_MB} MB."}),
            413,
        )

    @app.errorhandler(404)
    def handle_not_found(_err):
        return jsonify({"error": "Requested resource was not found."}), 404

    @app.errorhandler(500)
    def handle_server_error(_err):
        return jsonify({"error": "An internal server error occurred. Please try again."}), 500

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
