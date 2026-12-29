"""ReportLab PDF invoice generator for GreenLeaf Grocers bills.

Note on currency symbol:
ReportLab's built-in Helvetica font does not contain the Unicode '₹' glyph
(it renders as a black box). Using 'Rs. ' guarantees crisp rendering on
every PDF viewer without needing external TTF font downloads.
"""

import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.utils.money import format_inr

BRAND_GREEN = colors.HexColor("#1B5E20")
LIGHT_GREEN = colors.HexColor("#E8F5E9")
BORDER_GRAY = colors.HexColor("#CBD5E1")
MUTED_TEXT = colors.HexColor("#475569")


def generate_bill_pdf(sale, store_config: dict) -> bytes:
    """Build a polished A4 PDF tax/retail invoice for a Sale object and return raw bytes."""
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
        fontSize=19,
        textColor=BRAND_GREEN,
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "StoreSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        textColor=MUTED_TEXT,
        leading=12,
    )
    meta_label_style = ParagraphStyle(
        "MetaLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        textColor=colors.HexColor("#1E293B"),
    )
    footer_style = ParagraphStyle(
        "FooterText",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        textColor=MUTED_TEXT,
        alignment=1,  # Center
    )

    elements = []

    # Header section
    header_data = [
        [
            Paragraph(store_config.get("STORE_NAME", "GreenLeaf Grocers"), title_style),
            Paragraph("<b>TAX INVOICE</b>", ParagraphStyle(
                "InvoiceTag",
                fontName="Helvetica-Bold",
                fontSize=13,
                textColor=BRAND_GREEN,
                alignment=2,
            )),
        ],
        [
            Paragraph(
                f"{store_config.get('STORE_ADDRESS', '')}<br/>"
                f"Phone: {store_config.get('STORE_PHONE', '')} | "
                f"Email: {store_config.get('STORE_EMAIL', '')}<br/>"
                f"GSTIN: {store_config.get('STORE_GST', '')}",
                subtitle_style,
            ),
            Paragraph(
                f"<b>Invoice No:</b> {sale.invoice_number}<br/>"
                f"<b>Date:</b> {sale.sale_date.strftime('%d %b %Y')}<br/>"
                f"<b>Time:</b> {sale.sale_time.strftime('%I:%M %p')}<br/>"
                f"<b>Cashier:</b> {sale.cashier.username}",
                ParagraphStyle(
                    "InvoiceMeta",
                    fontName="Helvetica",
                    fontSize=9,
                    leading=13,
                    alignment=2,
                    textColor=colors.HexColor("#1E293B"),
                ),
            ),
        ],
    ]
    header_table = Table(header_data, colWidths=[105 * mm, 69 * mm])
    header_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 2),
    ]))
    elements.append(header_table)
    elements.append(Spacer(1, 5 * mm))
    elements.append(HRFlowable(width="100%", thickness=1.5, color=BRAND_GREEN))
    elements.append(Spacer(1, 5 * mm))

    # Items table
    table_data = [["#", "Product", "Category", "Qty", "Unit Price", "Amount"]]
    for idx, item in enumerate(sale.items, start=1):
        product_name = item.product.name if item.product else f"Product #{item.product_id}"
        category = item.product.category if item.product else "-"
        table_data.append([
            str(idx),
            Paragraph(product_name, meta_label_style),
            category,
            str(item.quantity),
            format_inr(item.price, symbol="Rs. "),
            format_inr(item.line_total, symbol="Rs. "),
        ])

    items_table = Table(
        table_data,
        colWidths=[10 * mm, 62 * mm, 36 * mm, 16 * mm, 24 * mm, 26 * mm],
        repeatRows=1,
    )
    items_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND_GREEN),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9.5),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("ALIGN", (3, 0), (5, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_GREEN]),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER_GRAY),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(items_table)
    elements.append(Spacer(1, 6 * mm))

    # Totals summary aligned right
    totals_data = [
        ["Total Items", str(sale.total_items)],
        ["Subtotal", format_inr(sale.subtotal, symbol="Rs. ")],
        ["Discount", f"- {format_inr(sale.discount, symbol='Rs. ')}"],
        ["Grand Total", format_inr(sale.total_amount, symbol="Rs. ")],
    ]
    totals_table = Table(totals_data, colWidths=[38 * mm, 36 * mm], hAlign="RIGHT")
    totals_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 2), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, 2), 9.5),
        ("FONTNAME", (0, 3), (-1, 3), "Helvetica-Bold"),
        ("FONTSIZE", (0, 3), (-1, 3), 11),
        ("BACKGROUND", (0, 3), (-1, 3), LIGHT_GREEN),
        ("TEXTCOLOR", (0, 3), (-1, 3), BRAND_GREEN),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, 3), (-1, 3), 1.2, BRAND_GREEN),
        ("LINEBELOW", (0, 3), (-1, 3), 1.2, BRAND_GREEN),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(totals_table)
    elements.append(Spacer(1, 14 * mm))
    elements.append(HRFlowable(width="100%", thickness=0.6, color=BORDER_GRAY))
    elements.append(Spacer(1, 4 * mm))
    elements.append(Paragraph(
        "Thank you for shopping fresh with GreenLeaf Grocers!<br/>"
        "This is a computer-generated invoice and does not require a physical signature.",
        footer_style,
    ))

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()
