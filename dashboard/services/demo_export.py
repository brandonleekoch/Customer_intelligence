"""Create the tracked aggregate-only portfolio snapshot from verified local artifacts."""

from argparse import ArgumentParser

from dashboard.services.data import (
    DEMO,
    META,
    ROOT,
    SCHEMAS,
    Source,
    build_history,
    checked_stage,
    stage_csv,
    stage_json,
)

# These contain sampled customer coordinates or encoded inputs. Demo uses aggregate alternatives.
OMITTED = {"cluster_pca", "shap_beeswarm"}


def export() -> None:
    source = Source("full", ROOT / "data", ROOT / "reports")
    historical = build_history(source.database, source.config)
    for stage in SCHEMAS:
        checked_stage(source, historical, stage)
    (DEMO / "history").mkdir(parents=True, exist_ok=True)
    for label, frame in historical.items():
        frame.to_csv(DEMO / "history" / f"{label}.csv", index=False)
    for stage, tables in SCHEMAS.items():
        folder = DEMO / stage
        folder.mkdir(parents=True, exist_ok=True)
        for name in tables:
            if name not in OMITTED:
                stage_csv(source, stage, name).to_csv(
                    folder / f"{name}.csv", index=False
                )
        for name in META[stage]:
            import json

            (folder / f"{name}.json").write_text(
                json.dumps(stage_json(source, stage, name), indent=2) + "\n"
            )


def main() -> None:
    ArgumentParser(description=__doc__).parse_args()
    export()


if __name__ == "__main__":
    main()
