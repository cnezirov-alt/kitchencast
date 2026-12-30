from __future__ import annotations

import logging
import re
import time
from pathlib import Path

from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import DBAPIError

log = logging.getLogger("kitchencast.migrate")
SQL_FILES = ("01_schema.sql", "02_views.sql", "03_context_triggers.sql", "04_seed.sql")
CORE_TABLES = (
    "users", "restaurants", "memberships", "suppliers", "ingredients", "dishes", "recipe_items",
    "model_registry", "daily_planning_inputs", "sales_records", "demand_forecasts", "purchase_orders",
    "po_lines", "ingredient_batches", "waste_logs", "stock_movements", "audit_log",
)
PLSQL_START = re.compile(r"^\s*(CREATE\s+(OR\s+REPLACE\s+)?(TRIGGER|PROCEDURE|FUNCTION|PACKAGE)|BEGIN|DECLARE)\b", re.I)


def split_statements(sql: str) -> list[str]:
    statements, buf, in_plsql = [], [], False
    for line in sql.splitlines():
        stripped = line.strip()
        if not buf and (not stripped or stripped.startswith("--")):
            continue
        if not buf and PLSQL_START.match(line):
            in_plsql = True
        if in_plsql:
            if stripped == "/":
                statements.append("\n".join(buf).strip())
                buf, in_plsql = [], False
            else:
                buf.append(line)
            continue
        buf.append(line)
        if stripped.endswith(";"):
            stmt = "\n".join(buf).strip().rstrip(";").strip()
            if stmt.upper() != "COMMIT":
                statements.append(stmt)
            buf = []
    return [s for s in statements if s]


def wait_for_db(engine: Engine, timeout_s: int = 180) -> None:
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1 FROM dual"))
            return
        except DBAPIError as exc:
            if time.monotonic() > deadline:
                raise
            log.warning("Oracle not ready yet (%s); retrying in 5 s", exc.orig)
            time.sleep(5)


def run_files(engine: Engine, sql_dir: Path, files=SQL_FILES) -> int:
    count = 0
    with engine.begin() as conn:
        for name in files:
            for stmt in split_statements((sql_dir / name).read_text(encoding="utf-8")):
                conn.exec_driver_sql(stmt)
                count += 1
    return count


DROP_ALL = """
BEGIN
    FOR j IN (SELECT job_name FROM user_scheduler_jobs) LOOP
        DBMS_SCHEDULER.DROP_JOB(j.job_name, force => TRUE);
    END LOOP;
    FOR o IN (SELECT object_name, object_type FROM user_objects
              WHERE object_type IN ('VIEW', 'PROCEDURE', 'PACKAGE', 'TABLE', 'SEQUENCE')
                AND object_name NOT LIKE 'ISEQ$$%'
              ORDER BY DECODE(object_type, 'VIEW', 1, 'PROCEDURE', 2, 'PACKAGE', 3, 'TABLE', 4, 5)) LOOP
        IF o.object_type = 'TABLE' THEN
            EXECUTE IMMEDIATE 'DROP TABLE "' || o.object_name || '" CASCADE CONSTRAINTS PURGE';
        ELSE
            EXECUTE IMMEDIATE 'DROP ' || o.object_type || ' "' || o.object_name || '"';
        END IF;
    END LOOP;
END;"""


def reset_schema(engine: Engine, sql_dir: Path) -> int:
    wait_for_db(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql(DROP_ALL)
    return run_files(engine, sql_dir)


def ensure_schema(engine: Engine, sql_dir: Path) -> bool:
    wait_for_db(engine)
    existing = {t.lower() for t in inspect(engine).get_table_names()}
    if set(CORE_TABLES).issubset(existing):
        return False
    if existing:
        log.warning("Detected incomplete schema %s; resetting cleanly", sorted(existing))
        reset_schema(engine, sql_dir)
        return True
    n = run_files(engine, sql_dir)
    log.info("Database schema created (%d statements)", n)
    return True


if __name__ == "__main__":
    import sys

    from .config import get_settings
    from .db import engine

    logging.basicConfig(level=logging.INFO)
    from .services.bootstrap import ensure_demo

    if "--reset" in sys.argv:
        print(f"Rebuilt schema and demo data ({reset_schema(engine, get_settings().sql_dir)} statements).")
    else:
        print("Schema ready." if ensure_schema(engine, get_settings().sql_dir) else "Schema already up to date.")
    ensure_demo(engine)
