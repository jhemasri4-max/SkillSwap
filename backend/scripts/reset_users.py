from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import MetaData, Table, delete, func, inspect, select, text
from sqlalchemy.engine import Connection, Engine

from app.database import engine

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TARGET_DATABASE = "skill_exchange_db"
CONFIRMATION = f"RESET {TARGET_DATABASE}"


def _postgres_binary(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for version in ("16", "15", "14", "13"):
        candidate = Path("C:/Program Files/PostgreSQL") / version / "bin" / f"{name}.exe"
        if candidate.exists():
            return str(candidate)
    raise RuntimeError(f"{name} was not found. Install PostgreSQL client tools or add them to PATH.")


def _subprocess_env() -> dict[str, str]:
    environment = os.environ.copy()
    password = engine.url.password
    if password:
        environment["PGPASSWORD"] = password
    return environment


def verify_backup(backup_path: Path, pg_restore_path: str) -> None:
    if not backup_path.is_file() or backup_path.stat().st_size == 0:
        raise RuntimeError("Backup file is missing or empty.")
    with backup_path.open("rb") as backup:
        archive_signature = backup.read(5)
    if archive_signature != b"PGDMP":
        raise RuntimeError("Backup is not a PostgreSQL custom-format archive.")
    result = subprocess.run(
        [pg_restore_path, "--list", str(backup_path)],
        check=False,
        capture_output=True,
        text=True,
        env=_subprocess_env(),
    )
    if result.returncode != 0:
        raise RuntimeError("pg_restore could not read the backup archive.")
    if "TABLE DATA public users" not in result.stdout or "TABLE DATA public skills" not in result.stdout:
        raise RuntimeError("Backup archive does not contain both user and skill-catalog data.")


def backup_database(backup_path: Path) -> None:
    pg_dump_path = _postgres_binary("pg_dump")
    pg_restore_path = _postgres_binary("pg_restore")
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    url = engine.url
    args = [
        pg_dump_path,
        "--format=custom",
        "--no-owner",
        "--no-privileges",
        "--host",
        url.host or "localhost",
        "--port",
        str(url.port or 5432),
        "--username",
        url.username or "",
        "--dbname",
        url.database or "",
        "--file",
        str(backup_path),
    ]
    result = subprocess.run(args, check=False, capture_output=True, text=True, env=_subprocess_env())
    if result.returncode != 0:
        backup_path.unlink(missing_ok=True)
        raise RuntimeError("pg_dump failed; the database was not changed.")
    verify_backup(backup_path, pg_restore_path)


def user_dependent_tables(connection: Connection) -> tuple[list[str], dict[str, list[str]]]:
    inspector = inspect(connection)
    schema = inspector.default_schema_name
    names = inspector.get_table_names(schema=schema)
    foreign_keys = {
        name: [
            key["referred_table"]
            for key in inspector.get_foreign_keys(name, schema=schema)
            if key.get("referred_table")
        ]
        for name in names
    }
    reachable = {"users"}
    changed = True
    while changed:
        changed = False
        for child, parents in foreign_keys.items():
            if child not in reachable and any(parent in reachable for parent in parents):
                reachable.add(child)
                changed = True
    reachable.discard("users")

    ordered: list[str] = []
    remaining = set(reachable)
    while remaining:
        leaf_tables = sorted(
            name
            for name in remaining
            if not any(
                name in foreign_keys.get(child, [])
                for child in remaining
                if child != name
            )
        )
        if not leaf_tables:
            raise RuntimeError("A cycle was found in the user-dependent foreign-key graph.")
        ordered.extend(leaf_tables)
        remaining.difference_update(leaf_tables)
    return ordered, foreign_keys


def delete_user_data(connection: Connection) -> tuple[dict[str, int], int, int]:
    inspector = inspect(connection)
    schema = inspector.default_schema_name
    tables = set(inspector.get_table_names(schema=schema))
    if "users" not in tables or "skills" not in tables:
        raise RuntimeError("The target database is missing required users or skills tables.")
    skill_table = Table("skills", MetaData(), autoload_with=connection, schema=schema)
    user_table = Table("users", MetaData(), autoload_with=connection, schema=schema)
    tables_in_order, _ = user_dependent_tables(connection)
    if connection.dialect.name == "postgresql":
        connection.execute(text("SET LOCAL lock_timeout = '10s'"))
        preparer = connection.dialect.identifier_preparer
        qualified_tables = [
            f"{preparer.quote_schema(schema)}.{preparer.quote(name)}"
            for name in [*tables_in_order, "users"]
        ]
        connection.execute(text(
            f"LOCK TABLE {', '.join(qualified_tables)} IN ACCESS EXCLUSIVE MODE"
        ))
        connection.execute(text(
            f"LOCK TABLE {preparer.quote_schema(schema)}.{preparer.quote('skills')} IN SHARE MODE"
        ))
    counts = {
        name: connection.execute(
            select(func.count()).select_from(Table(name, MetaData(), autoload_with=connection, schema=schema))
        ).scalar_one()
        for name in [*tables_in_order, "users"]
    }
    skills_before = connection.execute(select(func.count()).select_from(skill_table)).scalar_one()
    deleted: dict[str, int] = {}
    for name in tables_in_order:
        table = Table(name, MetaData(), autoload_with=connection, schema=schema)
        result = connection.execute(delete(table))
        deleted[name] = result.rowcount or 0
    user_result = connection.execute(delete(user_table))
    deleted["users"] = user_result.rowcount or 0
    users_after = connection.execute(select(func.count()).select_from(user_table)).scalar_one()
    skills_after = connection.execute(select(func.count()).select_from(skill_table)).scalar_one()
    if users_after != 0:
        raise RuntimeError("User reset verification failed; transaction will be rolled back.")
    if skills_after != skills_before:
        raise RuntimeError("Skill catalog changed unexpectedly; transaction will be rolled back.")
    if any(connection.execute(
        select(func.count()).select_from(Table(name, MetaData(), autoload_with=connection, schema=schema))
    ).scalar_one() for name in tables_in_order):
        raise RuntimeError("User-dependent records remain; transaction will be rolled back.")
    return deleted, skills_before, users_after


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Back up skill_exchange_db and remove user-owned data while preserving the skill catalog."
    )
    parser.add_argument("--backup-file", type=Path, help="Destination for the verified custom-format PostgreSQL backup.")
    parser.add_argument("--confirm", help=f"Required exact confirmation phrase: {CONFIRMATION!r}")
    parser.add_argument(
        "--backup-only",
        action="store_true",
        help="Create and verify the backup without deleting any database rows.",
    )
    args = parser.parse_args()

    if args.backup_only and args.confirm:
        parser.error("--backup-only cannot be combined with --confirm.")
    if engine.dialect.name != "postgresql" or engine.url.database != TARGET_DATABASE:
        raise RuntimeError(f"Refusing reset: expected PostgreSQL database {TARGET_DATABASE!r}.")

    backup_path = args.backup_file or PROJECT_ROOT / (
        "skill_exchange_db-before-user-reset-"
        + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + ".backup"
    )
    if backup_path.exists():
        raise RuntimeError(f"Refusing to overwrite an existing backup: {backup_path}")
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
        user_count = connection.execute(text("SELECT COUNT(*) FROM users")).scalar_one()
        skill_count = connection.execute(text("SELECT COUNT(*) FROM skills")).scalar_one()
        dependent_tables, _ = user_dependent_tables(connection)
        metadata = MetaData()
        table_counts = {
            name: connection.execute(
                select(func.count()).select_from(Table(name, metadata, autoload_with=connection))
            ).scalar_one()
            for name in [*dependent_tables, "users"]
        }

    print(f"Target database: {TARGET_DATABASE} (PostgreSQL)")
    print(f"Student accounts to delete: {user_count}")
    print(f"Skill catalog rows to preserve: {skill_count}")
    print("User-dependent tables and rows:")
    for name, count in table_counts.items():
        print(f"  {name}: {count}")
    print("Application configuration and the skills table are preserved.")
    print(f"Creating backup: {backup_path}")
    backup_database(backup_path)
    verify_backup(backup_path, _postgres_binary("pg_restore"))
    print(f"Verified backup archive: {backup_path} ({backup_path.stat().st_size} bytes)")

    if args.backup_only:
        print("Backup-only mode complete. No database rows were changed.")
        return

    if args.confirm:
        if args.confirm != CONFIRMATION:
            raise RuntimeError(f"Incorrect confirmation. Required: {CONFIRMATION}")
    else:
        typed = input(f"Type {CONFIRMATION!r} to permanently delete the listed records: ")
        if typed != CONFIRMATION:
            print("Reset cancelled. No database rows were changed.")
            return

    with engine.begin() as connection:
        deleted, skills_before, users_after = delete_user_data(connection)
    print("Reset completed.")
    print(f"Deleted rows: {deleted}")
    print(f"Remaining student accounts: {users_after}")
    print(f"Preserved skill catalog rows: {skills_before}")
    print(f"Verified backup: {backup_path}")


if __name__ == "__main__":
    main()
