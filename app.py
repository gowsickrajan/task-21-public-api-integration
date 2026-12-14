"""Flask web application for Weather App - API Integration."""

import os

from flask import Flask, render_template, request

from weather_service import (
    CityNotFoundError,
    InvalidCityError,
    WeatherReport,
    WeatherServiceError,
    get_weather_for_city,
)


def create_app() -> Flask:
    """Create and configure the Flask Weather application."""
    app = Flask(__name__)

    @app.route("/", methods=["GET", "POST"])
    def index() -> tuple[str, int] | str:
        """Render the weather search page and handle city weather lookups."""
        city_query = ""
        weather: WeatherReport | None = None
        error_message: str | None = None
        status_code = 200

        if request.method == "POST":
            city_query = request.form.get("city", "")
            try:
                weather = get_weather_for_city(city_query)
            except InvalidCityError as exc:
                error_message = str(exc)
                status_code = 400
            except CityNotFoundError as exc:
                error_message = str(exc)
                status_code = 404
            except WeatherServiceError as exc:
                error_message = str(exc)
                status_code = 503
            except Exception:
                # Never leak internal errors or stack traces to end users.
                error_message = (
                    "Something unexpected went wrong while checking the weather. "
                    "Please try again later."
                )
                status_code = 500

        return (
            render_template(
                "index.html",
                city_query=city_query,
                weather=weather,
                error=error_message,
            ),
            status_code,
        )

    @app.errorhandler(500)
    def handle_server_error(_error: Exception) -> tuple[str, int]:
        """Return a safe generic error page on unhandled server failures."""
        return (
            render_template(
                "index.html",
                city_query="",
                weather=None,
                error="An internal error occurred. Please try again later.",
            ),
            500,
        )

    return app


app = create_app()


if __name__ == "__main__":
    debug_enabled = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    port = int(os.getenv("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=debug_enabled)
