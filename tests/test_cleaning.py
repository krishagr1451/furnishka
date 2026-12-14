import pytest

from src.cleaning import (
    clean_email,
    clean_phone,
    normalize_country,
    normalize_status,
    parse_amount,
    parse_date,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-11-16", "2026-11-16"),
        ("16/11/2026", "2026-11-16"),
        ("16-Nov-2026", "2026-11-16"),
    ],
)
def test_mixed_date_formats(raw, expected):
    assert parse_date(raw).isoformat() == expected


def test_currency_formats():
    assert parse_amount("$120,000") == 120000
    assert parse_amount(" 5000 ") == 5000
    assert parse_amount("-10") is None


def test_email_cleaning():
    assert clean_email("  User@Example.COM ") == ("user@example.com", None)
    assert clean_email("a@b")[1] == "invalid_email"
    assert clean_email("")[1] == "missing_email"


def test_phone_and_status_normalization():
    assert clean_phone("(885) 555-6147") == "8855556147"
    assert clean_phone("12345") is None
    assert clean_phone("") is None
    assert normalize_status(" qUaLiFiEd ") == "Qualified"
    assert normalize_status("unknown") is None


@pytest.mark.parametrize(
    ("raw", "normalized"),
    [
        ("US", "United States"),
        ("United States", "United States"),
        ("IN", "India"),
        ("UK", "United Kingdom"),
    ],
)
def test_country_normalization(raw, normalized):
    assert normalize_country(raw) == normalized
