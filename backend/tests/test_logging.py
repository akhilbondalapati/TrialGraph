from app.core.logging import redact_url


def test_redact_url_hides_api_keys_and_email() -> None:
    url = "https://eutils.ncbi.nlm.nih.gov/efetch.fcgi?db=pubmed&api_key=SECRET&email=a@b.c"
    out = redact_url(url)
    assert "SECRET" not in out
    assert "a%40b.c" not in out
    assert "a@b.c" not in out
    assert "db=pubmed" in out
