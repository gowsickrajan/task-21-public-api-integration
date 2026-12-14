# Learning Log – Public API Integration (`LEARNING_LOG.md`)

---

## 1. What AI Taught Me

- Separating HTTP/API calls (`weather_service.py`) from Flask web routes (`app.py`) keeps routes short, makes business logic reusable, and allows clean `pytest` mocking.
- Public REST APIs return structured JSON over HTTP (`requests.get(url, params=..., timeout=...)`) and often require chaining endpoints when one API takes coordinates instead of names.
- Always configure a request `timeout` so a slow external server cannot hang your Flask web app forever.

---

## 2. How the API Request & City Geocoding Work

1. **Step 1 – Validate city name locally:** `validate_city_name()` trims extra whitespace and checks length/characters before touching the network.
2. **Step 2 – Geocoding (`https://geocoding-api.open-meteo.com/v1/search`):** Sends `?name=<city>&count=1&language=en&format=json`. Open-Meteo searches its location index and returns `results[0]` containing `name`, `admin1`, `country`, `latitude`, and `longitude` (or omits/returns empty `results` when unknown).
3. **Step 3 – Weather Forecast (`https://api.open-meteo.com/v1/forecast`):** Sends `?latitude=...&longitude=...&current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code`. Open-Meteo returns a `"current"` JSON object with Celsius temperature (`°C`), wind speed (`km/h`), relative humidity (`%`), and numeric WMO `weather_code`, which `describe_weather_code()` translates into readable text like `"Partly cloudy"`.

---

## 3. How Error Handling Works

`weather_service.py` uses explicit exception types so `app.py` can return accurate HTTP status codes and safe messages:
- `InvalidCityError` -> HTTP `400` (`"City name cannot be empty."` or invalid-character message).
- `CityNotFoundError` -> HTTP `404` (`"No matching city was found for '...'"`).
- `WeatherServiceError` -> HTTP `503` (`"The weather service timed out..."`, network/5xx/invalid JSON messages).
- Generic `Exception` fallback in `app.py` -> HTTP `500` (`"Something unexpected went wrong..."`) with **no stack trace or internal error text exposed**.

---

## 4. Why Retries Are Useful (and When NOT to Retry)

- **When retries help:** Public networks and API servers occasionally experience brief DNS glitches, socket timeouts, rate limits (`429`), or temporary `502`/`503`/`504` errors. Retrying up to `3` attempts with a short `0.5s` delay often succeeds on attempt 2 or 3 without bothering the user.
- **When NOT to retry:** Retrying an empty city name, invalid characters, unknown city, malformed JSON, or a `400 Bad Request` wastes time and hits the server repeatedly for an error that will never succeed.

---

## 5. What I Verified in Official Documentation & Live Requests

Verified against Open-Meteo's official documentation pages:
- **Geocoding API (`https://open-meteo.com/en/docs/geocoding-api`):** Confirmed `name` (required), `count`, `language`, and `format=json` query parameters for `https://geocoding-api.open-meteo.com/v1/search`.
- **Forecast API (`https://open-meteo.com/en/docs`):** Confirmed `latitude`, `longitude`, and `current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code` parameters on `https://api.open-meteo.com/v1/forecast`, along with default units (`°C`, `%`, `km/h`) and WMO weather interpretation codes.
- **Live end-to-end verification:** Ran `app.py` locally and posted `"Chennai"` (`HTTP 200`, displaying city, `°C`, `km/h`, condition, and `%`) and `"ZzzNoSuchCityExample"` (`HTTP 404`, `"No matching city"`).

---

## 6. What I Reviewed and Refined in AI-Generated Code

1. **Guarding Python `bool` against `int` checks:** In Python, `isinstance(True, int)` evaluates to `True`. Added explicit `isinstance(..., bool)` guards on `latitude`, `longitude`, `temperature`, `wind_speed`, `humidity`, and `weather_code` so unexpected boolean JSON values cannot pass numeric checks.
2. **Avoiding sleeping after the final failed attempt:** Placed `time.sleep(retry_delay_seconds)` inside `if attempt < attempts:` so the user does not wait an extra delay after attempt 3 has already failed.
3. **Zero-value safety with `is not None`:** Checked `if timeout_seconds is not None:` (rather than `timeout_seconds or default`) so tests can explicitly pass `retry_delay_seconds=0` or low values without accidentally falling back to defaults.
4. **Offline test isolation:** Mocked `requests.get` and `time.sleep` in `tests/test_weather.py` so the full suite runs deterministically offline in `< 1s`.
