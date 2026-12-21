"""PDF report. Faces and plates are blurred before anything is drawn onto the photo."""
import io
from xml.sax.saxutils import escape

import cv2
import numpy as np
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


def table(rows: list, widths: list) -> Table:
    body = getSampleStyleSheet()["BodyText"]
    t = Table([[Paragraph(escape(str(c)), body) for c in row] for row in rows], colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke)]))
    return t


def build(vehicle, inspection, photos: list, events: list, verdicts: dict, mock: bool) -> bytes:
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
        p("Findings were verified by a person. This report gives no repair cost estimate."),
    ]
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
            p(f"{photo.angle.title()}: taken {stamp(photo.captured_at)}{warning}", "Heading3"),
            Image(io.BytesIO(images.encode_jpeg(image)), width=width, height=height), Spacer(1, 6),
        ]))
        if not numbered:
            story.append(p("No damage recorded."))
            continue
        rows = [["#", "Damage", "Source", "Confidence", "Model version", "Comparison"]]
        for n, f in numbered:
            rows.append([n, f.damage_type.replace("_", " "), f.source,
                         "-" if f.confidence is None else f"{f.confidence:.0%}", f.model_version,
                         verdicts.get(f.id, "-").replace("_", " ")])
        story.append(table(rows, [25, 90, 55, 65, 85, 90]))
    story.append(p("Review history", "Heading2"))
    rows = [["Time", "#", "Action", "Change"]]
    for event in events:
        old, new = (event.before or {}).get("damage_type"), (event.after or {}).get("damage_type")
        change = f"{old} to {new}" if old and new and old != new else (new or old or "")
        if event.action == "corrected" and old == new:
            change = f"{new}: outline changed"
        rows.append([stamp(event.created_at), numbers.get(event.finding_id, "removed"), event.action,
                     change.replace("_", " ")])
    story.append(table(rows, [120, 55, 80, 155]) if events else p("No changes."))
    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4).build(story)
    return buffer.getvalue()
