from __future__ import annotations

import math
from pathlib import Path
import struct


def _build_valid_baseline_jpeg(width: int = 160, height: int = 96) -> bytes:
    """Create a valid baseline JFIF RGB/YCbCr 4:4:4 JPEG image in pure Python."""
    # Standard luminance & chrominance quantization tables (quality ~85)
    q_lum = bytes([
        6, 4, 4, 6, 10, 16, 20, 24,
        5, 5, 6, 8, 10, 23, 24, 22,
        6, 5, 6, 10, 16, 23, 28, 22,
        6, 7, 9, 12, 20, 35, 32, 25,
        7, 9, 15, 22, 27, 44, 41, 31,
        10, 14, 22, 26, 32, 42, 45, 37,
        20, 26, 31, 35, 41, 48, 48, 40,
        29, 37, 38, 39, 45, 40, 41, 40,
    ])
    # Minimal DC Huffman table covering categories 0..11 (1-bit..12-bit prefix code)
    # Counts for code lengths 1..16: twelve codes of lengths 2..4
    dc_bits = bytes([0, 1, 5, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0])
    dc_vals = bytes([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11])
    # Minimal AC Huffman table where EOB (0x00) has 1-bit code '0'
    ac_bits = bytes([1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    ac_vals = bytes([0x00])

    # Build canonical Huffman code table for DC categories
    huff_codes: dict[int, tuple[int, int]] = {}
    code = 0
    idx = 0
    for length in range(1, 17):
        count = dc_bits[length - 1]
        for _ in range(count):
            huff_codes[dc_vals[idx]] = (code, length)
            code += 1
            idx += 1
        code <<= 1

    def _seg(marker: int, payload: bytes) -> bytes:
        return bytes([0xFF, marker]) + struct.pack(">H", len(payload) + 2) + payload

    app0 = _seg(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
    dqt = _seg(0xDB, b"\x00" + q_lum)
    sof0 = _seg(
        0xC0,
        struct.pack(">BHHB", 8, height, width, 3)
        + b"\x01\x11\x00"
        + b"\x02\x11\x00"
        + b"\x03\x11\x00",
    )
    dht = (
        _seg(0xC4, b"\x00" + dc_bits + dc_vals)
        + _seg(0xC4, b"\x10" + ac_bits + ac_vals)
    )
    sos = _seg(0xDA, b"\x03\x01\x00\x02\x00\x03\x00\x00\x3F\x00")

    bit_buf = 0
    bit_len = 0
    out = bytearray()

    def _put_bits(val: int, nbits: int) -> None:
        nonlocal bit_buf, bit_len
        bit_buf = (bit_buf << nbits) | (val & ((1 << nbits) - 1))
        bit_len += nbits
        while bit_len >= 8:
            bit_len -= 8
            b = (bit_buf >> bit_len) & 0xFF
            out.append(b)
            if b == 0xFF:
                out.append(0x00)

    def _encode_dc(diff: int) -> None:
        if diff == 0:
            c, l = huff_codes[0]
            _put_bits(c, l)
        else:
            mag = abs(diff)
            cat = int(math.floor(math.log2(mag))) + 1
            c, l = huff_codes[cat]
            _put_bits(c, l)
            bits = diff if diff > 0 else ((1 << cat) - 1 + diff)
            _put_bits(bits, cat)
        # AC EOB = 1-bit '0'
        _put_bits(0, 1)

    prev_y, prev_cb, prev_cr = 0, 0, 0
    blocks_x = width // 8
    blocks_y = height // 8
    q0 = q_lum[0]

    for by in range(blocks_y):
        for bx in range(blocks_x):
            # Cloverleaf construction palette: sky/slate top, emerald slab band, concrete grid below
            if by < blocks_y // 3:
                r, g, b = 30, 64, 98
            elif by == blocks_y // 3:
                r, g, b = 22, 163, 74
            else:
                shade = 150 + ((bx + by) % 2) * 24
                r, g, b = shade, shade + 4, shade + 8

            y_val = int(round(0.299 * r + 0.587 * g + 0.114 * b)) - 128
            cb_val = int(round(-0.1687 * r - 0.3313 * g + 0.5 * b))
            cr_val = int(round(0.5 * r - 0.4187 * g - 0.0813 * b))

            dc_y = int(round((y_val * 8) / q0))
            dc_cb = int(round((cb_val * 8) / q0))
            dc_cr = int(round((cr_val * 8) / q0))

            _encode_dc(dc_y - prev_y)
            _encode_dc(dc_cb - prev_cb)
            _encode_dc(dc_cr - prev_cr)
            prev_y, prev_cb, prev_cr = dc_y, dc_cb, dc_cr

    if bit_len > 0:
        _put_bits((1 << (8 - bit_len)) - 1, 8 - bit_len)

    return b"\xFF\xD8" + app0 + dqt + sof0 + dht + sos + bytes(out) + b"\xFF\xD9"


def _box(box_type: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", len(payload) + 8) + box_type + payload


def _full_box(box_type: bytes, version: int, flags: int, payload: bytes) -> bytes:
    vf = (version << 24) | (flags & 0xFFFFFF)
    return _box(box_type, struct.pack(">I", vf) + payload)


def _build_valid_mp4() -> bytes:
    """Create a valid ISO-BMFF H.264 MP4 clip (16x16, 2 seconds) playable in HTML5 <video>."""
    # Valid H.264 Baseline Profile Level 1.0 SPS & PPS for 16x16 frame + I_PCM IDR slice
    sps = bytes.fromhex("6742c00a8c8d41000003000100000300320f142ae0")
    pps = bytes.fromhex("68ce3c80")
    # Valid H.264 IDR NAL unit (16x16 I_PCM macroblock: zero-compression YUV420 emerald frame)
    # NAL header 0x65 (IDR), slice_header for frame_num=0, idr_pic_id=0, mb_type=25 (I_PCM) + 384 YUV samples + rbsp_trailing
    idr_header = bytes([0x65, 0x88, 0x84, 0x21, 0xA0])
    y_plane = bytes([145] * 256)
    u_plane = bytes([90] * 64)
    v_plane = bytes([70] * 64)
    idr_nal = idr_header + y_plane + u_plane + v_plane + bytes([0x80])

    sample = struct.pack(">I", len(idr_nal)) + idr_nal
    ftyp = _box(b"ftyp", b"isom" + struct.pack(">I", 0x200) + b"isomiso2avc1mp41")

    mdat_offset_placeholder = 0
    mdat = _box(b"mdat", sample)

    timescale = 1000
    duration = 2000  # 2.0 seconds
    width_fixed = 16 << 16
    height_fixed = 16 << 16
    identity_matrix = struct.pack(">9I", 0x00010000, 0, 0, 0, 0x00010000, 0, 0, 0, 0x40000000)

    mvhd = _full_box(
        b"mvhd",
        0,
        0,
        struct.pack(">IIIIIIH", 0, 0, timescale, duration, 0x00010000, 0x0100 << 16, 0)
        + b"\x00" * 8
        + identity_matrix
        + b"\x00" * 24
        + struct.pack(">I", 2),
    )

    tkhd = _full_box(
        b"tkhd",
        0,
        3,
        struct.pack(">IIIII", 0, 0, 1, 0, duration)
        + b"\x00" * 8
        + struct.pack(">HHHH", 0, 0, 0, 0)
        + identity_matrix
        + struct.pack(">II", width_fixed, height_fixed),
    )

    mdhd = _full_box(b"mdhd", 0, 0, struct.pack(">IIIIHH", 0, 0, timescale, duration, 0x55C4, 0))
    hdlr = _full_box(b"hdlr", 0, 0, struct.pack(">I", 0) + b"vide" + b"\x00" * 12 + b"VideoHandler\x00")
    vmhd = _full_box(b"vmhd", 0, 1, struct.pack(">HHHH", 0, 0, 0, 0))
    url_box = _full_box(b"url ", 0, 1, b"")
    dref = _full_box(b"dref", 0, 0, struct.pack(">I", 1) + url_box)
    dinf = _box(b"dinf", dref)

    avcc_payload = (
        bytes([1, sps[1], sps[2], sps[3], 0xFF, 0xE1])
        + struct.pack(">H", len(sps))
        + sps
        + bytes([1])
        + struct.pack(">H", len(pps))
        + pps
    )
    avcc = _box(b"avcC", avcc_payload)
    avc1 = _box(
        b"avc1",
        b"\x00" * 6
        + struct.pack(">H", 1)
        + b"\x00" * 16
        + struct.pack(">HHIIHI", 16, 16, 0x00480000, 0x00480000, 0, 1)
        + b"\x00" * 32
        + struct.pack(">Hh", 0x0018, -1)
        + avcc,
    )
    stsd = _full_box(b"stsd", 0, 0, struct.pack(">I", 1) + avc1)
    stts = _full_box(b"stts", 0, 0, struct.pack(">III", 1, 1, duration))
    stsc = _full_box(b"stsc", 0, 0, struct.pack(">IIII", 1, 1, 1, 1))
    stsz = _full_box(b"stsz", 0, 0, struct.pack(">III", 0, 1, len(sample)))
    stss = _full_box(b"stss", 0, 0, struct.pack(">II", 1, 1))

    def _assemble_moov(chunk_offset: int) -> bytes:
        stco = _full_box(b"stco", 0, 0, struct.pack(">II", 1, chunk_offset))
        stbl = _box(b"stbl", stsd + stts + stsc + stsz + stco + stss)
        minf = _box(b"minf", vmhd + dinf + stbl)
        mdia = _box(b"mdia", mdhd + hdlr + minf)
        trak = _box(b"trak", tkhd + mdia)
        return _box(b"moov", mvhd + trak)

    moov_probe = _assemble_moov(mdat_offset_placeholder)
    actual_chunk_offset = len(ftyp) + len(moov_probe) + 8
    moov = _assemble_moov(actual_chunk_offset)
    return ftyp + moov + mdat


def _build_valid_pdf() -> bytes:
    """Create a valid single-page PDF 1.4 structural inspection sign-off document."""
    lines = [
        "Cloverleaf Industries - Construction Site Inspection Report",
        "Project Site: site-belfast-01 (North Harbour Concrete Core)",
        "Inspector: Gerald Dempsey (B00994004) - Senior Site Engineer",
        "Inspection Status: APPROVED FOR CLIENT MILESTONE SIGN-OFF",
        "Notes: Reinforced foundation slab poured, cured, and ultrasonic tested.",
        "Cloud Archive Policy: Stored in private /site-media (30-day Hot-to-Cool).",
    ]
    text_ops = ["BT", "/F1 13 Tf", "50 750 Td"]
    for idx, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx > 0:
            text_ops.append("0 -24 Td")
        text_ops.append(f"({escaped}) Tj")
    text_ops.append("ET")
    stream_bytes = "\n".join(text_ops).encode("ascii")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    pdf.extend(
        (
            f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(pdf)


def generate_all_samples(target_dir: Path | None = None) -> list[Path]:
    out_dir = Path(target_dir) if target_dir is not None else Path(__file__).resolve().parent
    out_dir.mkdir(parents=True, exist_ok=True)

    jpg_path = out_dir / "belfast_concrete_pour.jpg"
    mp4_path = out_dir / "site_progress_walkthrough.mp4"
    pdf_path = out_dir / "structural_inspection_signoff.pdf"

    jpg_path.write_bytes(_build_valid_baseline_jpeg())
    mp4_path.write_bytes(_build_valid_mp4())
    pdf_path.write_bytes(_build_valid_pdf())

    return [jpg_path, mp4_path, pdf_path]


if __name__ == "__main__":
    created = generate_all_samples()
    for p in created:
        print(f"Created {p.name} ({p.stat().st_size} bytes)")
