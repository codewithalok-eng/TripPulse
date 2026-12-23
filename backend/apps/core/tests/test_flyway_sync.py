from pathlib import Path

from django.conf import settings

from apps.core.management.commands.sync_flyway_history import (
    compute_flyway_checksum,
    discover_flyway_sql_files,
)


def test_flyway_sql_migrations_discovered_with_deterministic_checksum():
    sql_dir = Path(settings.BASE_DIR).parent / "infrastructure" / "flyway" / "sql"
    migrations = discover_flyway_sql_files(sql_dir)
    versions = [m[0] for m in migrations]
    assert "1" in versions
    assert "2" in versions
    assert "3" in versions

    sample_sql = migrations[1][2].read_text(encoding="utf-8")
    assert compute_flyway_checksum(sample_sql) == compute_flyway_checksum(sample_sql)
    assert "vw_hotel_lead_pipeline_summary" in sample_sql
