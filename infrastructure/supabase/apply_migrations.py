"""Apply PRAVAH SQL migrations against Supabase PostgreSQL using psycopg.

Usage (from y:\\Raghu\\backend):
    .\\.venv\\Scripts\\python.exe ..\\infrastructure\\supabase\\apply_migrations.py
    .\\.venv\\Scripts\\python.exe ..\\infrastructure\\supabase\\apply_migrations.py --baseline-through 0009
"""

from __future__ import annotations

import argparse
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


def _verify_subphase_1_1_schema_present(cur: psycopg.Cursor) -> None:
    cur.execute(
        """
        SELECT COUNT(*) FROM information_schema.columns
        WHERE table_schema = 'public'
          AND (
              (table_name = 'civilian_reports' AND column_name = 'is_sos')
              OR (table_name = 'incidents' AND column_name = 'initial_location')
              OR (table_name = 'incident_classifications' AND column_name = 'recommended_departments')
              OR (table_name = 'notifications' AND column_name = 'alert_scope')
          );
        """
    )
    found = cur.fetchone()[0]
    if found < 4:
        raise SystemExit(
            "Cannot baseline through 0009: expected Subphase 1.1 amended schema columns are not all present."
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PRAVAH authoritative SQL migration runner.")
    parser.add_argument(
        "--baseline-through",
        default=None,
        help="Optional migration prefix (e.g. '0009') to record pre-applied migrations after verifying schema.",
    )
    args = parser.parse_args(argv)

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

            if args.baseline_through:
                _verify_subphase_1_1_schema_present(cur)
                for sql_file in migration_files:
                    prefix = sql_file.name.split("_", 1)[0]
                    if prefix <= args.baseline_through and sql_file.name not in applied:
                        cur.execute(
                            "INSERT INTO public._pravah_schema_migrations (filename) VALUES (%s) ON CONFLICT DO NOTHING;",
                            (sql_file.name,),
                        )
                        applied.add(sql_file.name)
                        print(f"[BASELINE] {sql_file.name}")
                conn.commit()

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
