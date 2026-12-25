# Data sources

Every row in TrialGraph keeps its source identifier (NCT id, PMID, EFO/MeSH/ChEMBL/Ensembl id)
and the ingestion run that wrote it. Only ClinicalTrials.gov is used as a trial registry;
PubMed and Open Targets are enrichment sources (literature and biomedical entities).

## ClinicalTrials.gov API v2 — primary trial source
- Endpoint: `https://clinicaltrials.gov/api/v2/studies` (API version 2.0.5 observed 2026-12-25).
- Behaviour verified directly against the live API on 2026-12-25:
  - token pagination via `nextPageToken` → `pageToken`; an invalid token returns HTTP 400;
  - `pageSize` up to 1000; `countTotal=true` returns `totalCount`;
  - `fields=protocolSection,derivedSection,hasResults` projection (drops the large results section);
  - `filter.advanced=AREA[LastUpdatePostDate]RANGE[YYYY-MM-DD,MAX]` for incremental sync;
  - `/api/v2/stats/size`: 617,293 studies, mean record 17,343 bytes;
  - no rate-limit headers are returned. TrialGraph self-limits to 5 requests/s (configurable).
- The terms page (https://clinicaltrials.gov/about-site/terms-conditions) is JavaScript-rendered and
  could not be read by an automated fetch; registry data is published by the U.S. NLM. **Before
  any public redistribution of the data, re-read the terms page in a browser.**
- Privacy: contact names/emails/phones in study records are stripped before storage.
- `derivedSection.miscInfoModule.versionHolder` changes daily for every study; it is excluded
  from the content hash so unchanged studies are not reprocessed.

## PubMed via NCBI E-utilities — literature (not a trial registry)
- From https://www.ncbi.nlm.nih.gov/home/about/policies/ (read 2026-12-25): no more than
  3 requests/second without an API key; send `tool` and `email` parameters; large jobs should
  run off-peak; NLM does not claim copyright on abstracts, but publishers or authors may.
  TrialGraph stores abstracts for indexing and always links to the PubMed record.
- The E-utilities manual (NBK25497) returned a bot check to automated fetches; the 10 req/s
  limit with an API key is the commonly documented figure and is configurable, not assumed.
- Verified against the live service on 2026-12-25: efetch responses carry
  `X-RateLimit-Limit: 3` without a key. TrialGraph POSTs batches of 200 PMIDs at 2.8 req/s (9 with
  a key), so the key is never in a URL or log line.
- What is fetched: only PMIDs that ingested trials cite (`trial_references`). The search
  `NCT…[si]` (Secondary Source ID) was checked and returns the same papers ClinicalTrials.gov
  already lists as `DERIVED` references, so it is not called separately.
- Contact email: the policy asks for `email`; TrialGraph sends only `tool=trialgraph` unless
  `TRIALGRAPH_NCBI_EMAIL` is set by the operator.
- Abstracts are stored in the local database for indexing only and are never committed to the
  repository; test fixtures use synthetic XML.

## Open Targets Platform — targets, diseases, drugs (not a trial registry)
- License (https://platform-docs.opentargets.org/licence, read 2026-12-25): platform data is
  CC0 1.0; per-source licences vary (e.g. ChEMBL CC BY-SA 3.0), so drug mechanism records keep
  their originating source in provenance.
- GraphQL API (https://platform-docs.opentargets.org/data-access/graphql-api) is designed for
  single entities or short lists; systematic/bulk use should use the Parquet datasets
  (`https://ftp.ebi.ac.uk/pub/databases/opentargets/platform/<release>/output/...`).
  TrialGraph uses the GraphQL API only for targeted enrichment of entities that appear in the
  ingested trials. Bulk Parquet files are the planned route for full-scale builds (M9).
- Verified against the live API on 2026-12-25 (API 26.9.0, data release 26.09):
  - `mapIds(queryTerms, entityNames)` maps names to ids ("Keytruda", "MK-3475" →
    CHEMBL3137343) but is search-backed, **not** exact: in the full run "Pembrolizumab" also
    returned nivolumab and toripalimab, "Cisplatin" returned platinum and carboplatin. A small
    first probe had suggested exact matching. That was wrong, and the resolver now verifies
    every candidate against the entity's own names (ADR 0005). It does not accept MeSH ids.
  - Drug `synonyms` and `tradeNames` carry a `source`. 258 of 552 labels in a sample of the
    commonest drugs came from AACT (derived from ClinicalTrials.gov), including wrong ones
    (NIVOLUMAB → "pembrolizumab"). TrialGraph uses only ChEMBL-sourced labels.
  - `mapIds` may miss the main disease and return only a trait: "multiple sclerosis" returned
    just EFO_0803536 "multiple sclerosis symptom measurement". Candidates in the
    `measurement` therapeutic area (EFO_0001444) are excluded.
  - Disease `dbXRefs` include MeSH ids (`MESH:D010190` on MONDO_0021040), which is what makes
    identifier-confirmed disease resolution possible.
  - `drugs(chemblIds)`, `diseases(efoIds)` and `targets(ensemblIds)` accept id lists.
  - `target.associatedDiseases(Bs: [...])` with 3,000 disease ids in one call returned all rows.
  - No rate-limit headers are returned. TrialGraph self-limits to 2 req/s.
- Association scores include a `clinical_precedence` datasource, which is derived in part from
  clinical-trial records. It overlaps with TrialGraph's own source, so per-datasource scores are
  stored with every association and are not presented as independent evidence.
