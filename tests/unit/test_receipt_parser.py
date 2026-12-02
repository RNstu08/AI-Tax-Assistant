# tests/unit/test_receipt_parser.py
from decimal import Decimal

from app.receipts.parser import parse_receipt_text


def test_receipt_parser():
    text = "Vendor: DemoShop\nDate: 2024-05-12\n1x Laptop 899,00 €"
    receipt = parse_receipt_text(text)
    assert receipt.vendor == "DemoShop" and len(receipt.items) == 1
    assert receipt.items[0].description == "Laptop"
    assert receipt.items[0].total_eur == Decimal("899.00")
    assert receipt.purchase_date == "2024-05-12"


def test_the_mock_ocr_text_gives_one_item_and_skips_the_total():
    text = "Vendor: Mock Store\nDate: 2025-01-15\n1x Mock Laptop 950,00 €\nTotal 950,00 €"
    receipt = parse_receipt_text(text)
    assert [(i.description, i.total_eur) for i in receipt.items] == [
        ("Mock Laptop", Decimal("950.00"))
    ]
    assert receipt.total_eur == Decimal("950.00")


def test_a_quantity_splits_the_line_total_into_a_unit_price():
    item = parse_receipt_text("2x HDMI Kabel 19,98 €\nSumme 19,98 €").items[0]
    assert (item.quantity, item.unit_price_eur, item.total_eur) == (
        2,
        Decimal("9.99"),
        Decimal("19.98"),
    )


def test_the_column_layout_pairs_descriptions_with_prices():
    text = (
        "MediaShop\nDescription\nUSB-C Monitor\nDesk Lamp\nQty\n1\n1\nUnit price\n€329.99\n€24.50\n"
    )
    receipt = parse_receipt_text(text)
    assert receipt.vendor == "MediaShop"
    assert [(i.description, i.total_eur) for i in receipt.items] == [
        ("USB-C Monitor", Decimal("329.99")),
        ("Desk Lamp", Decimal("24.50")),
    ]


def test_a_receipt_without_items_parses_to_none():
    receipt = parse_receipt_text("Thank you for shopping\nTotal 0,00 €")
    assert receipt.items == [] and receipt.total_eur == Decimal("0")
