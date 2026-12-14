import re
from datetime import datetime
from decimal import Decimal, InvalidOperation


DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y", "%d-%b-%y")


def parse_date(value):
    value = str(value or "").strip()
    if not value:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    return None


def parse_amount(value):
    value = str(value or "").strip()
    if not value:
        return None
    cleaned = re.sub(r"[$,\s]", "", value)
    try:
        amount = Decimal(cleaned)
        return amount if amount >= 0 else None
    except InvalidOperation:
        return None


def clean_email(value):
    email = str(value or "").strip().lower()
    if not email:
        return "", "missing_email"
    if not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9.-]+\.[a-z]{2,}", email):
        return "", "invalid_email"
    return email, None


def clean_phone(value):
    value = str(value or "").strip()
    digits = re.sub(r"\D", "", value)
    if not digits or digits == "12345" or len(digits) < 7:
        return None
    return digits


def normalize_country(value):
    country = str(value or "").strip().lower()
    mapping = {
        "us": "United States",
        "usa": "United States",
        "united states": "United States",
        "in": "India",
        "india": "India",
        "uk": "United Kingdom",
        "united kingdom": "United Kingdom",
        "de": "Germany",
        "germany": "Germany",
        "uae": "United Arab Emirates",
        "united arab emirates": "United Arab Emirates",
    }
    return mapping.get(country)


def normalize_status(value):
    normalized = str(value or "").strip().lower()
    aliases = {
        "new": "New",
        "working": "Working",
        "qualified": "Qualified",
        "converted": "Converted",
        "lost": "Lost",
        "disqualified": "Disqualified",
    }
    return aliases.get(normalized)
