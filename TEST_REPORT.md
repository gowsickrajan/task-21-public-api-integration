# Test Report (`TEST_REPORT.md`)

**Environment:** Windows, `Python 3.13.1`, `.venv` (`Flask 3.1.3`, `requests 2.34.2`, `pytest 9.2.0`)

---

## 1. Automated Mocked Pytest Suite (`tests/test_weather.py`)

**Command executed:**
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

**Summary:** **`16 passed, 0 failed in 0.72s`**

| Test Name | Scenario Verified | Status |
|---|---|---|
| `test_valid_city_and_successful_weather_response` | Geocodes `"  Chennai  "` -> fetches weather -> returns city, `31.4°C`, `14.2 km/h`, `"Partly cloudy"`, `68%` | **PASS** |
| `test_valid_city_without_humidity_field` | Handles omitted optional `relative_humidity_2m` (`humidity is None`) cleanly | **PASS** |
| `test_empty_and_invalid_city_input_does_not_call_api` (`""`, `"   "`, `"12345"`, `"!!!"`, `"A"`) | Raises `InvalidCityError` with **0** HTTP calls (`5` parametrized cases) | **PASS** |
| `test_unknown_city_does_not_retry` | Missing/empty `"results"` raises `CityNotFoundError` after `1` call (no retries) | **PASS** |
| `test_geocoding_api_failure_permanent_4xx_no_retry` | HTTP `400` raises `WeatherServiceError` immediately after `1` call | **PASS** |
| `test_weather_api_failure_after_retries` | Forecast HTTP `502` retries `3` times (`2` sleeps) then raises friendly `WeatherServiceError` | **PASS** |
| `test_network_timeout_retries_then_fails` | `requests.Timeout` retries `3` times (`2` sleeps) then raises `"timed out"` error | **PASS** |
| `test_retry_success_after_temporary_failure` | Recovers cleanly on attempt `3` after `ConnectionError` + HTTP `503` | **PASS** |
| `test_invalid_api_response_handled_safely` (3 cases) | Invalid JSON, list JSON, or missing `current` fields fail without retrying | **PASS** |
| `test_flask_routes_success_empty_and_unexpected_error` | Tests `GET /` (`200`), blank POST (`400`), valid POST (`200`), and `500` hiding internal exceptions | **PASS** |

---

## 2. Syntax & Live Application Integration Tests

| Check | Command / Action | Actual Observed Result | Status |
|---|---|---|---|
| **Python syntax check** | `.\.venv\Scripts\python.exe -m py_compile app.py weather_service.py tests/test_weather.py` | Exit code `0`, zero syntax errors | **PASS** |
| **App startup & `GET /`** | Started `app.py` (`PORT=5021`) and requested `GET /` | `GET_HOME: 200 True` (`"Weather App"` present) | **PASS** |
| **Live valid city (`Chennai`)** | Posted `city="Chennai"` to running Flask app (live Open-Meteo APIs) | `POST_LIVE_CHENNAI: 200 True True True True` (city, `°C`, `km/h`, `%` rendered) | **PASS** |
| **Live empty & invalid inputs** | Posted `city="   "` and `city="12345"` | `POST_EMPTY: 400 True`; `POST_INVALID_CHARS: 400 True` | **PASS** |
| **Live unknown city** | Posted `city="ZzzNoSuchCityExample"` | `POST_UNKNOWN: 404 True` (`"No matching city"` message shown) | **PASS** |
| **Browser UI visual & mobile check** | Open `http://127.0.0.1:5000` in browser & DevTools mobile width | Not executed automatically (Chrome DevTools remote debugging unavailable) | **Pending manual visual check** |
