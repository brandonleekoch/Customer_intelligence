"""Generate, ingest and validate a reproducible synthetic SaaS dataset."""

import argparse
import logging
import shutil
import tomllib
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

TABLES = {
    "customers": "customer_id",
    "subscriptions": "subscription_id",
    "transactions": "transaction_id",
    "product_events": "event_id",
    "support_tickets": "ticket_id",
    "experiment_assignments": "customer_id, experiment_id",
    "churn_events": "customer_id",
}
LOGGER = logging.getLogger(__name__)
RESOURCES = files(__package__)


@dataclass(frozen=True)
class Settings:
    """Parameters for a single observation window and simulation."""

    seed: int
    customers: int
    months: int
    start: date
    events_per_month: int
    treatment_lift: float
    missing_rate: float
    duplicate_rate: float

    @classmethod
    def read(cls, source: bytes) -> "Settings":
        """Read a complete TOML configuration and validate parameter domains."""
        settings = cls(**tomllib.loads(source.decode()))
        for name in ("customers", "months", "events_per_month"):
            value = getattr(settings, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if type(settings.seed) is not int or not 0 <= settings.seed < 2**63:
            raise ValueError("seed must be an integer in [0, 2^63)")
        if type(settings.start) is not date or settings.start.day != 1:
            raise ValueError("start must be a TOML date on the first day of a month")
        if not -0.5 <= settings.treatment_lift <= 1:
            raise ValueError("treatment_lift must be in [-0.5, 1]")
        for name in ("missing_rate", "duplicate_rate"):
            if not 0 <= getattr(settings, name) <= 0.25:
                raise ValueError(f"{name} must be in [0, 0.25]")
        return settings

    def bind(self, con: duckdb.DuckDBPyConnection) -> None:
        """Expose configuration as a typed one-row relation for SQL."""
        con.execute(
            """
            CREATE TEMP TABLE settings AS
            SELECT ?::BIGINT seed, ?::BIGINT customers, ?::BIGINT window_months,
                   ?::DATE start_date, ?::INTEGER events_per_month,
                   ?::DOUBLE treatment_lift, ?::DOUBLE missing_rate, ?::DOUBLE duplicate_rate
            """,
            list(vars(self).values()),
        )


def generate(raw: Path, config: bytes) -> None:
    """Generate all seven raw Parquet relations and record the input config."""
    settings = Settings.read(config)
    raw.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=raw) as staging, duckdb.connect() as con:
        settings.bind(con)
        con.execute(RESOURCES.joinpath("generate.sql").read_text())
        for table, keys in TABLES.items():
            query = f"SELECT * FROM {table}"
            if table == "product_events":
                query += """
                    UNION ALL SELECT * FROM product_events
                    WHERE draw(event_id, 0, 'duplicate') < (SELECT duplicate_rate FROM settings)
                """
            con.execute(
                f"COPY ({query} ORDER BY {keys}) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",
                [str(Path(staging) / f"{table}.parquet")],
            )
        for table in TABLES:
            (Path(staging) / f"{table}.parquet").replace(raw / f"{table}.parquet")
        (raw / "generation.toml").write_bytes(config)


def require_empty(con: duckdb.DuckDBPyConnection, label: str, query: str) -> None:
    """Report a sample of offending records when an invariant is violated."""
    examples = con.execute(f"SELECT * FROM ({query}) AS violations LIMIT 5").fetchall()
    if examples:
        raise ValueError(f"{label}. Sample violations: {examples}")


def validate(con: duckdb.DuckDBPyConnection, settings: Settings) -> None:
    """Check cross-table business rules after the typed insertions."""
    con.execute(RESOURCES.joinpath("validate.sql").read_text())
    for rule, query in con.execute(
        "SELECT rule, query FROM validation_rules"
    ).fetchall():
        require_empty(con, rule, query)
    (actual,) = con.execute("SELECT count(*) FROM customers").fetchone()
    if actual != settings.customers:
        raise ValueError(f"Expected {settings.customers} customers, found {actual}")
    # Six standard deviations plus finite sample slack for a Bernoulli draw.
    missing, total = con.execute(
        "SELECT count(*) FILTER (WHERE device IS NULL), count(*) FROM product_events"
    ).fetchone()
    expected = total * settings.missing_rate
    tolerance = 0 if expected == 0 else 6 * expected**0.5 + 2
    if missing > expected + tolerance:
        raise ValueError(
            f"Missing devices: {missing}/{total}, expected about {expected:.1f}"
        )


def build(raw: Path, processed: Path) -> dict[str, int]:
    """Materialize raw inputs and publish validated DuckDB and Parquet outputs."""
    settings = Settings.read((raw / "generation.toml").read_bytes())
    processed.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=processed) as staging:
        stage = Path(staging)
        with duckdb.connect(str(stage / "customer_intelligence.duckdb")) as con:
            settings.bind(con)
            con.execute("CREATE SCHEMA raw")
            con.execute(RESOURCES.joinpath("schema.sql").read_text())
            counts = {}
            for table, keys in TABLES.items():
                try:
                    con.execute(
                        f"CREATE TABLE raw.{table} AS SELECT * FROM read_parquet(?)",
                        [str(raw / f"{table}.parquet")],
                    )
                    if table == "product_events":
                        audit_product_duplicates(con, settings)
                        select = "SELECT DISTINCT *"
                    else:
                        select = "SELECT *"
                    con.execute(
                        f"INSERT INTO {table} BY NAME {select} FROM raw.{table}"
                    )
                except (duckdb.Error, ValueError) as exc:
                    raise ValueError(f"Ingesting {table}: {exc}") from exc
                (counts[table],) = con.execute(
                    f"SELECT count(*) FROM {table}"
                ).fetchone()
                LOGGER.info("%s: %s canonical rows", table, counts[table])
            validate(con, settings)
            con.execute(RESOURCES.joinpath("views.sql").read_text())
            for table, keys in TABLES.items():
                con.execute(
                    f"COPY (SELECT * FROM {table} ORDER BY {keys}) TO ? "
                    "(FORMAT PARQUET, COMPRESSION ZSTD)",
                    [str(stage / f"{table}.parquet")],
                )
        for artifact in stage.iterdir():
            shutil.move(str(artifact), processed / artifact.name)
    return counts


def audit_product_duplicates(
    con: duckdb.DuckDBPyConnection, settings: Settings
) -> None:
    """Log repeated ingestion rows and reject rates outside the configured range."""
    total, unique = con.execute(
        "SELECT count(*), count(DISTINCT event_id) FROM raw.product_events"
    ).fetchone()
    duplicates = total - unique
    expected = unique * settings.duplicate_rate
    tolerance = 0 if expected == 0 else 6 * expected**0.5 + 2
    LOGGER.info("Raw product event repeated identifiers: %s", duplicates)
    if duplicates > expected + tolerance:
        raise ValueError(
            f"Repeated event identifiers: {duplicates}, expected about {expected:.1f}"
        )


def main() -> None:
    """Run one or both stages from the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("generate", "build", "run"))
    parser.add_argument(
        "--config", type=Path, help="Generation TOML, defaults to packaged settings"
    )
    parser.add_argument(
        "--output", type=Path, default=Path("data"), help="Data directory"
    )
    args = parser.parse_args()
    if args.command == "build" and args.config:
        parser.error("build reads the configuration saved with the raw data")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    raw = args.output / "raw"
    try:
        if args.command in {"generate", "run"}:
            config = args.config or RESOURCES.joinpath("default.toml")
            generate(raw, config.read_bytes())
        if args.command in {"build", "run"}:
            build(raw, args.output / "processed")
    except (duckdb.Error, OSError, TypeError, ValueError) as exc:
        parser.exit(1, f"Pipeline failed: {exc}\n")
