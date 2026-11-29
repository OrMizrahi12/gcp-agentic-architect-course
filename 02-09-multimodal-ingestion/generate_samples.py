#!/usr/bin/env python3
"""Generate synthetic Kestrel Couriers multimodal support evidence locally.

Creates zero-copyright, zero-PII sample files for parcel KSL-2088:
  1. kestrel_parcel_KSL-2088.png          (damaged parcel photo)
  2. kestrel_claim_KSL-2088.pdf           (2-page PDF: table + embedded photo)
  3. kestrel_claim_KSL-2088_scanned.pdf   (image-only scanned PDF of page 1)
  4. kestrel_voicenote_KSL-2088.wav       (customer voice note audio)
  5. kestrel_unboxing_KSL-2088.mp4        (6-second unboxing clip with audio)

Usage:
  python3 generate_samples.py
  python3 generate_samples.py --output-dir ./samples
"""

from __future__ import annotations

import argparse
import io
import math
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

VOICE_SCRIPT = (
    "Hi Kestrel support, this is a customer report for parcel "
    "K S L two zero eight eight. "
    "The top right corner of the shipping box arrived crushed, "
    "and the ceramic mug inside has a cracked handle. "
    "The declared order total is one hundred twenty five dollars. "
    "Please open a supervisor damage claim."
)


def load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Load a clean sans-serif font with safe fallback to Pillow default."""
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/ubuntu/Ubuntu-R.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def draw_parcel_photo(
    path: Path,
    stage: str = "closed",
) -> Path:
    """Render a crisp 1280x720 synthetic Kestrel parcel inspection image."""
    img = Image.new("RGB", (1280, 720), color=(236, 239, 244))
    draw = ImageDraw.Draw(img)

    # Studio table surface
    draw.rectangle([0, 470, 1280, 720], fill=(208, 214, 222))
    draw.line([0, 470, 1280, 470], fill=(160, 170, 182), width=3)

    # Top inspection header bar
    draw.rectangle([0, 0, 1280, 68], fill=(22, 30, 38))
    f_hdr = load_font(28, bold=True)
    f_lbl = load_font(26, bold=True)
    f_body = load_font(22, bold=False)
    f_small = load_font(18, bold=False)

    stage_label = {
        "closed": "EVIDENCE PHOTO | PARCEL KSL-2088 | DELIVERED CONDITION",
        "opened": "UNBOXING FRAME 2/3 | PARCEL KSL-2088 | LID OPENED",
        "closeup": "UNBOXING FRAME 3/3 | PARCEL KSL-2088 | ITEM DAMAGE",
    }[stage]
    draw.text((32, 18), stage_label, fill=(240, 245, 248), font=f_hdr)

    if stage == "closed":
        # Cardboard box body
        draw.rectangle(
            [260, 150, 990, 585],
            fill=(196, 154, 108),
            outline=(110, 76, 42),
            width=5,
        )
        # Packing tape strip
        draw.rectangle([585, 150, 655, 585], fill=(222, 194, 154))

        # Visible crushed top-right corner polygon
        crush_pts = [(850, 150), (990, 150), (990, 305), (905, 255), (868, 200)]
        draw.polygon(crush_pts, fill=(138, 96, 56), outline=(185, 38, 38))
        draw.line([(850, 150), (905, 255), (990, 305)], fill=(185, 38, 38), width=6)
        draw.line([(905, 255), (955, 200)], fill=(90, 56, 28), width=4)
        draw.line([(875, 195), (940, 225)], fill=(90, 56, 28), width=4)

        # Shipping label
        draw.rectangle(
            [305, 210, 740, 470],
            fill=(252, 252, 252),
            outline=(40, 44, 52),
            width=3,
        )
        draw.rectangle([305, 210, 740, 266], fill=(24, 34, 44))
        draw.text((324, 224), "KESTREL COURIERS", fill=(45, 225, 115), font=f_lbl)
        draw.text((324, 282), "TRACKING: KSL-2088", fill=(20, 24, 28), font=f_lbl)
        draw.text((324, 322), "SERVICE:  PRIORITY EXPRESS", fill=(45, 52, 60), font=f_body)
        draw.text((324, 356), "CONTENTS: CERAMIC MUG SET", fill=(45, 52, 60), font=f_body)
        draw.text((324, 390), "VALUE:    $125.00 USD", fill=(45, 52, 60), font=f_body)
        draw.rectangle([324, 426, 525, 458], fill=(195, 38, 38))
        draw.text((338, 431), "HANDLE WITH CARE", fill=(255, 255, 255), font=f_small)

        # Damage callout tag
        draw.rectangle(
            [790, 330, 1225, 445],
            fill=(255, 241, 241),
            outline=(185, 38, 38),
            width=4,
        )
        draw.text((810, 348), "IMPACT DAMAGE DETECTED", fill=(165, 24, 24), font=f_lbl)
        draw.text((810, 388), "Top-right corner crushed (~6 cm)", fill=(40, 40, 44), font=f_body)

    elif stage == "opened":
        # Open box interior
        draw.rectangle(
            [240, 145, 1040, 595],
            fill=(172, 132, 88),
            outline=(98, 66, 36),
            width=5,
        )
        draw.rectangle([280, 185, 1000, 555], fill=(224, 229, 236))
        # Packing slip on left
        draw.rectangle([315, 225, 610, 495], fill=(255, 255, 255), outline=(90, 96, 105), width=2)
        draw.text((335, 245), "PACKING SLIP", fill=(22, 30, 38), font=f_lbl)
        draw.text((335, 290), "Order: KSL-2088", fill=(40, 45, 52), font=f_body)
        draw.text((335, 326), "SKU:   KSL-MUG-09", fill=(40, 45, 52), font=f_body)
        draw.text((335, 362), "Item:  Ceramic Mug Set", fill=(40, 45, 52), font=f_body)
        draw.text((335, 398), "Total: $125.00 USD", fill=(165, 24, 24), font=f_lbl)
        # Cracked mug silhouette on right
        draw.rounded_rectangle(
            [680, 260, 880, 480],
            radius=20,
            fill=(248, 246, 240),
            outline=(60, 68, 76),
            width=4,
        )
        draw.arc([855, 300, 945, 430], start=270, end=90, fill=(60, 68, 76), width=10)
        # Crack lines across mug & handle
        draw.line([(760, 262), (795, 340), (775, 410), (820, 476)], fill=(195, 32, 32), width=5)
        draw.line([(878, 345), (922, 365)], fill=(195, 32, 32), width=5)
        draw.text((665, 500), "Cracked rim + broken handle", fill=(165, 24, 24), font=f_body)

    else:  # closeup
        draw.rectangle([160, 125, 1120, 615], fill=(250, 251, 253), outline=(140, 148, 158), width=3)
        draw.rounded_rectangle(
            [320, 185, 650, 525],
            radius=28,
            fill=(244, 240, 232),
            outline=(50, 58, 66),
            width=5,
        )
        draw.arc([620, 245, 745, 440], start=270, end=90, fill=(50, 58, 66), width=14)
        draw.line([(455, 188), (505, 310), (475, 415), (535, 520)], fill=(195, 32, 32), width=7)
        draw.line([(648, 320), (720, 355)], fill=(195, 32, 32), width=7)
        draw.text((775, 220), "DAMAGE SUMMARY", fill=(22, 30, 38), font=f_lbl)
        draw.text((775, 272), "Parcel: KSL-2088", fill=(40, 45, 52), font=f_body)
        draw.text((775, 312), "Value:  $125.00 USD", fill=(40, 45, 52), font=f_body)
        draw.text((775, 352), "Issue:  Crushed corner +", fill=(165, 24, 24), font=f_body)
        draw.text((775, 384), "        cracked ceramic mug", fill=(165, 24, 24), font=f_body)
        draw.text((775, 438), "Policy: Over $50 cap ->", fill=(22, 30, 38), font=f_lbl)
        draw.text((775, 476), "        Supervisor Review", fill=(20, 115, 60), font=f_lbl)

    img.save(path, format="PNG")
    return path


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_rich_claim_pdf(pdf_path: Path, photo_path: Path) -> Path:
    """Write a valid 2-page PDF 1.4 with vector table (p1) + JPEG photo (p2)."""
    with Image.open(photo_path) as im:
        rgb = im.convert("RGB")
        rgb.thumbnail((960, 540))
        img_w, img_h = rgb.size
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=88)
        jpeg_bytes = buf.getvalue()

    # Page 1: Headings, claim metadata, and bordered multi-column damage table
    p1: list[str] = [
        "0.09 0.12 0.15 rg 40 730 532 42 re f",
        "1 1 1 rg BT /F2 15 Tf 54 746 Td (KESTREL COURIERS - PARCEL DAMAGE CLAIM REPORT) Tj ET",
        "0 0 0 rg",
        "BT /F2 12 Tf 40 704 Td (1. Shipment and Escalation Summary) Tj ET",
        "BT /F1 10 Tf 40 684 Td (Tracking ID: KSL-2088    |    Service: Priority Express    |    Status: Damaged in Transit) Tj ET",
        "BT /F1 10 Tf 40 668 Td (Declared Value: $125.00 USD    |    Self-Service Cap: $50.00 USD    |    Route: Supervisor Review) Tj ET",
        "BT /F1 10 Tf 40 652 Td (Evidence Packet: Structured Claim Table, Embedded Parcel Photo, Voice Note WAV, Unboxing Video MP4) Tj ET",
        "BT /F2 12 Tf 40 618 Td (2. Line-Item Damage Assessment Table) Tj ET",
    ]

    # Table grid coordinates (Letter: 612 x 792 pt)
    col_x = [40, 120, 265, 340, 455, 572]
    row_y = [604, 576, 542, 508, 474]

    # Header fill
    p1.append("0.90 0.93 0.96 rg 40 576 532 28 re f 0 0 0 rg")
    # Horizontal & vertical table borders
    p1.append("0.35 0.40 0.46 RG 0.8 w")
    for y in row_y:
        p1.append(f"{col_x[0]} {y} m {col_x[-1]} {y} l S")
    for x in col_x:
        p1.append(f"{x} {row_y[0]} m {x} {row_y[-1]} l S")

    headers = ["SKU", "Item Description", "Value", "Observed Damage", "Policy Action"]
    rows = [
        ["KSL-MUG-09", "Ceramic Mug Set (4pc)", "$110.00", "Cracked handle/rim", "Supervisor Review"],
        ["KSL-PKG-01", "Insured Priority Box", "$15.00", "Top-right crushed", "Include in Claim"],
        ["TOTAL", "Combined Claim Total", "$125.00", "Exceeds $50 cap", "Escalate L2 Desk"],
    ]

    for idx, text in enumerate(headers):
        p1.append(
            f"BT /F2 9.5 Tf {col_x[idx] + 5} {row_y[0] - 18} Td ({_pdf_escape(text)}) Tj ET"
        )
    for r_idx, r_vals in enumerate(rows):
        y_text = row_y[r_idx + 1] - 20
        font = "/F2" if r_idx == 2 else "/F1"
        for c_idx, val in enumerate(r_vals):
            p1.append(
                f"BT {font} 9.5 Tf {col_x[c_idx] + 5} {y_text} Td ({_pdf_escape(val)}) Tj ET"
            )

    p1.extend([
        "BT /F2 12 Tf 40 434 Td (3. Policy Grounding Rules for Support Agents) Tj ET",
        "BT /F1 10 Tf 40 414 Td (- Claims at or below $50.00 USD qualify for instant self-service refunds after tracking verification.) Tj ET",
        "BT /F1 10 Tf 40 398 Td (- Claims above $50.00 USD require visual damage confirmation and escalation to a Kestrel supervisor.) Tj ET",
        "BT /F1 10 Tf 40 382 Td (- Embedded inspection photography is attached on Page 2 as Figure 1 for Layout Parser image annotation.) Tj ET",
    ])
    p1_stream = "\n".join(p1).encode("latin-1")

    # Page 2: Embedded JPEG photograph + caption + checklist
    draw_w, draw_h = 500.0, 500.0 * (img_h / img_w)
    img_x, img_y = 56.0, 390.0
    p2: list[str] = [
        "0.09 0.12 0.15 rg 40 730 532 42 re f",
        "1 1 1 rg BT /F2 14 Tf 54 746 Td (KESTREL COURIERS - EMBEDDED VISUAL EVIDENCE (PAGE 2)) Tj ET",
        "0 0 0 rg",
        "BT /F2 12 Tf 40 702 Td (4. Embedded Delivery Inspection Photograph) Tj ET",
        f"q {draw_w:.1f} 0 0 {draw_h:.1f} {img_x:.1f} {img_y:.1f} cm /Im1 Do Q",
        "BT /F2 10 Tf 56 368 Td (Figure 1: Parcel KSL-2088 showing crushed top-right corner and Priority Express label.) Tj ET",
        "BT /F1 10 Tf 56 344 Td (Ingestion note: Digital Parser extracts text only and ignores Figure 1 and table cell alignment.) Tj ET",
        "BT /F1 10 Tf 56 328 Td (Enable Layout Parser with Table Annotation and Image Annotation in Agent Search so both) Tj ET",
        "BT /F1 10 Tf 56 312 Td (the valuation table on Page 1 and Figure 1 on Page 2 are indexed for grounded retrieval.) Tj ET",
    ]
    p2_stream = "\n".join(p2).encode("latin-1")

    # Assemble minimal valid PDF 1.4 objects
    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> /Contents 7 0 R >>"
        ),
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> "
            b"/XObject << /Im1 9 0 R >> >> /Contents 8 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
        b"<< /Length " + str(len(p1_stream)).encode() + b" >>\nstream\n" + p1_stream + b"\nendstream",
        b"<< /Length " + str(len(p2_stream)).encode() + b" >>\nstream\n" + p2_stream + b"\nendstream",
        (
            f"<< /Type /XObject /Subtype /Image /Width {img_w} /Height {img_h} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode "
            f"/Length {len(jpeg_bytes)} >>\nstream\n"
        ).encode("latin-1")
        + jpeg_bytes
        + b"\nendstream",
    ]

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n".encode("latin-1"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    pdf_path.write_bytes(out)
    return pdf_path


def build_scanned_pdf(pdf_path: Path) -> Path:
    """Create a rasterized image-only PDF simulating a scanned claim sheet."""
    img = Image.new("RGB", (1240, 1754), color=(250, 249, 245))
    draw = ImageDraw.Draw(img)
    f_title = load_font(38, bold=True)
    f_head = load_font(28, bold=True)
    f_body = load_font(24, bold=False)

    draw.rectangle([70, 80, 1170, 175], fill=(24, 34, 44))
    draw.text((100, 108), "SCANNED CLAIM FORM - KESTREL COURIERS", fill=(255, 255, 255), font=f_title)
    draw.text((85, 225), "Tracking Number: KSL-2088", fill=(20, 24, 28), font=f_head)
    draw.text((85, 275), "Declared Value:  $125.00 USD (Exceeds $50 Self-Service Cap)", fill=(20, 24, 28), font=f_body)
    draw.text((85, 325), "Inspection Note: Image-only scan with zero embedded text layer.", fill=(140, 30, 30), font=f_body)
    draw.rectangle([85, 400, 1155, 620], outline=(40, 44, 52), width=3)
    draw.line([85, 470, 1155, 470], fill=(40, 44, 52), width=3)
    draw.line([430, 400, 430, 620], fill=(40, 44, 52), width=3)
    draw.line([780, 400, 780, 620], fill=(40, 44, 52), width=3)
    draw.text((110, 420), "SKU / Item", fill=(20, 24, 28), font=f_head)
    draw.text((455, 420), "Observed Damage", fill=(20, 24, 28), font=f_head)
    draw.text((805, 420), "Routing", fill=(20, 24, 28), font=f_head)
    draw.text((110, 505), "KSL-MUG-09 ($125)", fill=(30, 35, 40), font=f_body)
    draw.text((455, 505), "Crushed box + crack", fill=(30, 35, 40), font=f_body)
    draw.text((805, 505), "Supervisor Review", fill=(20, 110, 55), font=f_body)
    img.save(pdf_path, format="PDF", resolution=150.0)
    return pdf_path


def build_voice_note(wav_path: Path) -> tuple[Path, str]:
    """Generate a customer voice note WAV (espeak-ng/espeak or clean fallback)."""
    for speech_bin in ("espeak-ng", "espeak"):
        if shutil.which(speech_bin):
            subprocess.run(
                [speech_bin, "-s", "145", "-w", str(wav_path), VOICE_SCRIPT],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return wav_path, f"spoken ({speech_bin})"

    # Stdlib fallback: clean 6-second 16 kHz mono WAV chime if no local speech binary
    sample_rate = 16000
    duration_s = 6.0
    n_samples = int(sample_rate * duration_s)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            freq = 440.0 if int(t) % 2 == 0 else 523.25
            env = 0.25 * min(1.0, (t % 1.0) * 12.0) * max(0.0, 1.0 - (t % 1.0))
            val = int(32767 * env * math.sin(2.0 * math.pi * freq * t))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return wav_path, "tone fallback (install espeak-ng for spoken audio)"


def build_unboxing_video(mp4_path: Path, wav_path: Path) -> tuple[Path | None, str]:
    """Assemble a 6-second 720p H.264/AAC unboxing clip via ffmpeg."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None, "skipped (ffmpeg not found on PATH)"

    with tempfile.TemporaryDirectory(prefix="kestrel-frames-") as tmp:
        tmp_dir = Path(tmp)
        f1 = draw_parcel_photo(tmp_dir / "stage1.png", stage="closed")
        f2 = draw_parcel_photo(tmp_dir / "stage2.png", stage="opened")
        f3 = draw_parcel_photo(tmp_dir / "stage3.png", stage="closeup")
        concat_file = tmp_dir / "frames.txt"
        concat_file.write_text(
            f"file '{f1}'\nduration 2\n"
            f"file '{f2}'\nduration 2\n"
            f"file '{f3}'\nduration 2\n"
            f"file '{f3}'\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", str(concat_file),
                "-i", str(wav_path),
                "-c:v", "libx264",
                "-r", "30",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "128k",
                "-shortest",
                "-movflags", "+faststart",
                str(mp4_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return mp4_path, "H.264/AAC 720p"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("samples"),
        help="Destination folder for generated Kestrel evidence files.",
    )
    args = parser.parse_args()
    out_dir = args.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    photo = draw_parcel_photo(out_dir / "kestrel_parcel_KSL-2088.png", stage="closed")
    rich_pdf = build_rich_claim_pdf(out_dir / "kestrel_claim_KSL-2088.pdf", photo)
    scan_pdf = build_scanned_pdf(out_dir / "kestrel_claim_KSL-2088_scanned.pdf")
    wav, wav_mode = build_voice_note(out_dir / "kestrel_voicenote_KSL-2088.wav")
    mp4, mp4_mode = build_unboxing_video(out_dir / "kestrel_unboxing_KSL-2088.mp4", wav)

    print(f"Generated Kestrel KSL-2088 multimodal packet in {out_dir}:")
    for label, path, note in [
        ("Photo PNG   ", photo, "image/png"),
        ("Claim PDF   ", rich_pdf, "application/pdf (table + embedded photo)"),
        ("Scanned PDF ", scan_pdf, "application/pdf (image-only raster)"),
        ("Voice WAV   ", wav, f"audio/wav ({wav_mode})"),
        ("Unboxing MP4", mp4, f"video/mp4 ({mp4_mode})"),
    ]:
        if path and path.exists():
            kb = path.stat().st_size / 1024
            print(f"  - {label}: {path.name} ({kb:6.1f} KB) [{note}]")
        else:
            print(f"  - {label}: {note}")


if __name__ == "__main__":
    main()
