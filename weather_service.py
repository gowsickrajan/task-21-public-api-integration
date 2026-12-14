"""Weather service integrating Open-Meteo Geocoding and Forecast APIs."""

from dataclasses import dataclass
import os
import re
import time
from typing import Any

import requests

DEFAULT_GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
DEFAULT_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
DEFAULT_TIMEOUT_SECONDS = 5.0
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_DELAY_SECONDS = 0.5

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
VALID_CITY_PATTERN = re.compile(r"^[A-Za-z\u00C0-\u024F\s.,'-]+$")

WMO_WEATHER_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


class InvalidCityError(ValueError):
    """Raised when the user supplies an empty or invalid city name."""


class CityNotFoundError(LookupError):
    """Raised when geocoding finds no matching location for the city."""


class WeatherServiceError(RuntimeError):
    """Raised when the weather service fails due to network, HTTP, or data errors."""


@dataclass(frozen=True)
class WeatherReport:
    """Normalized weather summary displayed to the user."""

    city: str
    temperature_c: float
    wind_speed_kmh: float
    condition: str
    humidity: int | float | None = None


def _get_float_env(name: str, default: float) -> float:
    """Read a non-negative float environment variable safely."""
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = float(raw)
        return value if value >= 0 else default
    except ValueError:
        return default


def _get_int_env(name: str, default: int) -> int:
    """Read a positive integer environment variable safely."""
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = int(raw)
        return value if value >= 1 else default
    except ValueError:
        return default


def validate_city_name(raw_city: str | None) -> str:
    """Validate and clean user-supplied city input before making any API call."""
    if not isinstance(raw_city, str):
        raise InvalidCityError("Please enter a valid city name.")

    cleaned = " ".join(raw_city.strip().split())
    if not cleaned:
        raise InvalidCityError("City name cannot be empty.")

    if len(cleaned) < 2 or len(cleaned) > 100:
        raise InvalidCityError("City name must be between 2 and 100 characters.")

    if not VALID_CITY_PATTERN.match(cleaned) or not any(ch.isalpha() for ch in cleaned):
        raise InvalidCityError(
            "City name contains invalid characters. Use letters and standard punctuation only."
        )

    return cleaned


def describe_weather_code(weather_code: Any) -> str:
    """Map a numeric WMO weather code to a human-readable condition."""
    if isinstance(weather_code, bool) or not isinstance(weather_code, (int, float)):
        return "Unknown condition"
    code = int(weather_code)
    return WMO_WEATHER_CODES.get(code, f"Weather code {code}")


def _request_json_with_retries(
    url: str,
    params: dict[str, Any],
    *,
    timeout_seconds: float,
    max_attempts: int,
    retry_delay_seconds: float,
    session: requests.Session | Any = requests,
) -> dict[str, Any]:
    """Send an HTTP GET request, retrying only temporary network/timeout/5xx/429 failures."""
    attempts = max(1, max_attempts)

    for attempt in range(1, attempts + 1):
        try:
            response = session.get(url, params=params, timeout=timeout_seconds)
        except requests.Timeout as exc:
            if attempt < attempts:
                time.sleep(retry_delay_seconds)
                continue
            raise WeatherServiceError(
                "The weather service timed out. Please try again shortly."
            ) from exc
        except requests.RequestException as exc:
            if attempt < attempts:
                time.sleep(retry_delay_seconds)
                continue
            raise WeatherServiceError(
                "Unable to reach the weather service due to a network error. Please try again."
            ) from exc

        status_code = response.status_code
        if status_code in RETRYABLE_STATUS_CODES:
            if attempt < attempts:
                time.sleep(retry_delay_seconds)
                continue
            raise WeatherServiceError(
                "The weather service is temporarily unavailable. Please try again later."
            )

        if 400 <= status_code < 500:
            # Do not retry permanent 4xx client errors.
            raise WeatherServiceError(
                "The weather request could not be processed. Please check the city name and try again."
            )

        if status_code != 200:
            raise WeatherServiceError(
                "Unexpected response from the weather service. Please try again later."
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise WeatherServiceError(
                "Received an invalid response format from the weather service."
            ) from exc

        if not isinstance(payload, dict):
            raise WeatherServiceError(
                "Received an unexpected response structure from the weather service."
            )

        return payload

    raise WeatherServiceError("Unable to retrieve weather data right now.")


def geocode_city(
    city: str,
    *,
    geocoding_url: str | None = None,
    timeout_seconds: float | None = None,
    max_attempts: int | None = None,
    retry_delay_seconds: float | None = None,
    session: requests.Session | Any = requests,
) -> dict[str, Any]:
    """Convert a validated city name into coordinates using Open-Meteo Geocoding API."""
    cleaned_city = validate_city_name(city)
    url = geocoding_url or os.getenv("OPEN_METEO_GEOCODING_URL", DEFAULT_GEOCODING_URL)
    timeout = (
        timeout_seconds
        if timeout_seconds is not None
        else _get_float_env("WEATHER_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS)
    )
    attempts = (
        max_attempts
        if max_attempts is not None
        else _get_int_env("WEATHER_MAX_RETRIES", DEFAULT_MAX_RETRIES)
    )
    delay = (
        retry_delay_seconds
        if retry_delay_seconds is not None
        else _get_float_env("WEATHER_RETRY_DELAY_SECONDS", DEFAULT_RETRY_DELAY_SECONDS)
    )

    payload = _request_json_with_retries(
        url,
        {"name": cleaned_city, "count": 1, "language": "en", "format": "json"},
        timeout_seconds=timeout,
        max_attempts=attempts,
        retry_delay_seconds=delay,
        session=session,
    )

    results = payload.get("results")
    if not isinstance(results, list) or len(results) == 0:
        raise CityNotFoundError(
            f"No matching city was found for '{cleaned_city}'. Please check the spelling and try again."
        )

    match = results[0]
    if not isinstance(match, dict):
        raise WeatherServiceError("Received invalid location data from the geocoding service.")

    latitude = match.get("latitude")
    longitude = match.get("longitude")
    if (
        isinstance(latitude, bool)
        or isinstance(longitude, bool)
        or not isinstance(latitude, (int, float))
        or not isinstance(longitude, (int, float))
    ):
        raise WeatherServiceError("Location coordinates are missing from the geocoding response.")

    name = match.get("name") or cleaned_city
    admin1 = match.get("admin1")
    country = match.get("country")
    display_parts = [str(name)]
    if admin1 and str(admin1) != str(name):
        display_parts.append(str(admin1))
    if country:
        display_parts.append(str(country))

    return {
        "display_name": ", ".join(display_parts),
        "latitude": float(latitude),
        "longitude": float(longitude),
    }


def fetch_current_weather(
    latitude: float,
    longitude: float,
    city_display_name: str,
    *,
    forecast_url: str | None = None,
    timeout_seconds: float | None = None,
    max_attempts: int | None = None,
    retry_delay_seconds: float | None = None,
    session: requests.Session | Any = requests,
) -> WeatherReport:
    """Fetch live weather for coordinates using Open-Meteo Forecast API."""
    url = forecast_url or os.getenv("OPEN_METEO_FORECAST_URL", DEFAULT_FORECAST_URL)
    timeout = (
        timeout_seconds
        if timeout_seconds is not None
        else _get_float_env("WEATHER_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS)
    )
    attempts = (
        max_attempts
        if max_attempts is not None
        else _get_int_env("WEATHER_MAX_RETRIES", DEFAULT_MAX_RETRIES)
    )
    delay = (
        retry_delay_seconds
        if retry_delay_seconds is not None
        else _get_float_env("WEATHER_RETRY_DELAY_SECONDS", DEFAULT_RETRY_DELAY_SECONDS)
    )

    payload = _request_json_with_retries(
        url,
        {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
        },
        timeout_seconds=timeout,
        max_attempts=attempts,
        retry_delay_seconds=delay,
        session=session,
    )

    current = payload.get("current")
    if not isinstance(current, dict):
        raise WeatherServiceError("Weather details are missing from the API response.")

    temperature = current.get("temperature_2m")
    wind_speed = current.get("wind_speed_10m")
    weather_code = current.get("weather_code")
    humidity = current.get("relative_humidity_2m")

    if (
        isinstance(temperature, bool)
        or isinstance(wind_speed, bool)
        or not isinstance(temperature, (int, float))
        or not isinstance(wind_speed, (int, float))
    ):
        raise WeatherServiceError("Temperature or wind speed is missing from the weather response.")

    valid_humidity: int | float | None = None
    if not isinstance(humidity, bool) and isinstance(humidity, (int, float)):
        valid_humidity = humidity

    return WeatherReport(
        city=city_display_name,
        temperature_c=round(float(temperature), 1),
        wind_speed_kmh=round(float(wind_speed), 1),
        condition=describe_weather_code(weather_code),
        humidity=valid_humidity,
    )


def get_weather_for_city(
    city: str,
    *,
    timeout_seconds: float | None = None,
    max_attempts: int | None = None,
    retry_delay_seconds: float | None = None,
    session: requests.Session | Any = requests,
) -> WeatherReport:
    """Validate city, geocode coordinates, and fetch current weather."""
    location = geocode_city(
        city,
        timeout_seconds=timeout_seconds,
        max_attempts=max_attempts,
        retry_delay_seconds=retry_delay_seconds,
        session=session,
    )
    return fetch_current_weather(
        location["latitude"],
        location["longitude"],
        location["display_name"],
        timeout_seconds=timeout_seconds,
        max_attempts=max_attempts,
        retry_delay_seconds=retry_delay_seconds,
        session=session,
    )
