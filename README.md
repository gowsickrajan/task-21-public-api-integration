Build a working Weather App that fetches live weather data from a public API, handles invalid inputs and API failures, retries temporary failures, and includes automated tests.

# Weather App – API Integration (Task 21)

## 1. Project Overview

This project is a beginner-friendly **Flask Weather Web Application** built for Task 21 (**Public API Integration**). It takes a city name from the user, converts the city name into geographic coordinates (`latitude` and `longitude`), and fetches live current weather from the public **Open-Meteo API** without needing any API key or paid account.

---

## 2. Features

- Clean, responsive HTML/CSS interface for desktop and mobile screens.
- City lookup using Open-Meteo's **Geocoding API** followed by live weather lookup using Open-Meteo's **Forecast API**.
- Displays **city name**, **temperature (°C)**, **wind speed (km/h)**, **weather condition** (mapped from WMO weather codes), and **humidity (%)** when available.
- Validates empty, short/long, and invalid-character city names on the server before calling any API.
- Shows friendly error messages without exposing internal errors or Python stack traces.
- Retries **only temporary failures** (network errors, timeouts, HTTP `429`/`500`/`502`/`503`/`504`) up to **3 attempts** with a short pause between retries.
- Never retries invalid user inputs, unknown cities, invalid JSON responses, or permanent `4xx` client errors.
- Configurable settings via environment variables (documented in [`.env.example`](.env.example)), with **zero hardcoded secrets or API keys**.

---

## 3. API Endpoints Used

| Purpose | Public Endpoint | Required Key? |
|---|---|---|
| City -> Latitude/Longitude | `https://geocoding-api.open-meteo.com/v1/search` | No API key required |
| Live Weather Forecast | `https://api.open-meteo.com/v1/forecast` | No API key required |

---

## 4. Technologies & Folder Structure

- **Backend:** Python `3.13.1`, Flask (`3.1.3`), `requests` (`2.34.2`)
- **Frontend:** HTML5 (`templates/index.html`) and responsive CSS (`static/style.css`)
- **Testing:** `pytest` (`9.2.0`) with mocked HTTP calls (`tests/test_weather.py`)

```text
Task 21/
├── app.py                  # Flask routes and safe error handling
├── weather_service.py      # Input validation, Open-Meteo calls, and retry logic
├── templates/
│   └── index.html          # Responsive Jinja2 weather page
├── static/
│   └── style.css           # Clean desktop + mobile styles
├── tests/
│   └── test_weather.py     # Mocked pytest suite (16 tests)
├── requirements.txt        # Flask, requests, pytest
├── .env.example            # Optional environment configuration template
├── .gitignore              # Excludes .venv/, __pycache__/, .pytest_cache/, .env
├── README.md               # Setup, usage, and documentation
├── LEARNING_LOG.md         # API integration concepts and docs verification
└── TEST_REPORT.md          # Actual pytest and live startup test results
```

---

## 5. Installation Instructions (Windows PowerShell)

1. Open PowerShell inside `E:\ai\Task 21`:
   ```powershell
   cd "E:\ai\Task 21"
   python --version
   ```
2. Create and activate the virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
4. *(Optional)* Copy `.env.example` to `.env` if you want to customize timeout or retry delays:
   ```powershell
   Copy-Item .env.example .env
   ```

---

## 6. How to Run the Application (Windows PowerShell)

```powershell
cd "E:\ai\Task 21"
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:5000` in your browser, enter a city name (for example `Chennai` or `London`), and click **Get Weather**.

---

## 7. How to Run Tests (Windows PowerShell)

Run the mocked `pytest` suite (works offline without internet access):

```powershell
cd "E:\ai\Task 21"
.\.venv\Scripts\python.exe -m pytest -v
```

Syntax check all Python files:

```powershell
.\.venv\Scripts\python.exe -m py_compile app.py weather_service.py tests/test_weather.py
```

See [`TEST_REPORT.md`](TEST_REPORT.md) for the actual `16 passed` `pytest` output and live Open-Meteo verification results.

---

## 8. Error Handling and Retry Explanation

- **Input validation (`validate_city_name`):** Rejects empty input, single-character strings, overly long names (>100 chars), or numeric/symbol-only text before making any HTTP call.
- **Retry logic (`_request_json_with_retries`):** Retries up to **3 attempts** with a short `0.5s` wait between attempts **only** for temporary failures (`requests.Timeout`, `requests.ConnectionError`, HTTP `429`, `500`, `502`, `503`, `504`).
- **No useless retries:** Permanent `4xx` responses (like `400`), unknown cities (`CityNotFoundError`), and malformed JSON responses stop immediately after 1 attempt.
- **Safe user messages (`app.py`):** Maps custom exceptions (`InvalidCityError` -> `400`, `CityNotFoundError` -> `404`, `WeatherServiceError` -> `503`) and catches unexpected `Exception` as HTTP `500` with a generic safe message so internal stack traces never appear in the browser.

---

## 9. Screenshots

### Flask Server Running Locally (`app.py`)

![Flask Development Server Output](screenshots/task21-flask-server.png)

VS Code terminal running `.\.venv\Scripts\python.exe app.py` inside `E:\ai\Task 21`, serving the app on `http://127.0.0.1:5000` and handling `GET /` and `POST /` (`200`).

### Initial Weather Search Interface

![Weather App Search Interface](screenshots/task21-home-ui.jpg)

Initial Weather App search page open at `http://127.0.0.1:5000`.

### Entering a City Name (`erode`)

![Entering City Name in Weather App](screenshots/task21-city-input.jpg)

Entering `erode` in the search input before submitting the request.

### Live Open-Meteo Weather Result (`Erode, Tamil Nadu, India`)

![Live Weather Result for Erode](screenshots/task21-weather-result.jpg)

Live weather output returned from the Open-Meteo APIs for **Erode, Tamil Nadu, India**, displaying condition (`Overcast`), temperature (`29.1 °C`), wind speed (`5.1 km/h`), and humidity (`60%`).

---

## 10. What I Learned & AI Usage Disclosure

- **What I learned:** Public APIs often require chaining two calls (geocoding name -> coordinates -> forecast), temporary network issues need bounded retries while bad user input should fail fast, and automated `pytest` tests should mock external HTTP calls so test suites stay fast and reliable offline. See [`LEARNING_LOG.md`](LEARNING_LOG.md).
- **AI usage disclosure:** AI helped structure the Flask app, Open-Meteo service layer, HTML/CSS, mocked `pytest` suite, and documentation. Open-Meteo endpoint parameters were verified against `open-meteo.com/en/docs`, and all code, `pytest` tests, syntax checks, and live Flask + Open-Meteo requests were executed directly in this environment.
