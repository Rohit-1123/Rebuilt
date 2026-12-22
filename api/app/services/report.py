"""PDF report. Faces and plates are blurred before anything is drawn onto the photo."""
import io
from xml.sax.saxutils import escape

import cv2
import numpy as np
from reportlab.graphics.shapes import Drawing, PolyLine, Rect
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import images


def blur(image: np.ndarray, boxes: list) -> np.ndarray:
    out = image.copy()
    height, width = out.shape[:2]
    for item in boxes:
        x, y, w, h = item["box"]
        region = out[int(y * height):int(np.ceil((y + h) * height)), int(x * width):int(np.ceil((x + w) * width))]
        if region.size:
            # Down to a few pixels and back up, so the text cannot be recovered.
            tiny = cv2.resize(region, (4, 4), interpolation=cv2.INTER_AREA)
            region[:] = cv2.resize(tiny, (region.shape[1], region.shape[0]), interpolation=cv2.INTER_LINEAR)
    return out


def annotate(image: np.ndarray, findings: list) -> np.ndarray:
    size = np.float32([image.shape[1], image.shape[0]])
    thick = max(2, image.shape[1] // 300)
    for number, finding in findings:
        points = np.int32(np.float32(finding.polygon) * size)
        cv2.polylines(image, [points], True, (0, 215, 255), thick)
        cv2.putText(image, str(number), tuple(map(int, points[0])), cv2.FONT_HERSHEY_SIMPLEX,
                    thick / 3, (0, 215, 255), thick)
    return image


def stamp(when) -> str:
    return when.strftime("%Y-%m-%d %H:%M UTC") if when else "-"


def money(hundredths: int | None, currency: str | None) -> str:
    return "-" if hundredths is None else f"{currency or ''} {hundredths / 100:,.2f}".strip()


def signature(strokes: list, width: int = 240, height: int = 80) -> Drawing:
    drawing = Drawing(width, height)
    drawing.add(Rect(0, 0, width, height, fillColor=None, strokeColor=colors.grey, strokeWidth=0.5))
    for stroke in strokes:
        if len(stroke) == 1:  # a dot, such as over an i
            stroke = [stroke[0], [stroke[0][0] + 0.003, stroke[0][1]]]
        drawing.add(PolyLine([v for x, y in stroke for v in (x * width, (1 - y) * height)], strokeWidth=1.2))
    return drawing


def table(rows: list, widths: list) -> Table:
    body = getSampleStyleSheet()["BodyText"]
    t = Table([[Paragraph(escape(str(c)), body) for c in row] for row in rows], colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke)]))
    return t


def build(vehicle, inspection, photos: list, events: list, verdicts: dict, mock: bool,
          currency: str | None = None) -> bytes:
    """photos: [(photo, jpeg_bytes, findings)]. events: corrections, oldest first."""
    styles = getSampleStyleSheet()

    def p(text: str, style: str = "BodyText") -> Paragraph:
        return Paragraph(escape(text), styles[style])

    story = [p(f"Rebuilt {inspection.kind} inspection", "Title")]
    if mock:
        story.append(p("MOCK DETECTOR: model findings in this report are invented test data, "
                       "not real damage detection.", "Heading2"))
    story += [
        p(f"Vehicle: {vehicle.make} {vehicle.model} {vehicle.year or ''}"),
        p(f"Inspection {inspection.id}"),
        p(f"Started {stamp(inspection.created_at)}. Completed {stamp(inspection.completed_at)}."),
        p("Findings were verified by a person. Severity and repair costs, where given, were entered by a person."),
    ]
    facts = [("Customer", inspection.customer_name), ("Booking", inspection.booking_ref),
             ("Odometer", None if inspection.odometer is None else f"{inspection.odometer:,}"),
             ("Fuel", None if inspection.fuel is None else f"{inspection.fuel}/8"), ("Notes", inspection.notes)]
    if any(value for _, value in facts):
        story += [Spacer(1, 6), table([["Handover", ""], *(f for f in facts if f[1])], [90, 350]), Spacer(1, 6)]
    numbers, number = {}, 0
    for photo, data, findings in photos:
        numbered = []
        for f in findings:
            number += 1
            numbers[f.id] = number
            numbered.append((number, f))
        image = images.shrink(annotate(blur(images.decode(data), photo.redactions), numbered), 1200)
        width = 440
        height = width * image.shape[0] / image.shape[1]
        if height > 480:
            width, height = width * 480 / height, 480
        warning = " (accepted despite a quality warning)" if photo.quality_overridden else ""
        story.append(KeepTogether([
            p(f"{photo.angle.replace("_", " ").capitalize()}: taken {stamp(photo.captured_at)}{warning}", "Heading3"),
            Image(io.BytesIO(images.encode_jpeg(image)), width=width, height=height), Spacer(1, 6),
        ]))
        if not numbered:
            story.append(p("No damage recorded."))
            continue
        rows = [["#", "Damage", "Source", "Confidence", "Model version", "Comparison", "Severity", "Repair cost"]]
        for n, f in numbered:
            rows.append([n, f.damage_type.replace("_", " "), f.source,
                         "-" if f.confidence is None else f"{f.confidence:.0%}", f.model_version,
                         verdicts.get(f.id, "-").replace("_", " "), f.severity or "-", money(f.repair_cost, currency)])
        story.append(table(rows, [20, 60, 46, 66, 52, 68, 54, 74]))
    counted = [f for _, _, found in photos for f in found
               if f.repair_cost is not None and (not verdicts or verdicts.get(f.id) == "possibly_new")]
    if counted:
        which = "possibly new damage" if verdicts else "all recorded damage"
        story += [Spacer(1, 6), p(f"Repair cost of {which}: {money(sum(f.repair_cost for f in counted), currency)}",
                                  "Heading3")]
    if inspection.signed_at:
        story.append(KeepTogether([p("Customer signature", "Heading2"), signature(inspection.signature),
                                   p(f"{inspection.signed_name}, {stamp(inspection.signed_at)}")]))
        if any(e.created_at > inspection.signed_at for e in events):
            story.append(p("Severity or repair costs were changed after the customer signed; see the history."))
    story.append(p("Review history", "Heading2"))
    rows = [["Time", "#", "Action", "Change"]]
    for event in events:
        old, new = (event.before or {}).get("damage_type"), (event.after or {}).get("damage_type")
        change = f"{old} to {new}" if old and new and old != new else (new or old or "")
        if event.action == "corrected" and old == new:
            change = f"{new}: outline changed"
        if event.action == "assessed":
            after = event.after or {}
            change = f"{new}: {after.get('severity') or 'no severity'}, {money(after.get('repair_cost'), currency)}"
        rows.append([stamp(event.created_at), numbers.get(event.finding_id, "removed"), event.action,
                     change.replace("_", " ")])
    story.append(table(rows, [120, 55, 80, 155]) if events else p("No changes."))
    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4).build(story)
    return buffer.getvalue()
