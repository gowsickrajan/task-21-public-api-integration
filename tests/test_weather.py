"""Mocked pytest suite for Weather App - API Integration."""

from pathlib import Path
import sys
from typing import Any

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app
from weather_service import (
    CityNotFoundError,
    InvalidCityError,
    WeatherServiceError,
    get_weather_for_city,
)


class FakeResponse:
    """Minimal mock mimicking a `requests.Response` object."""

    def __init__(
        self,
        status_code: int = 200,
        json_data: Any = None,
        json_error: Exception | None = None,
    ) -> None:
        self.status_code = status_code
        self._json_data = json_data
        self._json_error = json_error

    def json(self) -> Any:
        if self._json_error is not None:
            raise self._json_error
        return self._json_data


def _sample_geocode_response(city: str = "Chennai") -> FakeResponse:
    return FakeResponse(
        200,
        {
            "results": [
                {
                    "name": city,
                    "admin1": "Tamil Nadu",
                    "country": "India",
                    "latitude": 13.0878,
                    "longitude": 80.2785,
                }
            ]
        },
    )


def _sample_forecast_response(include_humidity: bool = True) -> FakeResponse:
    current: dict[str, Any] = {
        "temperature_2m": 31.4,
        "wind_speed_10m": 14.2,
        "weather_code": 2,
    }
    if include_humidity:
        current["relative_humidity_2m"] = 68
    return FakeResponse(200, {"current": current})


def test_valid_city_and_successful_weather_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A valid city geocodes coordinates and returns normalized weather data."""
    calls: list[str] = []

    def fake_get(url: str, params: dict[str, Any], timeout: float) -> FakeResponse:
        calls.append(url)
        if "geocoding" in url:
            assert params["name"] == "Chennai"
            return _sample_geocode_response("Chennai")
        assert params["latitude"] == 13.0878
        assert params["longitude"] == 80.2785
        return _sample_forecast_response(include_humidity=True)

    monkeypatch.setattr("weather_service.requests.get", fake_get)

    report = get_weather_for_city("  Chennai  ")
    assert len(calls) == 2
    assert report.city == "Chennai, Tamil Nadu, India"
    assert report.temperature_c == 31.4
    assert report.wind_speed_kmh == 14.2
    assert report.condition == "Partly cloudy"
    assert report.humidity == 68


def test_valid_city_without_humidity_field(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing optional humidity does not break the weather report."""

    def fake_get(url: str, params: dict[str, Any], timeout: float) -> FakeResponse:
        if "geocoding" in url:
            return _sample_geocode_response("Chennai")
        return _sample_forecast_response(include_humidity=False)

    monkeypatch.setattr("weather_service.requests.get", fake_get)

    report = get_weather_for_city("Chennai")
    assert report.humidity is None
    assert report.temperature_c == 31.4


@pytest.mark.parametrize("bad_city", ["", "   ", "12345", "!!!", "A"])
def test_empty_and_invalid_city_input_does_not_call_api(
    bad_city: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Empty or invalid city names raise InvalidCityError without network calls."""
    called = False

    def fake_get(*args: Any, **kwargs: Any) -> FakeResponse:
        nonlocal called
        called = True
        return FakeResponse(200, {})

    monkeypatch.setattr("weather_service.requests.get", fake_get)

    with pytest.raises(InvalidCityError):
        get_weather_for_city(bad_city)
    assert called is False


def test_unknown_city_does_not_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unknown city stops immediately after 1 geocoding call with CityNotFoundError."""
    attempts = 0

    def fake_get(*args: Any, **kwargs: Any) -> FakeResponse:
        nonlocal attempts
        attempts += 1
        return FakeResponse(200, {"generationtime_ms": 0.2})

    monkeypatch.setattr("weather_service.requests.get", fake_get)

    with pytest.raises(CityNotFoundError, match="No matching city"):
        get_weather_for_city("AtlantisUnknown")
    assert attempts == 1


def test_geocoding_api_failure_permanent_4xx_no_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Permanent 400 client errors are not retried."""
    attempts = 0

    def fake_get(*args: Any, **kwargs: Any) -> FakeResponse:
        nonlocal attempts
        attempts += 1
        return FakeResponse(400, {"error": True})

    monkeypatch.setattr("weather_service.requests.get", fake_get)

    with pytest.raises(WeatherServiceError, match="could not be processed"):
        get_weather_for_city("Chennai")
    assert attempts == 1


def test_weather_api_failure_after_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Temporary 502 server errors on forecast API fail cleanly after 3 attempts."""
    forecast_attempts = 0
    sleep_calls: list[float] = []

    def fake_get(url: str, params: dict[str, Any], timeout: float) -> FakeResponse:
        nonlocal forecast_attempts
        if "geocoding" in url:
            return _sample_geocode_response("London")
        forecast_attempts += 1
        return FakeResponse(502, {})

    monkeypatch.setattr("weather_service.requests.get", fake_get)
    monkeypatch.setattr("weather_service.time.sleep", sleep_calls.append)

    with pytest.raises(WeatherServiceError, match="temporarily unavailable"):
        get_weather_for_city("London", max_attempts=3, retry_delay_seconds=0.1)
    assert forecast_attempts == 3
    assert sleep_calls == [0.1, 0.1]


def test_network_timeout_retries_then_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Network timeouts retry up to max_attempts before raising friendly error."""
    attempts = 0
    sleep_calls: list[float] = []

    def fake_get(*args: Any, **kwargs: Any) -> FakeResponse:
        nonlocal attempts
        attempts += 1
        raise requests.Timeout("Read timed out")

    monkeypatch.setattr("weather_service.requests.get", fake_get)
    monkeypatch.setattr("weather_service.time.sleep", sleep_calls.append)

    with pytest.raises(WeatherServiceError, match="timed out"):
        get_weather_for_city("Tokyo", max_attempts=3, retry_delay_seconds=0.2)
    assert attempts == 3
    assert sleep_calls == [0.2, 0.2]


def test_retry_success_after_temporary_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A temporary ConnectionError and 503 recover on attempt 3."""
    geo_attempts = 0
    sleep_calls: list[float] = []

    def fake_get(url: str, params: dict[str, Any], timeout: float) -> FakeResponse:
        nonlocal geo_attempts
        if "geocoding" in url:
            geo_attempts += 1
            if geo_attempts == 1:
                raise requests.ConnectionError("Temporary DNS hiccup")
            if geo_attempts == 2:
                return FakeResponse(503, {})
            return _sample_geocode_response("Paris")
        return _sample_forecast_response()

    monkeypatch.setattr("weather_service.requests.get", fake_get)
    monkeypatch.setattr("weather_service.time.sleep", sleep_calls.append)

    report = get_weather_for_city("Paris", max_attempts=3, retry_delay_seconds=0.1)
    assert geo_attempts == 3
    assert sleep_calls == [0.1, 0.1]
    assert "Paris" in report.city
    assert report.temperature_c == 31.4


@pytest.mark.parametrize(
    "bad_response",
    [
        FakeResponse(200, json_error=ValueError("Invalid JSON")),
        FakeResponse(200, json_data=["not", "a", "dict"]),
        FakeResponse(200, json_data={"current": {}}),
    ],
)
def test_invalid_api_response_handled_safely(
    bad_response: FakeResponse,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Malformed JSON or missing required fields raise WeatherServiceError without retrying."""
    forecast_attempts = 0

    def fake_get(url: str, params: dict[str, Any], timeout: float) -> FakeResponse:
        nonlocal forecast_attempts
        if "geocoding" in url:
            return _sample_geocode_response("Berlin")
        forecast_attempts += 1
        return bad_response

    monkeypatch.setattr("weather_service.requests.get", fake_get)

    with pytest.raises(WeatherServiceError):
        get_weather_for_city("Berlin")
    assert forecast_attempts == 1


def test_flask_routes_success_empty_and_unexpected_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Flask routes render weather cleanly and hide internal exceptions."""
    app = create_app()
    client = app.test_client()

    get_res = client.get("/")
    assert get_res.status_code == 200
    assert b"Weather App" in get_res.data

    empty_res = client.post("/", data={"city": "   "})
    assert empty_res.status_code == 400
    assert b"City name cannot be empty." in empty_res.data

    def fake_get(url: str, params: dict[str, Any], timeout: float) -> FakeResponse:
        if "geocoding" in url:
            return _sample_geocode_response("Chennai")
        return _sample_forecast_response()

    monkeypatch.setattr("weather_service.requests.get", fake_get)
    ok_res = client.post("/", data={"city": "Chennai"})
    assert ok_res.status_code == 200
    assert b"Chennai, Tamil Nadu, India" in ok_res.data
    assert b"31.4" in ok_res.data
    assert b"14.2 km/h" in ok_res.data
    assert b"Partly cloudy" in ok_res.data
    assert b"68%" in ok_res.data

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("secret internal failure")

    monkeypatch.setattr("app.get_weather_for_city", boom)
    err_res = client.post("/", data={"city": "Chennai"})
    assert err_res.status_code == 500
    assert b"secret internal failure" not in err_res.data
    assert b"Something unexpected went wrong" in err_res.data
