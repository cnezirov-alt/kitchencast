# KitchenCast: restaurant demand forecasting and inventory planning

Course project for **Computer Modeling** (BSc Information Technology, Baku Engineering University).
Team of three: Cahandar Nazirov built the software; the other two members prepared the presentation and related class work.

KitchenCast forecasts how many portions of each dish a restaurant will sell and turns the forecast into ingredient needs, purchase orders and waste tracking.

## Forecasting

| Item | Value |
|---|---|
| Model | One global LightGBM model with quantile outputs (P10, P50, P90) |
| Inputs | Restaurant, dish, meal slot, weekday, month, weather, event, promotion, price |
| Data | Public Kaggle restaurant sales data: 50 restaurants, 14 dishes |
| Split | Last 14 days held out, 45 days before them used to calibrate the intervals |
| Error (wMAPE) on held-out days | 28.4%, against 41.5% for a simple per-dish average |
| P10–P90 interval coverage | 77% (target 80%) |

A newly trained model replaces the active one only if its held-out error is not worse. The code is in `backend/app/engine/forecast.py`.

## Stack

FastAPI, LightGBM, pandas, Oracle Database 23ai Free, Next.js (TypeScript), Docker Compose. The backend has 35 test functions in `backend/tests`.

## Run

1. The dataset is not in this repository. Download the restaurant sales CSV from Kaggle and save it as `data/restaurant_sales_data.csv`.
2. Start everything:

```bash
docker compose up --build -d
```

3. Open http://localhost:3002. API documentation: http://localhost:8001/docs.

The passwords in `docker-compose.yml` and `.env.example` are for the local demo only.

## Limits

- The data comes from another market. Dish names are mapped to local ones for the demo, so the numbers do not describe real restaurants in Baku.
- Suppliers, phone numbers and stock levels are invented demo data.

Built with the help of AI coding tools.
