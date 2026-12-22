"""Apply PRAVAH SQL migrations against Supabase PostgreSQL using psycopg.

Usage (from y:\\Raghu\\backend):
    .\\.venv\\Scripts\\python.exe ..\\infrastructure\\supabase\\apply_migrations.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv


def _resolve_database_url() -> str:
    backend_env = Path(__file__).resolve().parents[2] / "backend" / ".env"
    if backend_env.exists():
        load_dotenv(backend_env)

    raw_url = os.getenv("DATABASE_URL", "").strip()
    if not raw_url:
        raise SystemExit(
            "DATABASE_URL is not set. Add your Supabase PostgreSQL connection string to backend/.env first."
        )
    if raw_url.startswith("postgresql+psycopg://"):
        return "postgresql://" + raw_url.removeprefix("postgresql+psycopg://")
    return raw_url


def main() -> int:
    dsn = _resolve_database_url()
    migrations_dir = Path(__file__).resolve().parent / "migrations"
    migration_files = sorted(migrations_dir.glob("*.sql"))
    if not migration_files:
        raise SystemExit(f"No .sql files found in {migrations_dir}")

    with psycopg.connect(dsn, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS public._pravah_schema_migrations (
                    filename TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW())
                );
                """
            )
            conn.commit()

            cur.execute("SELECT filename FROM public._pravah_schema_migrations;")
            applied = {row[0] for row in cur.fetchall()}

            for sql_file in migration_files:
                if sql_file.name in applied:
                    print(f"[SKIP] {sql_file.name} (already applied)")
                    continue
                print(f"[APPLY] {sql_file.name} ...")
                sql_text = sql_file.read_text(encoding="utf-8")
                cur.execute(sql_text)
                cur.execute(
                    "INSERT INTO public._pravah_schema_migrations (filename) VALUES (%s);",
                    (sql_file.name,),
                )
                conn.commit()
                print(f"[OK] {sql_file.name}")

    print("All migrations processed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
