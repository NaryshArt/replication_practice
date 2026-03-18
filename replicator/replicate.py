import os
import sys
import logging
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
import psycopg2.extras
from pymongo import MongoClient, UpdateOne
from dotenv import load_dotenv

load_dotenv()

POSTGRES_HOST     = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT     = int(os.getenv("POSTGRES_PORT", 5432))
POSTGRES_USER     = os.getenv("POSTGRES_USER", "admin")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "secret")
POSTGRES_DB       = os.getenv("POSTGRES_DB", "shop")

MONGO_HOST = os.getenv("MONGO_HOST", "localhost")
MONGO_PORT = int(os.getenv("MONGO_PORT", 27017))
MONGO_DB   = os.getenv("MONGO_DB", "shop_replica")

BATCH_SIZE = int(os.getenv("BATCH_SIZE", 1000))
STATE_FILE = os.getenv("STATE_FILE", "/app/state/last_sync.txt")
LOG_LEVEL  = os.getenv("LOG_LEVEL", "INFO")

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL),
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger("replicator")

EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc)


def read_last_sync() -> datetime:
    path = Path(STATE_FILE)
    if path.exists():
        try:
            ts = path.read_text().strip()
            dt = datetime.fromisoformat(ts)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            log.info("Last sync: %s", dt.isoformat())
            return dt
        except (ValueError, OSError) as exc:
            log.warning("Cannot read state file (%s), starting from epoch.", exc)
    log.info("No state file — full initial load.")
    return EPOCH


def save_last_sync(dt: datetime) -> None:
    path = Path(STATE_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dt.isoformat())

def fetch_customers(cur, last_sync: datetime) -> list:
    cur.execute(
        """
        SELECT id, name, email, created_at, deleted_at
        FROM customers
        WHERE created_at > %(ts)s
           OR (deleted_at IS NOT NULL AND deleted_at > %(ts)s)
        ORDER BY id
        """,
        {"ts": last_sync},
    )
    return cur.fetchall()


def fetch_products(cur, last_sync: datetime) -> list:
    cur.execute(
        """
        SELECT id, name, category, price, created_at, deleted_at
        FROM products
        WHERE created_at > %(ts)s
           OR (deleted_at IS NOT NULL AND deleted_at > %(ts)s)
        ORDER BY id
        """,
        {"ts": last_sync},
    )
    return cur.fetchall()


def fetch_orders(cur, last_sync: datetime) -> list:
    cur.execute(
        """
        SELECT
            o.id            AS order_id,
            o.customer_id,
            o.status,
            o.total_amount,
            o.created_at    AS placed_at,
            o.updated_at,
            o.deleted_at    AS order_deleted_at,
            oi.id           AS item_id,
            oi.quantity,
            oi.unit_price,
            p.id            AS product_id,
            p.name          AS product_name,
            p.category      AS product_category
        FROM orders o
        LEFT JOIN order_items oi ON oi.order_id = o.id
        LEFT JOIN products    p  ON p.id = oi.product_id
        WHERE o.updated_at > %(ts)s
           OR (o.deleted_at IS NOT NULL AND o.deleted_at > %(ts)s)
        ORDER BY o.id, oi.id
        """,
        {"ts": last_sync},
    )
    return cur.fetchall()

def _iso(dt):
    return dt.isoformat() if dt else None


def transform_customers(rows: list) -> list:
    now = datetime.now(tz=timezone.utc).isoformat()
    return [
        {
            "_id":        row["id"],
            "name":       row["name"],
            "email":      row["email"],
            "created_at": _iso(row["created_at"]),
            "deleted_at": _iso(row["deleted_at"]),
            "deleted":    row["deleted_at"] is not None,
            "synced_at":  now,
        }
        for row in rows
    ]


def transform_products(rows: list) -> list:
    now = datetime.now(tz=timezone.utc).isoformat()
    return [
        {
            "_id":        row["id"],
            "name":       row["name"],
            "category":   row["category"],
            "price":      float(row["price"]) if row["price"] else None,
            "created_at": _iso(row["created_at"]),
            "deleted_at": _iso(row["deleted_at"]),
            "deleted":    row["deleted_at"] is not None,
            "synced_at":  now,
        }
        for row in rows
    ]


def transform_orders(rows: list) -> list:
    now = datetime.now(tz=timezone.utc).isoformat()
    orders: dict = {}

    for row in rows:
        oid = row["order_id"]
        if oid not in orders:
            orders[oid] = {
                "_id":          oid,
                "customer_id":  row["customer_id"],
                "status":       row["status"],
                "total_amount": float(row["total_amount"]) if row["total_amount"] else 0.0,
                "placed_at":    _iso(row["placed_at"]),
                "updated_at":   _iso(row["updated_at"]),
                "deleted_at":   _iso(row["order_deleted_at"]),
                "deleted":      row["order_deleted_at"] is not None,
                "synced_at":    now,
                "items":        [],
            }
        if row["item_id"] is not None:
            orders[oid]["items"].append(
                {
                    "item_id":          row["item_id"],
                    "product_id":       row["product_id"],
                    "product_name":     row["product_name"],
                    "product_category": row["product_category"],
                    "quantity":         row["quantity"],
                    "unit_price":       float(row["unit_price"]) if row["unit_price"] else None,
                }
            )

    return list(orders.values())



def bulk_upsert(collection, docs: list, batch_size: int) -> int:
    if not docs:
        return 0
    total = 0
    for i in range(0, len(docs), batch_size):
        batch = docs[i : i + batch_size]
        ops = [UpdateOne({"_id": d["_id"]}, {"$set": d}, upsert=True) for d in batch]
        result = collection.bulk_write(ops, ordered=False)
        total += result.upserted_count + result.modified_count
    return total



def replicate() -> None:
    sync_start = datetime.now(tz=timezone.utc)
    log.info("=" * 60)
    log.info("Replication started at %s", sync_start.isoformat())

    try:
        pg_conn = psycopg2.connect(
            host=POSTGRES_HOST, port=POSTGRES_PORT,
            user=POSTGRES_USER, password=POSTGRES_PASSWORD,
            dbname=POSTGRES_DB,
        )
        pg_conn.autocommit = True
        cur = pg_conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        log.info("Connected to PostgreSQL")
    except psycopg2.OperationalError as exc:
        log.error("PostgreSQL connection failed: %s", exc)
        sys.exit(1)

    try:
        mongo = MongoClient(host=MONGO_HOST, port=MONGO_PORT, serverSelectionTimeoutMS=5000)
        db = mongo[MONGO_DB]
        db.command("ping")
        log.info("Connected to MongoDB")
    except Exception as exc:
        log.error("MongoDB connection failed: %s", exc)
        sys.exit(1)

    db["customers"].create_index("email",       sparse=True)
    db["customers"].create_index("deleted",     sparse=True)
    db["orders"].create_index("customer_id")
    db["orders"].create_index("deleted",        sparse=True)
    db["products"].create_index("category")

    last_sync = read_last_sync()

    log.info("Extracting changes since %s ...", last_sync.isoformat())
    raw_customers = fetch_customers(cur, last_sync)
    raw_products  = fetch_products(cur, last_sync)
    raw_orders    = fetch_orders(cur, last_sync)
    log.info("Extracted: %d customers, %d products, %d order rows",
             len(raw_customers), len(raw_products), len(raw_orders))

    customers = transform_customers(raw_customers)
    products  = transform_products(raw_products)
    orders    = transform_orders(raw_orders)
    log.info("Transformed: %d customers, %d products, %d orders",
             len(customers), len(products), len(orders))

    n_c = bulk_upsert(db["customers"], customers, BATCH_SIZE)
    n_p = bulk_upsert(db["products"],  products,  BATCH_SIZE)
    n_o = bulk_upsert(db["orders"],    orders,    BATCH_SIZE)

    save_last_sync(sync_start)

    elapsed = (datetime.now(tz=timezone.utc) - sync_start).total_seconds()
    log.info("Done in %.2fs | customers: %d | products: %d | orders: %d",
             elapsed, n_c, n_p, n_o)

    cur.close()
    pg_conn.close()
    mongo.close()


if __name__ == "__main__":
    replicate()
