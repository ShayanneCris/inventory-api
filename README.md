# Inventory API

A REST API for a small shop's inventory and sales, built with Python,
FastAPI and SQLite: two linked tables (products and sales), a business
rule that rejects overselling, name search, low-stock alerts and an SQL
summary report — with validation, automatic documentation and tests.

## Endpoints

| Method | Route | What it does |
| ------ | ----- | ------------ |
| GET | `/products` | List products (`?search=` filters by name) |
| POST | `/products` | Create a product |
| GET | `/products/low-stock` | Products running low |
| GET | `/products/{id}` | Get one product |
| PUT | `/products/{id}` | Update a product |
| DELETE | `/products/{id}` | Delete a product |
| POST | `/sales` | Register a sale (decrements stock, 409 if insufficient) |
| GET | `/sales` | List sales with product names |
| GET | `/reports/summary` | Total revenue, stock value, best seller |

Interactive documentation is generated automatically at `/docs`.

## How to run

```bash
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload
```

Then open http://127.0.0.1:8000/docs in your browser.

## Tests

```bash
python -m pytest tests/
```

## What I practiced

- REST API design with FastAPI (routes, status codes, validation)
- Relational database design: two linked tables with a foreign key
- Business rules: a sale decrements stock and is rejected with 409
  when stock is insufficient
- SQL aggregation and JOINs for the summary report
- API tests with FastAPI's TestClient and a temporary database

## Next steps

- [ ] Authentication
- [ ] Deploy the API so it has a public URL
