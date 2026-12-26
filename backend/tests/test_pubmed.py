"""PubMed parsing and enrichment, offline.

The XML below is synthetic: it mirrors the efetch PubmedArticleSet structure observed on
2026-12-25 (structured abstracts, inline markup, MedlineDate, DataBankList) without copying
any real abstract text, which may be under publisher copyright.
"""

from urllib.parse import parse_qs

import httpx
import pytest
from defusedxml import EntitiesForbidden
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.enrichment.pubmed import PubMedClient, enrich_publications, parse_efetch
from app.ingestion.ctgov.loader import load_page
from app.ingestion.http import RetryingClient, SourceHTTPError
from app.models import IngestionRun, Publication
from tests.factories import study


def article(
    pmid: int,
    *,
    title: str = "A <i>synthetic</i> trial report",
    year: str = "2021",
    medline_date: str | None = None,
    nct: str | None = None,
) -> str:
    date = (
        f"<MedlineDate>{medline_date}</MedlineDate>"
        if medline_date
        else f"<Year>{year}</Year><Month>Mar</Month><Day>7</Day>"
    )
    databank = (
        (
            f"<DataBankList><DataBank><DataBankName>ClinicalTrials.gov</DataBankName>"
            f"<AccessionNumberList><AccessionNumber>{nct}</AccessionNumber>"
            f"</AccessionNumberList></DataBank></DataBankList>"
        )
        if nct
        else ""
    )
    return f"""
<PubmedArticle>
  <MedlineCitation Status="MEDLINE" Owner="NLM">
    <PMID Version="1">{pmid}</PMID>
    <Article PubModel="Print">
      <Journal><JournalIssue><PubDate>{date}</PubDate></JournalIssue>
        <Title>Journal of Synthetic Results</Title></Journal>
      <ArticleTitle>{title}</ArticleTitle>
      <ELocationID EIdType="doi" ValidYN="Y">10.0000/eloc.{pmid}</ELocationID>
      <Abstract>
        <AbstractText Label="BACKGROUND">Background sentence with x<sup>2</sup>.</AbstractText>
        <AbstractText Label="RESULTS">Results   sentence.</AbstractText>
      </Abstract>
      <PublicationTypeList><PublicationType UI="D017427">Clinical Trial, Phase II</PublicationType>
      </PublicationTypeList>
      {databank}
    </Article>
    <MeshHeadingList>
      <MeshHeading>
        <DescriptorName UI="D010190" MajorTopicYN="N">Pancreatic Neoplasms</DescriptorName>
        <QualifierName UI="Q000188" MajorTopicYN="Y">drug therapy</QualifierName></MeshHeading>
      <MeshHeading>
        <DescriptorName UI="D006801" MajorTopicYN="N">Humans</DescriptorName></MeshHeading>
    </MeshHeadingList>
  </MedlineCitation>
  <PubmedData><ArticleIdList>
    <ArticleId IdType="pubmed">{pmid}</ArticleId>
    <ArticleId IdType="doi">10.0000/synthetic.{pmid}</ArticleId>
    <ArticleId IdType="pmc">PMC{pmid}</ArticleId>
  </ArticleIdList></PubmedData>
</PubmedArticle>"""


def articleset(*arts: str) -> bytes:
    return f"<?xml version='1.0'?><PubmedArticleSet>{''.join(arts)}</PubmedArticleSet>".encode()


def test_parse_article_fields() -> None:
    [r] = parse_efetch(articleset(article(111, nct="NCT00000001")))
    assert r["pmid"] == 111
    assert r["title"] == "A synthetic trial report"  # inline markup flattened
    assert r["abstract"] == "BACKGROUND: Background sentence with x2.\nRESULTS: Results sentence."
    assert r["doi"] == "10.0000/synthetic.111"  # ArticleIdList preferred over ELocationID
    assert r["pmcid"] == "PMC111"
    assert (r["pub_year"], r["pub_date"].isoformat()) == (2021, "2021-03-07")
    assert r["publication_types"] == ["Clinical Trial, Phase II"]
    assert r["mesh_headings"][0] == {"ui": "D010190", "name": "Pancreatic Neoplasms", "major": True}
    assert r["mesh_headings"][1]["major"] is False
    assert r["databank_nct_ids"] == ["NCT00000001"]
    assert len(r["content_hash"]) == 64


def test_parse_medline_date_and_missing_title() -> None:
    [r] = parse_efetch(articleset(article(5, medline_date="2005 Nov-Dec"), article(6, title="")))
    assert (r["pmid"], r["pub_year"], r["pub_date"].isoformat()) == (5, 2005, "2005-01-01")


def test_parser_rejects_entity_expansion() -> None:
    bomb = (
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]>'
        b"<PubmedArticleSet>&b;</PubmedArticleSet>"
    )
    with pytest.raises(EntitiesForbidden):
        parse_efetch(bomb)


class FakeEutils:
    def __init__(self, missing: set[int] | None = None):
        self.missing = missing or set()
        self.calls: list[dict[str, list[str]]] = []
        self.urls: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        form = parse_qs(request.content.decode())
        self.calls.append(form)
        self.urls.append(str(request.url))
        ids = [int(i) for i in form["id"][0].split(",")]
        arts = [article(i) for i in ids if i not in self.missing]
        return httpx.Response(200, content=articleset(*arts), headers={"content-type": "text/xml"})


def with_refs(nct: str, pmids: list[int]) -> dict:
    s = study(nct, f"Trial {nct}", conditions=["Pancreatic Cancer"])
    s["protocolSection"]["referencesModule"] = {
        "references": [{"pmid": str(p), "type": "RESULT", "citation": f"Ref {p}"} for p in pmids]
    }
    return s


@pytest.fixture
def fake(db: Session) -> FakeEutils:
    load_page(
        db,
        [with_refs("NCT00000001", [101, 102, 103]), with_refs("NCT00000002", [103])],
        run_id=None,
        source_version=None,
    )
    return FakeEutils(missing={103})


def make_client(
    fake: FakeEutils,
    monkeypatch: pytest.MonkeyPatch,
    *,
    key: str | None = None,
    email: str | None = None,
) -> PubMedClient:
    s = get_settings()
    monkeypatch.setattr(s, "ncbi_api_key", SecretStr(key) if key else None)
    monkeypatch.setattr(s, "ncbi_email", email)
    http = RetryingClient(
        requests_per_second=1000, transport=httpx.MockTransport(fake.handler), sleep=lambda _: None
    )
    return PubMedClient(http, s)


@pytest.mark.db
def test_enrich_publications_is_idempotent_and_reports_missing(
    db: Session, fake: FakeEutils, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = make_client(fake, monkeypatch)
    run = enrich_publications(db, client)
    assert run.status == "succeeded"
    assert run.stats["requested"] == 3
    assert run.stats["inserted"] == 2
    assert run.stats["missing"] == [103]
    assert db.scalar(select(func.count()).select_from(Publication)) == 2
    # second run only asks for what is still missing
    run2 = enrich_publications(db, client)
    assert run2.stats["requested"] == 1
    assert run2.stats["inserted"] == 0
    # refresh re-fetches everything; nothing changed, so nothing is rewritten
    run3 = enrich_publications(db, client, refresh=True)
    assert run3.stats["unchanged"] == 2
    assert run3.stats["updated"] == 0
    assert db.get(IngestionRun, run3.id).checkpoint["batches"] == 1


@pytest.mark.db
def test_api_key_is_posted_not_in_url_and_email_only_if_configured(
    db: Session, fake: FakeEutils, monkeypatch: pytest.MonkeyPatch
) -> None:
    enrich_publications(db, make_client(fake, monkeypatch, key="secret-key"))
    assert fake.calls[0]["api_key"] == ["secret-key"]
    assert "email" not in fake.calls[0]
    assert fake.calls[0]["tool"] == ["trialgraph"]
    assert all("secret-key" not in u for u in fake.urls)
    enrich_publications(db, make_client(fake, monkeypatch, email="ops@example.org"), refresh=True)
    assert fake.calls[-1]["email"] == ["ops@example.org"]


@pytest.mark.db
def test_failed_run_keeps_the_error_body_and_resumes(
    db: Session, fake: FakeEutils, monkeypatch: pytest.MonkeyPatch
) -> None:
    ok = fake.handler
    fake.handler = lambda request: httpx.Response(400, text='{"error":"bad id list"}')  # type: ignore[method-assign]
    with pytest.raises(SourceHTTPError):
        enrich_publications(db, make_client(fake, monkeypatch))
    failed = db.scalars(select(IngestionRun).order_by(IngestionRun.id.desc())).first()
    assert failed.status == "failed"
    assert 'body: {"error":"bad id list"}' in failed.error
    fake.handler = ok  # type: ignore[method-assign]
    assert enrich_publications(db, make_client(fake, monkeypatch)).stats["inserted"] == 2
