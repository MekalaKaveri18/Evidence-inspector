from __future__ import annotations

from pathlib import Path
from textwrap import wrap

from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas

from app.schemas.api import MetricsResponse, ReportResponse


class PDFExportService:
    def render_report(self, report: ReportResponse, destination: Path) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        pdf = canvas.Canvas(str(destination), pagesize=LETTER)
        _, height = LETTER
        cursor_y = height - 48

        def draw_line(text: str, size: int = 11, gap: int = 16) -> None:
            nonlocal cursor_y
            pdf.setFont("Helvetica", size)
            for line in wrap(text, 100):
                if cursor_y < 48:
                    pdf.showPage()
                    cursor_y = height - 48
                    pdf.setFont("Helvetica", size)
                pdf.drawString(48, cursor_y, line)
                cursor_y -= gap

        pdf.setTitle(f"Evidence Validation - {report.id}")
        draw_line("Evidence Validation Report", size=18, gap=22)
        draw_line(f"Report ID: {report.id}")
        draw_line(f"Status: {report.status}")
        draw_line("")

        draw_line("Patent Analysis", size=14, gap=18)
        for paragraph in report.analysis_paragraphs:
            draw_line(paragraph)
            draw_line("")

        draw_line("Evidence Validation Metrics", size=14, gap=18)
        metrics: MetricsResponse = report.metrics
        metric_lines = [
            f"Average Evidence Coverage: {metrics.evidence_coverage:.1f}%",
            f"Supported Statements: {metrics.supported_statements}",
            f"Weak Statements: {metrics.weak_statements}",
            f"Unsupported Statements: {metrics.unsupported_statements}",
            f"Conflicting Statements: {metrics.conflicting_statements}",
            f"Claims Requiring Review: {metrics.claims_requiring_review}",
            f"High Risk Review Items: {metrics.high_risk_items}",
            f"Low Source Diversity Statements: {metrics.low_source_diversity_statements}",
        ]
        for line in metric_lines:
            draw_line(line)
        draw_line(
            "Evidence Quality Mix: "
            f"Strong {metrics.evidence_quality.strong}, "
            f"Moderate {metrics.evidence_quality.moderate}, "
            f"Weak {metrics.evidence_quality.weak}, "
            f"Unsupported {metrics.evidence_quality.unsupported}"
        )
        draw_line("")

        draw_line("Review Queue", size=14, gap=18)
        for item in report.review_queue:
            draw_line(
                f"P{item.priority} | {item.risk_level} | {item.claim_reference} | "
                f"{item.status} | {item.evidence_quality}"
            )
            draw_line(item.statement)
            draw_line(f"Reason: {item.reason}")
            draw_line("")

        draw_line("Appendix: Statement-Level Evidence", size=14, gap=18)
        for statement in report.statements:
            draw_line(
                f"{statement.text} [{statement.status} | {statement.evidence_quality} | "
                f"latency {statement.validation_latency_ms:.1f} ms]"
            )
            if statement.reasoning:
                draw_line(f"Why: {statement.reasoning}")
            if statement.review_reason:
                draw_line(f"Review rationale: {statement.review_reason}")
            for evidence in statement.supporting_evidence[:2]:
                draw_line(
                    f"+ Support | {evidence.source_document} p.{evidence.page_number} | "
                    f"{evidence.evidence_quality}: {evidence.snippet}"
                )
            for evidence in statement.contradicting_evidence[:2]:
                draw_line(
                    f"- Conflict | {evidence.source_document} p.{evidence.page_number} | "
                    f"{evidence.evidence_quality}: {evidence.snippet}"
                )
            draw_line("")

        pdf.save()
        return destination
