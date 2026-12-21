"""PDF invoice generation service using ReportLab."""

import io
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BRAND_PRIMARY = colors.HexColor("#166534")
BRAND_SECONDARY = colors.HexColor("#16A34A")
BRAND_MINT = colors.HexColor("#DCFCE7")
TEXT_DARK = colors.HexColor("#1E293B")
TEXT_MUTED = colors.HexColor("#64748B")
BORDER_COLOR = colors.HexColor("#E2E8F0")
BG_LIGHT = colors.HexColor("#F8FAFC")


def _fmt_rs(value) -> str:
    amount = Decimal(str(value)).quantize(Decimal("0.01"))
    return f"Rs. {amount:,.2f}"


def generate_invoice_pdf(sale, store_config: dict) -> io.BytesIO:
    """Generate a clean, branded PDF tax invoice for a Sale record."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"Invoice {sale.invoice_number}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "StoreTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=20,
        textColor=BRAND_PRIMARY,
        spaceAfter=2,
    )
    muted_style = ParagraphStyle(
        "Muted",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        textColor=TEXT_MUTED,
        leading=13,
    )
    label_style = ParagraphStyle(
        "Label",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        textColor=TEXT_DARK,
        leading=13,
    )
    invoice_heading = ParagraphStyle(
        "InvHeading",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=15,
        textColor=TEXT_DARK,
        alignment=2,
    )

    elements = []

    # Header band
    header_data = [
        [
            [
                Paragraph(store_config.get("APP_NAME", "GreenLeaf Grocers"), title_style),
                Paragraph(
                    f"{store_config.get('STORE_ADDRESS', '')}<br/>"
                    f"Phone: {store_config.get('STORE_PHONE', '')} | Email: {store_config.get('STORE_EMAIL', '')}<br/>"
                    f"GSTIN: {store_config.get('STORE_GSTIN', '')}",
                    muted_style,
                ),
            ],
            [
                Paragraph("TAX INVOICE", invoice_heading),
                Paragraph(
                    f"<para align='right'>"
                    f"<b>Invoice #:</b> {sale.invoice_number}<br/>"
                    f"<b>Date:</b> {sale.sale_date.strftime('%d %b %Y')}<br/>"
                    f"<b>Time:</b> {sale.sale_time.strftime('%I:%M %p')}<br/>"
                    f"<b>Cashier:</b> {sale.cashier.display_name if sale.cashier else 'Staff'}"
                    f"</para>",
                    muted_style,
                ),
            ],
        ]
    ]
    header_table = Table(header_data, colWidths=[105 * mm, 69 * mm])
    header_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, 0), 2, BRAND_PRIMARY),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 10),
            ]
        )
    )
    elements.append(header_table)
    elements.append(Spacer(1, 12))

    # Items table
    rows = [["#", "Item Description", "Category", "Qty", "Unit Price", "Amount"]]
    for idx, item in enumerate(sale.items, start=1):
        prod_name = item.product.name if item.product else f"Product #{item.product_id}"
        category = item.product.category if item.product else "-"
        rows.append(
            [
                str(idx),
                Paragraph(prod_name, label_style),
                category,
                str(item.quantity),
                _fmt_rs(item.price),
                _fmt_rs(item.item_total),
            ]
        )

    item_table = Table(
        rows,
        colWidths=[10 * mm, 70 * mm, 28 * mm, 14 * mm, 26 * mm, 26 * mm],
        repeatRows=1,
    )
    item_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BRAND_PRIMARY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
                ("TOPPADDING", (0, 0), (-1, 0), 8),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 1), (-1, -1), 9),
                ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_DARK),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER_COLOR),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("ALIGN", (3, 0), (3, -1), "CENTER"),
                ("ALIGN", (4, 0), (5, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 1), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 1), (-1, -1), 6),
            ]
        )
    )
    elements.append(item_table)
    elements.append(Spacer(1, 14))

    # Totals summary
    totals_data = [
        ["", "Subtotal:", _fmt_rs(sale.subtotal)],
        ["", "Discount:", f"- {_fmt_rs(sale.discount)}"],
        ["", "Grand Total:", _fmt_rs(sale.total_amount)],
    ]
    totals_table = Table(totals_data, colWidths=[106 * mm, 34 * mm, 34 * mm])
    totals_table.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("ALIGN", (2, 0), (2, -1), "RIGHT"),
                ("FONTNAME", (1, 0), (-1, 1), "Helvetica"),
                ("FONTSIZE", (1, 0), (-1, 1), 10),
                ("TEXTCOLOR", (1, 0), (-1, 1), TEXT_DARK),
                ("BACKGROUND", (1, 2), (2, 2), BRAND_MINT),
                ("TEXTCOLOR", (1, 2), (2, 2), BRAND_PRIMARY),
                ("FONTNAME", (1, 2), (2, 2), "Helvetica-Bold"),
                ("FONTSIZE", (1, 2), (2, 2), 11),
                ("TOPPADDING", (1, 2), (2, 2), 8),
                ("BOTTOMPADDING", (1, 2), (2, 2), 8),
                ("LINEABOVE", (1, 2), (2, 2), 1.2, BRAND_SECONDARY),
                ("LINEBELOW", (1, 2), (2, 2), 1.2, BRAND_SECONDARY),
                ("TOPPADDING", (0, 0), (-1, 1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, 1), 4),
            ]
        )
    )
    elements.append(totals_table)
    elements.append(Spacer(1, 20))

    # Footer note
    footer_note = ParagraphStyle(
        "FooterNote",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        textColor=TEXT_MUTED,
        alignment=1,
        leading=12,
    )
    elements.append(
        Paragraph(
            f"Total Items: <b>{sale.item_count}</b> | Payment Mode: Store Checkout<br/>"
            "Thank you for shopping fresh at <b>GreenLeaf Grocers</b>! "
            "Please retain this invoice for returns within 24 hours on perishables.",
            footer_note,
        )
    )

    doc.build(elements)
    buffer.seek(0)
    return buffer
