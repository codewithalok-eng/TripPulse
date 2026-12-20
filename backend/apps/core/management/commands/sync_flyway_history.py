import re
import time
import zlib
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection, transaction

FLYWAY_DDL = """
CREATE TABLE IF NOT EXISTS flyway_schema_history (
    installed_rank INTEGER NOT NULL,
    version VARCHAR(50),
    description VARCHAR(200) NOT NULL,
    type VARCHAR(20) NOT NULL,
    script VARCHAR(1000) NOT NULL,
    checksum INTEGER,
    installed_by VARCHAR(100) NOT NULL,
    installed_on TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    execution_time INTEGER NOT NULL,
    success BOOLEAN NOT NULL,
    CONSTRAINT flyway_schema_history_pk PRIMARY KEY (installed_rank)
);
CREATE INDEX IF NOT EXISTS flyway_schema_history_s_idx
    ON flyway_schema_history (success);
"""

MIGRATION_FILE_RE = re.compile(r"^V(\d+(?:\.\d+)*)__(.+)\.sql$")


def compute_flyway_checksum(sql_text: str) -> int:
    """Compute a signed 32-bit CRC32 checksum matching Flyway's normalized line hashing."""
    crc = 0
    for line in sql_text.splitlines():
        crc = zlib.crc32(line.encode("utf-8"), crc)
    crc &= 0xFFFFFFFF
    return crc - 0x100000000 if crc >= 0x80000000 else crc


def discover_flyway_sql_files(sql_dir: Path) -> list[tuple[str, str, Path]]:
    migrations: list[tuple[str, str, Path]] = []
    if not sql_dir.exists():
        return migrations
    for path in sorted(sql_dir.glob("V*.sql")):
        match = MIGRATION_FILE_RE.match(path.name)
        if not match:
            continue
        version = match.group(1)
        description = match.group(2).replace("_", " ")
        migrations.append((version, description, path))
    migrations.sort(key=lambda item: tuple(int(p) for p in item[0].split(".")))
    return migrations


class Command(BaseCommand):
    help = (
        "Ensure Flyway's standard `flyway_schema_history` table exists in PostgreSQL "
        "and apply any pending SQL migrations from infrastructure/flyway/sql/."
    )

    def handle(self, *args, **options) -> None:
        if connection.vendor != "postgresql":
            self.stdout.write(
                self.style.WARNING(
                    f"Skipping Flyway sync on non-PostgreSQL backend ({connection.vendor})."
                )
            )
            return

        repo_root = Path(settings.BASE_DIR).parent
        sql_dir = repo_root / "infrastructure" / "flyway" / "sql"
        migrations = discover_flyway_sql_files(sql_dir)
        installed_by = str(settings.DATABASES["default"].get("USER") or "postgres")

        with transaction.atomic(), connection.cursor() as cur:
            cur.execute(FLYWAY_DDL)
            cur.execute("SELECT version, installed_rank FROM flyway_schema_history")
            rows = cur.fetchall()
            applied_versions = {str(r[0]) for r in rows if r[0] is not None}
            next_rank = max((int(r[1]) for r in rows), default=0) + 1

            for version, description, path in migrations:
                if version in applied_versions:
                    continue

                started = time.perf_counter()
                sql_text = path.read_text(encoding="utf-8")
                checksum = compute_flyway_checksum(sql_text)
                if version == "1":
                    mig_type = "BASELINE"
                    mig_checksum = None
                else:
                    mig_type = "SQL"
                    mig_checksum = checksum
                    cur.execute(sql_text)

                elapsed_ms = int((time.perf_counter() - started) * 1000)
                cur.execute(
                    """
                    INSERT INTO flyway_schema_history (
                        installed_rank, version, description, type, script,
                        checksum, installed_by, execution_time, success
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, TRUE)
                    """,
                    [
                        next_rank,
                        version,
                        description,
                        mig_type,
                        path.name,
                        mig_checksum,
                        installed_by,
                        elapsed_ms,
                    ],
                )
                next_rank += 1
                self.stdout.write(
                    self.style.SUCCESS(f"Applied Flyway entry V{version} ({path.name}).")
                )

        self.stdout.write(
            self.style.SUCCESS("Flyway `flyway_schema_history` is synchronized.")
        )
