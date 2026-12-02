"""Turns OCR text from a receipt into line items with Decimal amounts.

Two layouts are understood:
- a column layout, where OCR reads a "Description" block and a "Unit price" block one after the
  other, and the n-th description belongs to the n-th price;
- one item per line, e.g. "1x Laptop 899,00 €" or "Monitor 450.50".
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from decimal import Decimal

from tools.money import D, quantize_eur

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParsedItem:
    description: str
    quantity: int
    unit_price_eur: Decimal
    total_eur: Decimal


@dataclass(frozen=True)
class ParsedReceipt:
    vendor: str | None
    purchase_date: str | None
    items: list[ParsedItem]
    total_eur: Decimal | None


# Lines with these words are headers, totals or addresses, never items.
_EXCLUSION_KEYWORDS = [
    "subtotal",
    "total",
    "vat",
    "invoice",
    "date",
    "qty",
    "thank",
    "id:",
    "vendor",
    "rechnung",
    "steuer",
    "summe",
    "gmbh",
    "straße",
]
_DATE_PATTERN = re.compile(r"(\d{4}-\d{2}-\d{2})")
_VENDOR_PATTERN = re.compile(r"^\s*(?:vendor|händler|verkäufer)\s*:\s*(.+)$", re.IGNORECASE | re.M)
# "1x Laptop 899,00 €", "2 × Cable 9.98", "Monitor €450.50": an optional quantity, a description
# with at least one letter, and an amount at the end of the line (the line total).
_ITEM_LINE = re.compile(
    r"^(?:(?P<qty>\d+)\s*[x×]\s+)?(?P<desc>.*?[^\W\d_].*?)\s+€?\s*(?P<price>\d[\d.,]*)\s*(?:€|eur)?$",
    re.IGNORECASE,
)


def euro_str_to_decimal(val: str) -> Decimal:
    """'1.234,56 €' or '1234.56' -> Decimal('1234.56')."""
    val = val.replace("€", "").replace(" ", "").strip()
    if "," in val and "." in val:
        val = val.replace(".", "").replace(",", ".")
    elif "," in val:
        val = val.replace(",", ".")
    return D(val)


def _looks_like_item(desc: str) -> bool:
    return len(desc) >= 3 and not any(word in desc.lower() for word in _EXCLUSION_KEYWORDS)


def _column_layout_items(lines: list[str]) -> list[ParsedItem]:
    descriptions: list[str] = []
    capture = False
    for line in (raw.strip() for raw in lines):
        if line.lower() == "description":
            capture = True
        elif line.lower() == "qty":
            break
        elif capture and line:
            descriptions.append(line)

    prices: list[Decimal] = []
    capture = False
    for line in (raw.strip() for raw in lines):
        if line.lower() == "unit price":
            capture = True
        elif capture and line.startswith("€"):
            prices.append(euro_str_to_decimal(line))
        elif capture and line:
            break

    return [
        ParsedItem(description=desc, quantity=1, unit_price_eur=price, total_eur=price)
        for desc, price in zip(descriptions, prices, strict=False)
        if _looks_like_item(desc)
    ]


def _line_items(lines: list[str]) -> list[ParsedItem]:
    items: list[ParsedItem] = []
    for line in (raw.strip() for raw in lines):
        match = _ITEM_LINE.match(line)
        if not match or not _looks_like_item(match.group("desc")):
            continue
        try:
            total = euro_str_to_decimal(match.group("price"))
        except ArithmeticError:  # decimal.InvalidOperation: not a number after all
            log.debug("skipped receipt line %r: no valid amount", line)
            continue
        quantity = int(match.group("qty") or 1)
        if quantity < 1:
            continue
        items.append(
            ParsedItem(
                description=match.group("desc").strip(),
                quantity=quantity,
                unit_price_eur=quantize_eur(total / quantity),
                total_eur=total,
            )
        )
    return items


def parse_receipt_text(text: str) -> ParsedReceipt:
    lines = text.splitlines()
    items = _column_layout_items(lines) or _line_items(lines)
    log.debug("parsed %d item(s) from %d OCR line(s)", len(items), len(lines))

    vendor_match = _VENDOR_PATTERN.search(text)
    first_line = next((line.strip() for line in lines if line.strip()), None)
    date_match = _DATE_PATTERN.search(text)
    return ParsedReceipt(
        vendor=vendor_match.group(1).strip() if vendor_match else first_line,
        purchase_date=date_match.group(1) if date_match else None,
        items=items,
        total_eur=sum((item.total_eur for item in items), D(0)),
    )
