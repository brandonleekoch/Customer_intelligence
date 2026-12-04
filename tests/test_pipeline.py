"""Integration checks for the generation and ingestion contract."""

from pathlib import Path

import duckdb
import pytest

from customer_intelligence.data.pipeline import TABLES, build, generate

CONFIG = (Path(__file__).resolve().parents[1] / "config" / "small.toml").read_bytes()


@pytest.fixture
def raw(tmp_path: Path) -> Path:
    folder = tmp_path / "raw"
    generate(folder, CONFIG)
    return folder


def test_repeatable_generation(raw: Path, tmp_path: Path) -> None:
    second = tmp_path / "second"
    generate(second, CONFIG)
    with duckdb.connect() as con:
        for table in TABLES:
            con.read_parquet(str(raw / f"{table}.parquet")).create_view("first_run")
            con.read_parquet(str(second / f"{table}.parquet")).create_view("second_run")
            for left, right in (
                ("first_run", "second_run"),
                ("second_run", "first_run"),
            ):
                assert con.execute(
                    f"SELECT count(*) FROM (SELECT * FROM {left} EXCEPT ALL SELECT * FROM {right})"
                ).fetchone() == (0,)
        changed = tmp_path / "changed"
        generate(changed, CONFIG.replace(b"seed = 2026", b"seed = 2027"))
        assert (raw / "customers.parquet").read_bytes() != (
            changed / "customers.parquet"
        ).read_bytes()


def test_build_and_views(raw: Path, tmp_path: Path) -> None:
    processed = tmp_path / "processed"
    counts = build(raw, processed)
    assert set(counts) == set(TABLES)
    assert all(count > 0 for count in counts.values())
    assert counts["customers"] == counts["experiment_assignments"] == 160
    with duckdb.connect(
        str(processed / "customer_intelligence.duckdb"), read_only=True
    ) as con:
        assert con.execute(
            "SELECT sum(events) FROM monthly_product_usage"
        ).fetchone() == (counts["product_events"],)
        assert con.execute("SELECT sum(attempts) FROM monthly_billing").fetchone() == (
            counts["transactions"],
        )
        assert con.execute(
            "SELECT count(DISTINCT variant) FROM experiment_assignments"
        ).fetchone() == (2,)
        assert (
            con.execute("SELECT count(*) FROM raw.product_events").fetchone()[0]
            > counts["product_events"]
        )
        for table, count in counts.items():
            assert con.read_parquet(str(processed / f"{table}.parquet")).count(
                "*"
            ).fetchone() == (count,)


@pytest.mark.parametrize(
    ("table", "sql", "message"),
    [
        (
            "customers",
            "SELECT * FROM original UNION ALL SELECT * FROM original LIMIT 161",
            "duplicate key",
        ),
        (
            "transactions",
            "SELECT * REPLACE (0 AS amount) FROM original",
            "CHECK constraint",
        ),
        (
            "support_tickets",
            "SELECT * REPLACE (-1 AS customer_id) FROM original",
            "foreign key constraint",
        ),
        (
            "product_events",
            "SELECT * REPLACE (NULL AS device) FROM original",
            "Missing devices",
        ),
        (
            "support_tickets",
            "SELECT * REPLACE (TIMESTAMP '1999-01-01' AS opened_at) FROM original",
            "Support ticket outside the active window",
        ),
        (
            "experiment_assignments",
            "SELECT * REPLACE (assigned_at + INTERVAL '1 day' AS assigned_at) FROM original",
            "Invalid experiment timing",
        ),
    ],
)
def test_invalid_input_is_rejected(
    raw: Path, tmp_path: Path, table: str, sql: str, message: str
) -> None:
    path = raw / f"{table}.parquet"
    old = path.rename(raw / "original.parquet")
    with duckdb.connect() as con:
        con.read_parquet(str(old)).create_view("original")
        con.execute(f"COPY ({sql}) TO ? (FORMAT PARQUET)", [str(path)])
    with pytest.raises(ValueError, match=message):
        build(raw, tmp_path / "processed")
    assert not list((tmp_path / "processed").iterdir())
