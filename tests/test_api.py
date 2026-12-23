import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main
from fastapi.testclient import TestClient


def temporary_client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE", tmp_path / "test.db")
    main.create_tables()
    return TestClient(main.app)


def test_create_and_list_product(tmp_path, monkeypatch):
    client = temporary_client(tmp_path, monkeypatch)
    response = client.post(
        "/products",
        json={"name": "Medium Suitcase", "quantity": 10, "price": 232.0},
    )
    assert response.status_code == 201
    assert response.json()["name"] == "Medium Suitcase"
    assert len(client.get("/products").json()) == 1


def test_missing_product_returns_404(tmp_path, monkeypatch):
    client = temporary_client(tmp_path, monkeypatch)
    assert client.get("/products/999").status_code == 404


def test_negative_quantity_is_rejected(tmp_path, monkeypatch):
    client = temporary_client(tmp_path, monkeypatch)
    response = client.post(
        "/products",
        json={"name": "Wallet", "quantity": -1, "price": 57.0},
    )
    assert response.status_code == 422


def test_sale_decrements_stock_and_enters_summary(tmp_path, monkeypatch):
    client = temporary_client(tmp_path, monkeypatch)
    product = client.post(
        "/products",
        json={"name": "Medium Suitcase", "quantity": 10, "price": 232.0},
    ).json()
    sale = client.post(
        "/sales", json={"product_id": product["id"], "quantity": 3}
    )
    assert sale.status_code == 201
    assert sale.json()["total"] == 696.0
    assert client.get(f"/products/{product['id']}").json()["quantity"] == 7
    summary = client.get("/reports/summary").json()
    assert summary["total_revenue"] == 696.0
    assert summary["best_seller"]["product"] == "Medium Suitcase"


def test_sale_without_stock_returns_409(tmp_path, monkeypatch):
    client = temporary_client(tmp_path, monkeypatch)
    product = client.post(
        "/products",
        json={"name": "Wallet", "quantity": 2, "price": 57.0},
    ).json()
    response = client.post(
        "/sales", json={"product_id": product["id"], "quantity": 5}
    )
    assert response.status_code == 409


def test_search_and_low_stock(tmp_path, monkeypatch):
    client = temporary_client(tmp_path, monkeypatch)
    client.post("/products", json={"name": "Medium Suitcase", "quantity": 3, "price": 232.0})
    client.post("/products", json={"name": "Black Pen", "quantity": 80, "price": 3.5})
    assert len(client.get("/products", params={"search": "suitcase"}).json()) == 1
    low = client.get("/products/low-stock").json()
    assert [p["name"] for p in low] == ["Medium Suitcase"]
