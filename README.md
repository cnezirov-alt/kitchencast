# KitchenCast: restaurant demand forecasting and inventory planning

Course project for **Computer Modeling** (BSc Information Technology, Baku Engineering University).
Team of three: Cahandar Nazirov built the software; the other two members prepared the presentation and related class work.

KitchenCast forecasts how many portions of each dish a restaurant will sell and turns the forecast into ingredient needs, purchase orders and waste tracking.

## Forecasting

| Item | Value |
|---|---|
| Model | One global LightGBM model with quantile outputs (P10, P50, P90) |
| Inputs | Restaurant, dish, meal slot, weekday, month, weather, event, promotion |
| Data | Public Kaggle restaurant sales data: 50 restaurants, 14 dishes |
| Test | Six separate 14-day periods, October 2024 to January 2025 (2,211 rows). Each time the model is trained only on earlier days, and the 31 days before the test period are used to calibrate the interval |

| Average over the six periods | Error (wMAPE) | P10–P90 coverage (target 80%) |
|---|---|---|
| Model | 29.7% | 79.4% |
| Best simple average (dish and meal slot) | 40.9% | |
| Average per dish | 41.7% | |

The model beats every simple average in all six periods. Its error is between 27.1% and 31.1%.

Reproduce these numbers with `python scripts/evaluate.py`.

### Target leakage, found and fixed

The first version reported an error of about 9%. That was target leakage: the sales data has no booking numbers, so the input `confirmed_covers` had been calculated from the quantity sold in the same meal slot, which is almost the answer itself. The input is now removed from the model. Price was removed too: the training prices are from another market and the price of a future day is not known. Bookings entered by the chef still raise or lower the plan, through a separate rule. Two tests in `backend/tests/test_engine.py` fail if the leak comes back.

A newly trained model replaces the active one only if its held-out error is not worse. The code is in `backend/app/engine/forecast.py`.

## Stack

FastAPI, LightGBM, pandas, Oracle Database 23ai Free, Next.js (TypeScript), Docker Compose. The backend has 37 test functions in `backend/tests`.

## Run

1. The dataset is not in this repository. Download the restaurant sales CSV from Kaggle and save it as `data/restaurant_sales_data.csv`.
2. Start everything:

```bash
docker compose up --build -d
```

3. Open http://localhost:3002. API documentation: http://localhost:8001/docs.

The passwords in `docker-compose.yml` and `.env.example` are for the local demo only.

## Limits

- After the model, the app adjusts the plan with hand-set rules for location, holidays and bookings. The scores above are for the model alone; the rules have not been tested against real sales.
- The booking rule assumes 35 bookings per 100 portions. This number is an assumption, not a measurement.
- The weather in the test is the weather that was recorded, not a forecast, so real errors are probably higher.
- The data comes from another market. Dish names are mapped to local ones for the demo, so the numbers do not describe real restaurants in Baku.
- Suppliers, phone numbers and stock levels are invented demo data.

Built with the help of AI coding tools.
