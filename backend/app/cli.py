"""TrialGraph command line: ingestion, embeddings, graph builds and reports.

trialgraph ingest dev [--limit N]      small development dataset
trialgraph ingest full                 scaled corpus profile
trialgraph ingest incremental          records updated since the last successful run
trialgraph ingest resume [--run-id N]  continue a failed/interrupted run
trialgraph graph build                 rebuild the knowledge graph from the entity tables
trialgraph quality-report [--out F]    data-quality report (markdown + JSON)
"""

import json
import logging
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.db import make_engine
from app.core.logging import configure_logging

if TYPE_CHECKING:
    from app.ingestion.ctgov.pipeline import CTGovPipeline

app = typer.Typer(no_args_is_help=True, add_completion=False)
ingest_app = typer.Typer(no_args_is_help=True, help="Ingest ClinicalTrials.gov studies.")
app.add_typer(ingest_app, name="ingest")
log = logging.getLogger("trialgraph.cli")


@app.callback()
def _main(json_logs: Annotated[bool, typer.Option(help="JSON log lines")] = False) -> None:
    configure_logging(get_settings().log_level, json_logs)


def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=make_engine(), expire_on_commit=False)


def _ctgov_pipeline() -> "CTGovPipeline":
    from app.ingestion.ctgov.client import CTGovClient
    from app.ingestion.ctgov.pipeline import CTGovPipeline
    from app.ingestion.http import RetryingClient

    s = get_settings()
    http = RetryingClient(
        s.ctgov_base_url,
        requests_per_second=s.ctgov_requests_per_second,
        max_retries=s.http_max_retries,
        timeout_s=s.http_timeout_s,
    )
    return CTGovPipeline(_session_factory(), CTGovClient(http))


def _refresh_search_stats() -> None:
    from app.core.db import session_scope
    from app.search.lexical import refresh_lexeme_stats

    with session_scope() as s:
        n = refresh_lexeme_stats(s)
    log.info("lexeme_stats_refreshed", extra={"fields": {"lexemes": n}})


def _print_run(run_id: int) -> None:
    _refresh_search_stats()
    from app.models import IngestionRun

    with _session_factory()() as s:
        run = s.get(IngestionRun, run_id)
        assert run is not None
        stats = {k: v for k, v in run.stats.items() if k != "errors"}
        typer.echo(
            json.dumps(
                {
                    "run_id": run.id,
                    "status": run.status,
                    "watermark": run.watermark,
                    "stats": stats,
                    "sample_errors": run.stats.get("errors", [])[:5],
                },
                indent=2,
                default=str,
            )
        )


@ingest_app.command("dev")
def ingest_dev(
    limit: Annotated[int | None, typer.Option(help="cap per topic query")] = None,
) -> None:
    """Topic-focused development dataset (see app/ingestion/ctgov/profiles.py)."""
    _print_run(_ctgov_pipeline().start("dev", limit=limit))


@ingest_app.command("full")
def ingest_full(
    limit: Annotated[int | None, typer.Option(help="stop after N studies")] = None,
) -> None:
    """Scaled corpus profile."""
    _print_run(_ctgov_pipeline().start("full", limit=limit))


@ingest_app.command("incremental")
def ingest_incremental(
    since: Annotated[str | None, typer.Option(help="YYYY-MM-DD; default: last watermark")] = None,
) -> None:
    """Fetch only studies updated since the last successful run's watermark."""
    _print_run(
        _ctgov_pipeline().start("incremental", since=date.fromisoformat(since) if since else None)
    )


@ingest_app.command("resume")
def ingest_resume(run_id: Annotated[int | None, typer.Option()] = None) -> None:
    """Resume the latest failed/interrupted run (or a specific one) from its checkpoint."""
    _print_run(_ctgov_pipeline().resume(run_id))


@app.command("embed")
def embed_cmd(
    model: Annotated[
        str, typer.Option(help="model key (minilm, bge-small, pubmedbert) or name")
    ] = "",
    device: Annotated[str | None, typer.Option(help="cpu | mps | cuda (default: auto)")] = None,
    batch_size: Annotated[int, typer.Option()] = 64,
    rebuild_index: Annotated[
        bool,
        typer.Option(help="drop the model's HNSW index first and rebuild it after (bulk loads)"),
    ] = False,
) -> None:
    """Embed new/changed trial chunks for a model and ensure its HNSW index exists."""
    from app.core.db import session_scope
    from app.embeddings.encoder import get_encoder
    from app.embeddings.pipeline import (
        drop_hnsw_index,
        embed_trials,
        ensure_hnsw_index,
        ensure_model,
    )

    settings = get_settings()
    encoder = get_encoder(
        model or settings.embedding_model, device=device, cache_dir=settings.model_cache_dir
    )
    dropped = False
    if rebuild_index:
        with session_scope() as s:
            dropped = drop_hnsw_index(s, ensure_model(s, encoder.spec))
    with session_scope() as s:
        stats = embed_trials(s, encoder, batch_size=batch_size)
    with session_scope() as s:
        build_s = ensure_hnsw_index(s, stats.model_id, encoder.spec.dimension)
    typer.echo(
        json.dumps(
            {
                **stats.__dict__,
                "chunks_per_second": stats.chunks_per_second,
                "hnsw_build_s": round(build_s, 2),
                "index_dropped_first": dropped,
            },
            indent=2,
        )
    )


enrich_app = typer.Typer(no_args_is_help=True, help="Enrich trials from PubMed and Open Targets.")
app.add_typer(enrich_app, name="enrich")


def _print_enrich_run(run_id: int) -> None:
    from app.models import IngestionRun

    with _session_factory()() as s:
        run = s.get(IngestionRun, run_id)
        assert run is not None
        typer.echo(
            json.dumps(
                {"run_id": run.id, "status": run.status, "stats": run.stats}, indent=2, default=str
            )
        )


@enrich_app.command("publications")
def enrich_publications_cmd(
    refresh: Annotated[bool, typer.Option(help="re-fetch PMIDs already stored")] = False,
    limit: Annotated[int | None, typer.Option(help="fetch at most N PMIDs")] = None,
) -> None:
    """Fetch PubMed records for PMIDs cited by ingested trials (NCBI E-utilities)."""
    from app.enrichment.pubmed import enrich_publications, make_pubmed_client

    client = make_pubmed_client()
    with _session_factory()() as s:
        run = enrich_publications(s, client, refresh=refresh, limit=limit)
        run_id = run.id
    _print_enrich_run(run_id)


@enrich_app.command("entities")
def enrich_entities_cmd() -> None:
    """Resolve trial conditions, interventions and gene mentions against Open Targets."""
    from app.enrichment.opentargets import make_opentargets_client
    from app.enrichment.pipeline import run_enrichment

    client = make_opentargets_client()
    with _session_factory()() as s:
        run = run_enrichment(s, client)
        run_id = run.id
    _print_enrich_run(run_id)


graph_app = typer.Typer(no_args_is_help=True, help="Knowledge graph (derived read model).")
app.add_typer(graph_app, name="graph")


@graph_app.command("build")
def graph_build_cmd() -> None:
    """Rebuild graph_nodes / graph_edges from trials, entities, links and relations."""
    from app.graph.build import analyze_graph, build_graph, record_failed_build

    factory = _session_factory()
    try:
        with factory() as s:
            result = build_graph(s)
    except Exception as exc:
        with factory() as s:
            record_failed_build(s, exc)
        raise
    with factory() as s:
        analyze_graph(s)
    typer.echo(json.dumps({"build_id": result.build_id, **result.as_dict()}, indent=2))


index_app = typer.Typer(no_args_is_help=True, help="Search index maintenance.")
app.add_typer(index_app, name="index")


@index_app.command("refresh-stats")
def index_refresh_stats() -> None:
    """Recompute lexeme document frequencies used for IDF ranking."""
    _refresh_search_stats()
    typer.echo("ok")


@app.command("quality-report")
def quality_report_cmd(
    out: Annotated[Path | None, typer.Option(help="write markdown here (JSON alongside)")] = None,
) -> None:
    """Data-quality checks over the normalized tables."""
    from app.ingestion.quality import quality_report, render_markdown

    with _session_factory()() as s:
        report = quality_report(s)
    md = render_markdown(report)
    if out:
        out.write_text(md)
        out.with_suffix(".json").write_text(json.dumps(report, indent=2, default=str))
        typer.echo(f"wrote {out} and {out.with_suffix('.json')}")
    else:
        typer.echo(md)


if __name__ == "__main__":
    app()


TS_TYPES_PATH = Path(__file__).resolve().parents[2] / "frontend" / "src" / "api" / "schema.ts"


@app.command("api-types")
def api_types_cmd(
    out: Annotated[Path, typer.Option(help="TypeScript file to write")] = TS_TYPES_PATH,
) -> None:
    """Write the API response schemas as TypeScript interfaces for the frontend."""
    from app.api.typescript import render_typescript
    from app.main import app as fastapi_app

    out.write_text(render_typescript(fastapi_app.openapi()))
    typer.echo(str(out))
