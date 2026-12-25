"""baseline: extensions, data sources, ingestion runs

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SOURCES = [
    (
        "ctgov",
        "ClinicalTrials.gov",
        "https://clinicaltrials.gov/data-api/api",
        "U.S. National Library of Medicine; public domain registry data. See https://clinicaltrials.gov/about-site/terms-conditions",
        "Clinical trial registry (primary trial source).",
    ),
    (
        "pubmed",
        "PubMed (NCBI E-utilities)",
        "https://www.ncbi.nlm.nih.gov/books/NBK25501/",
        "NLM citation data; abstracts may be copyrighted by publishers. See https://www.ncbi.nlm.nih.gov/home/about/policies/",
        "Biomedical literature (publications referenced by or linked to trials). Not a trial registry.",
    ),
    (
        "opentargets",
        "Open Targets Platform",
        "https://platform.opentargets.org",
        "CC0 1.0 (Open Targets Platform data). See https://platform-docs.opentargets.org/licence",
        "Target, disease and drug entities; target-disease associations; drug mechanisms of action. Not a trial registry.",
    ),
    (
        "mesh",
        "Medical Subject Headings (MeSH)",
        "https://www.nlm.nih.gov/mesh/",
        "NLM MeSH; free to use. See https://www.nlm.nih.gov/databases/download/terms_and_conditions_mesh.html",
        "Controlled vocabulary identifiers attached to trials by ClinicalTrials.gov and to articles by PubMed.",
    ),
]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "data_sources",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("key", sa.String(40), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("license", sa.Text, nullable=False),
        sa.Column("description", sa.Text),
        sa.UniqueConstraint("key", name="uq_data_sources_key"),
    )
    op.create_table(
        "ingestion_runs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "source_id",
            sa.Integer,
            sa.ForeignKey("data_sources.id", name="fk_ingestion_runs_source_id_data_sources"),
            nullable=False,
        ),
        sa.Column("mode", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("params", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("checkpoint", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("stats", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("watermark", sa.String(40)),
        sa.Column("error", sa.Text),
    )
    op.create_index("ix_ingestion_runs_source_id", "ingestion_runs", ["source_id"])
    op.create_index("ix_ingestion_runs_status", "ingestion_runs", ["status"])

    table = sa.table(
        "data_sources",
        sa.column("key"),
        sa.column("name"),
        sa.column("url"),
        sa.column("license"),
        sa.column("description"),
    )
    op.bulk_insert(
        table,
        [
            dict(zip(["key", "name", "url", "license", "description"], s, strict=True))
            for s in SOURCES
        ],
    )


def downgrade() -> None:
    op.drop_table("ingestion_runs")
    op.drop_table("data_sources")
