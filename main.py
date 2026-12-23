"""Inventory API — API REST de estoque e vendas.

A API (rotas, campos e respostas) fica em inglês, que é o padrão que
clientes e recrutadores de fora esperam. Os comentários ficam em
português para estudo.

- GET    = buscar / listar
- POST   = criar
- PUT    = atualizar
- DELETE = apagar

Os dados ficam num banco SQLite (um arquivo só). FastAPI cria a API e
a página de documentação automática em /docs.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

DATABASE = Path(__file__).parent / "inventory.db"

app = FastAPI(title="Inventory API")


# ---------------------------------------------------------------- banco
@contextmanager
def connect():
    """Abre a conexão com o banco e fecha no final, mesmo se der erro."""
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def create_tables() -> None:
    """Duas tabelas ligadas: products e sales.

    Cada venda guarda o product_id, que aponta para um produto — isso
    se chama chave estrangeira (foreign key).
    """
    with connect() as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0,
                price REAL NOT NULL DEFAULT 0
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL REFERENCES products(id),
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                total REAL NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )


create_tables()


# ------------------------------------------------------------- validação
class ProductInput(BaseModel):
    """O que a API aceita receber. Se vier errado, ela recusa sozinha."""

    name: str = Field(min_length=1)
    quantity: int = Field(ge=0)
    price: float = Field(ge=0)


class SaleInput(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)


def row_to_product(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "quantity": row["quantity"],
        "price": row["price"],
    }


# ---------------------------------------------------------------- rotas
@app.get("/")
def home() -> dict:
    return {"message": "Inventory API is running. See /docs"}


@app.get("/products")
def list_products(search: str = "") -> list[dict]:
    """Lista produtos. Com ?search=bag, filtra pelo nome."""
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM products WHERE name LIKE ? ORDER BY id",
            (f"%{search}%",),
        ).fetchall()
    return [row_to_product(row) for row in rows]


@app.get("/products/low-stock")
def low_stock(limit: int = 5) -> list[dict]:
    """Produtos acabando: quantidade menor ou igual ao limite."""
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM products WHERE quantity <= ? ORDER BY quantity",
            (limit,),
        ).fetchall()
    return [row_to_product(row) for row in rows]


@app.post("/products", status_code=201)
def create_product(product: ProductInput) -> dict:
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO products (name, quantity, price) VALUES (?, ?, ?)",
            (product.name.strip(), product.quantity, product.price),
        )
        row = db.execute(
            "SELECT * FROM products WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return row_to_product(row)


@app.get("/products/{product_id}")
def get_product(product_id: int) -> dict:
    with connect() as db:
        row = db.execute(
            "SELECT * FROM products WHERE id = ?", (product_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return row_to_product(row)


@app.put("/products/{product_id}")
def update_product(product_id: int, product: ProductInput) -> dict:
    with connect() as db:
        cursor = db.execute(
            "UPDATE products SET name = ?, quantity = ?, price = ? WHERE id = ?",
            (product.name.strip(), product.quantity, product.price, product_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Product not found")
        row = db.execute(
            "SELECT * FROM products WHERE id = ?", (product_id,)
        ).fetchone()
    return row_to_product(row)


@app.delete("/products/{product_id}")
def delete_product(product_id: int) -> dict:
    with connect() as db:
        cursor = db.execute(
            "DELETE FROM products WHERE id = ?", (product_id,)
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Product not found")
    return {"message": "Product deleted"}


# ------------------------------------------------------- vendas e resumo
@app.post("/sales", status_code=201)
def register_sale(sale: SaleInput) -> dict:
    """Registra uma venda e baixa o estoque.

    Regra de negócio: não dá para vender mais do que tem em estoque.
    Se tentar, a API responde 409 (conflito).
    """
    with connect() as db:
        product = db.execute(
            "SELECT * FROM products WHERE id = ?", (sale.product_id,)
        ).fetchone()
        if product is None:
            raise HTTPException(status_code=404, detail="Product not found")
        if sale.quantity > product["quantity"]:
            raise HTTPException(
                status_code=409,
                detail=f"Insufficient stock: {product['quantity']} left",
            )
        total = round(sale.quantity * product["price"], 2)
        cursor = db.execute(
            "INSERT INTO sales (product_id, quantity, unit_price, total)"
            " VALUES (?, ?, ?, ?)",
            (sale.product_id, sale.quantity, product["price"], total),
        )
        db.execute(
            "UPDATE products SET quantity = quantity - ? WHERE id = ?",
            (sale.quantity, sale.product_id),
        )
        row = db.execute(
            "SELECT * FROM sales WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return {
        "id": row["id"],
        "product_id": row["product_id"],
        "product": product["name"],
        "quantity": row["quantity"],
        "unit_price": row["unit_price"],
        "total": row["total"],
        "created_at": row["created_at"],
    }


@app.get("/sales")
def list_sales() -> list[dict]:
    """JOIN junta as duas tabelas: mostra o nome do produto na venda."""
    with connect() as db:
        rows = db.execute(
            """
            SELECT s.id, s.product_id, p.name AS product, s.quantity,
                   s.unit_price, s.total, s.created_at
            FROM sales s JOIN products p ON p.id = s.product_id
            ORDER BY s.id DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


@app.get("/reports/summary")
def summary() -> dict:
    """Números do negócio, calculados pelo banco com SQL."""
    with connect() as db:
        totals = db.execute(
            "SELECT COUNT(*) AS sales, COALESCE(SUM(total), 0) AS revenue"
            " FROM sales"
        ).fetchone()
        stock = db.execute(
            "SELECT COUNT(*) AS products,"
            " COALESCE(SUM(quantity * price), 0) AS stock_value"
            " FROM products"
        ).fetchone()
        best_seller = db.execute(
            """
            SELECT p.name AS product, SUM(s.quantity) AS units
            FROM sales s JOIN products p ON p.id = s.product_id
            GROUP BY p.name ORDER BY units DESC LIMIT 1
            """
        ).fetchone()
    return {
        "total_sales": totals["sales"],
        "total_revenue": round(totals["revenue"], 2),
        "products_registered": stock["products"],
        "stock_value": round(stock["stock_value"], 2),
        "best_seller": dict(best_seller) if best_seller else None,
    }
