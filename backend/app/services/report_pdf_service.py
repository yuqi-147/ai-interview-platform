"""面试报告 PDF 生成服务。"""
# ruff: noqa: E501

from collections.abc import Iterable
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.schemas.report_share import SharedReportResponse

FONT = "STSong-Light"
pdfmetrics.registerFont(UnicodeCIDFont(FONT))


def _safe(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _list_block(title: str, items: Iterable[str] | None, styles: dict[str, ParagraphStyle]):
    rows = [Paragraph(title, styles["section"])]
    for index, item in enumerate(items or [], 1):
        rows.append(Paragraph(f"{index}. {_safe(item)}", styles["body"]))
    return rows


def build_report_pdf(data: SharedReportResponse, *, shared: bool) -> bytes:
    stream = BytesIO()
    document = SimpleDocTemplate(
        stream,
        pagesize=A4,
        leftMargin=22 * mm,
        rightMargin=22 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title="面试罗盘 - 面试报告",
        author="面试罗盘 Interview Compass",
    )
    base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle("CnTitle", parent=base["Title"], fontName=FONT, fontSize=23, leading=31, textColor=colors.HexColor("#17345F"), alignment=TA_CENTER, spaceAfter=8),
        "subtitle": ParagraphStyle("CnSubtitle", parent=base["BodyText"], fontName=FONT, fontSize=10, leading=17, textColor=colors.HexColor("#66758A"), alignment=TA_CENTER, spaceAfter=18),
        "section": ParagraphStyle("CnSection", parent=base["Heading2"], fontName=FONT, fontSize=14, leading=20, textColor=colors.HexColor("#245EA9"), spaceBefore=13, spaceAfter=8),
        "body": ParagraphStyle("CnBody", parent=base["BodyText"], fontName=FONT, fontSize=10.5, leading=18, textColor=colors.HexColor("#33465F"), spaceAfter=5),
        "small": ParagraphStyle("CnSmall", parent=base["BodyText"], fontName=FONT, fontSize=8.5, leading=14, textColor=colors.HexColor("#7B8999")),
        "score": ParagraphStyle("CnScore", parent=base["Title"], fontName=FONT, fontSize=28, leading=32, textColor=colors.white, alignment=TA_CENTER),
    }

    story = [
        Paragraph("面试能力评估报告", styles["title"]),
        Paragraph("INTERVIEW COMPASS · 面试罗盘", styles["subtitle"]),
    ]
    score_card = Table(
        [[Paragraph(str(data.overall_score), styles["score"]), Paragraph(f"岗位：{_safe(data.target_role)}<br/>难度：{_safe(data.difficulty)}<br/>有效用时：{data.elapsed_seconds // 60} 分 {data.elapsed_seconds % 60} 秒", styles["body"])]],
        colWidths=[42 * mm, 110 * mm],
    )
    score_card.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#2868BE")),
        ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#EEF5FF")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#BCD2EF")),
        ("LEFTPADDING", (1, 0), (1, 0), 13),
        ("TOPPADDING", (0, 0), (-1, -1), 14),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
    ]))
    story.extend([score_card, Spacer(1, 10), Paragraph("综合评价", styles["section"]), Paragraph(_safe(data.summary), styles["body"])])

    if data.competency_scores is not None:
        story.append(Paragraph("能力维度", styles["section"]))
        rows = [[Paragraph("能力项", styles["small"]), Paragraph("得分", styles["small"]), Paragraph("表现", styles["small"])]]
        for item in data.competency_scores:
            filled = max(0, min(10, round(item.score / 10)))
            bar = "●" * filled + "○" * (10 - filled)
            rows.append([Paragraph(_safe(item.competency), styles["body"]), Paragraph(str(item.score), styles["body"]), Paragraph(bar, styles["body"])])
        table = Table(rows, colWidths=[52 * mm, 22 * mm, 78 * mm], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E9F1FC")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D9E4F1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]))
        story.append(table)

    story.extend(_list_block("表现优势", data.strengths, styles) if data.strengths is not None else [])
    story.extend(_list_block("下一步建议", data.improvement_plan, styles) if data.improvement_plan is not None else [])
    story.extend([
        Spacer(1, 14),
        Paragraph("隐私说明", styles["section"]),
        Paragraph("本报告不包含简历原文和逐题回答。" + ("该文件来自限时分享链接，请勿继续传播。" if shared else "该文件由报告所有者主动导出。"), styles["small"]),
    ])

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(FONT, 8)
        canvas.setFillColor(colors.HexColor("#8B97A7"))
        canvas.drawString(22 * mm, 10 * mm, f"生成时间 {data.report_created_at:%Y-%m-%d}")
        canvas.drawRightString(188 * mm, 10 * mm, f"第 {doc.page} 页")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return stream.getvalue()
