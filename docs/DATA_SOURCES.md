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

## Open Targets Platform — targets, diseases, drugs (not a trial registry)
- License (https://platform-docs.opentargets.org/licence, read 2026-12-25): platform data is
  CC0 1.0; per-source licences vary (e.g. ChEMBL CC BY-SA 3.0), so drug mechanism records keep
  their originating source in provenance.
- GraphQL API (https://platform-docs.opentargets.org/data-access/graphql-api) is designed for
  single entities or short lists; systematic/bulk use should use the Parquet datasets
  (`https://ftp.ebi.ac.uk/pub/databases/opentargets/platform/<release>/output/...`).
  TrialGraph uses the GraphQL API only for targeted enrichment of entities that appear in the
  ingested trials, and the bulk files for full-scale builds.
