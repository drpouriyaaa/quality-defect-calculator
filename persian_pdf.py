"""Persian text shaping + embedded-font PDF support, standard library only.

PDF readers do not shape Arabic-script text, so we convert Persian to
presentation forms ourselves (joining letters correctly), reorder for
right-to-left display, and embed the bundled Noto Sans Arabic font as a
CIDFontType2 with Identity-H encoding.
"""

from __future__ import annotations

import os
import struct
import zlib

# char -> (isolated, final, initial, medial); None = form does not exist.
_FORMS = {
    "آ": ("ﺁ", "ﺂ", None, None), "ا": ("ﺍ", "ﺎ", None, None),
    "أ": ("ﺃ", "ﺄ", None, None), "إ": ("ﺇ", "ﺈ", None, None),
    "ب": ("ﺏ", "ﺐ", "ﺑ", "ﺒ"), "پ": ("ﭖ", "ﭗ", "ﭘ", "ﭙ"),
    "ت": ("ﺕ", "ﺖ", "ﺗ", "ﺘ"), "ث": ("ﺙ", "ﺚ", "ﺛ", "ﺜ"),
    "ج": ("ﺝ", "ﺞ", "ﺟ", "ﺠ"), "چ": ("ﭺ", "ﭻ", "ﭼ", "ﭽ"),
    "ح": ("ﺡ", "ﺢ", "ﺣ", "ﺤ"), "خ": ("ﺥ", "ﺦ", "ﺧ", "ﺨ"),
    "د": ("ﺩ", "ﺪ", None, None), "ذ": ("ﺫ", "ﺬ", None, None),
    "ر": ("ﺭ", "ﺮ", None, None), "ز": ("ﺯ", "ﺰ", None, None),
    "ژ": ("ﮊ", "ﮋ", None, None), "س": ("ﺱ", "ﺲ", "ﺳ", "ﺴ"),
    "ش": ("ﺵ", "ﺶ", "ﺷ", "ﺸ"), "ص": ("ﺹ", "ﺺ", "ﺻ", "ﺼ"),
    "ض": ("ﺽ", "ﺾ", "ﺿ", "ﻀ"), "ط": ("ﻁ", "ﻂ", "ﻃ", "ﻄ"),
    "ظ": ("ﻅ", "ﻆ", "ﻇ", "ﻈ"), "ع": ("ﻉ", "ﻊ", "ﻋ", "ﻌ"),
    "غ": ("ﻍ", "ﻎ", "ﻏ", "ﻐ"), "ف": ("ﻑ", "ﻒ", "ﻓ", "ﻔ"),
    "ق": ("ﻕ", "ﻖ", "ﻗ", "ﻘ"), "ک": ("ﮎ", "ﮏ", "ﮐ", "ﮑ"),
    "ك": ("ﻙ", "ﻚ", "ﻛ", "ﻜ"), "گ": ("ﮒ", "ﮓ", "ﮔ", "ﮕ"),
    "ل": ("ﻝ", "ﻞ", "ﻟ", "ﻠ"), "م": ("ﻡ", "ﻢ", "ﻣ", "ﻤ"),
    "ن": ("ﻥ", "ﻦ", "ﻧ", "ﻨ"), "و": ("ﻭ", "ﻮ", None, None),
    "ؤ": ("ﺅ", "ﺆ", None, None), "ه": ("ﻩ", "ﻪ", "ﻫ", "ﻬ"),
    "ة": ("ﺓ", "ﺔ", None, None), "ی": ("ﯼ", "ﯽ", "ﯾ", "ﯿ"),
    "ي": ("ﻱ", "ﻲ", "ﻳ", "ﻴ"), "ى": ("ﻯ", "ﻰ", None, None),
    "ئ": ("ﺉ", "ﺊ", "ﺋ", "ﺌ"), "ء": ("ﺀ", None, None, None),
}
# Letters that join to the following letter (dual-joining).
_DUAL = {c for c, f in _FORMS.items() if f[2] is not None}
_LAM_ALEF = {"آ": ("ﻵ", "ﻶ"), "أ": ("ﻷ", "ﻸ"),
             "إ": ("ﻹ", "ﻺ"), "ا": ("ﻻ", "ﻼ")}


def shape(text):
    """Logical-order Persian -> shaped presentation forms (logical order)."""
    chars = list(text)
    out = []
    i = 0
    while i < len(chars):
        ch = chars[i]
        if ch == "‌":  # ZWNJ breaks joining, renders as nothing
            i += 1
            continue
        prev_joins = i > 0 and chars[i - 1] in _DUAL
        next_joins = ch in _DUAL and i + 1 < len(chars) \
            and chars[i + 1] in _FORMS
        if ch == "ل" and i + 1 < len(chars) and chars[i + 1] in _LAM_ALEF:
            isolated, final = _LAM_ALEF[chars[i + 1]]
            out.append(final if prev_joins else isolated)
            i += 2
            continue
        forms = _FORMS.get(ch)
        if forms is None:
            out.append(ch)
        elif prev_joins and next_joins and forms[3]:
            out.append(forms[3])
        elif prev_joins and forms[1]:
            out.append(forms[1])
        elif next_joins and forms[2]:
            out.append(forms[2])
        else:
            out.append(forms[0])
        i += 1
    return "".join(out)


def visual_order(text):
    """Shape and reorder a mixed Persian/number line for display.

    Splits into runs: Persian runs are reversed (RTL), digit/Latin runs
    keep their order, and the runs themselves are reversed.
    """
    shaped = shape(text)
    runs = []
    current = ""
    current_rtl = None
    for ch in shaped:
        rtl = ord(ch) >= 0x600
        if current_rtl is None or rtl == current_rtl:
            current += ch
            current_rtl = rtl
        else:
            runs.append((current, current_rtl))
            current, current_rtl = ch, rtl
    if current:
        runs.append((current, current_rtl))
    pieces = []
    for run, rtl in reversed(runs):
        pieces.append(run[::-1] if rtl else run)
    return "".join(pieces)


class _TTF:
    """Minimal TrueType reader: cmap (fmt 4/12), widths, metrics."""

    def __init__(self, path):
        if os.path.exists(path):
            self.data = open(path, "rb").read()
        else:  # fonts ship base64-encoded so the repo stays text-only
            import base64
            self.data = base64.b64decode(open(path + ".b64", "rb").read())
        self.tables = {}
        num_tables = struct.unpack(">H", self.data[4:6])[0]
        for i in range(num_tables):
            off = 12 + i * 16
            tag = self.data[off:off + 4].decode("latin-1")
            _, table_off, length = struct.unpack(
                ">III", self.data[off + 4:off + 16])
            self.tables[tag] = (table_off, length)
        head = self.tables["head"][0]
        self.units = struct.unpack(">H", self.data[head + 18:head + 20])[0]
        self.bbox = struct.unpack(">hhhh", self.data[head + 36:head + 44])
        hhea = self.tables["hhea"][0]
        self.ascent, self.descent = struct.unpack(
            ">hh", self.data[hhea + 4:hhea + 8])
        self.num_hmtx = struct.unpack(
            ">H", self.data[hhea + 34:hhea + 36])[0]
        maxp = self.tables["maxp"][0]
        self.num_glyphs = struct.unpack(
            ">H", self.data[maxp + 4:maxp + 6])[0]
        self.cmap = self._parse_cmap()
        self.widths = self._parse_widths()

    def _parse_cmap(self):
        off = self.tables["cmap"][0]
        num = struct.unpack(">H", self.data[off + 2:off + 4])[0]
        subtable = None
        for i in range(num):
            platform, encoding, sub_off = struct.unpack(
                ">HHI", self.data[off + 4 + i * 8:off + 12 + i * 8])
            fmt = struct.unpack(
                ">H", self.data[off + sub_off:off + sub_off + 2])[0]
            if fmt in (4, 12) and platform in (0, 3):
                subtable = (fmt, off + sub_off)
                if fmt == 12:
                    break
        cmap = {}
        if subtable is None:
            return cmap
        fmt, base = subtable
        if fmt == 12:
            groups = struct.unpack(">I", self.data[base + 12:base + 16])[0]
            for g in range(groups):
                start, end, gid = struct.unpack(
                    ">III", self.data[base + 16 + g * 12:base + 28 + g * 12])
                for cp in range(start, end + 1):
                    cmap[cp] = gid + (cp - start)
        else:
            seg_count = struct.unpack(
                ">H", self.data[base + 6:base + 8])[0] // 2
            end_off = base + 14
            start_off = end_off + 2 * seg_count + 2
            delta_off = start_off + 2 * seg_count
            range_off = delta_off + 2 * seg_count
            for s in range(seg_count):
                end = struct.unpack(
                    ">H", self.data[end_off + 2 * s:end_off + 2 * s + 2])[0]
                start = struct.unpack(
                    ">H", self.data[start_off + 2 * s:
                                    start_off + 2 * s + 2])[0]
                delta = struct.unpack(
                    ">h", self.data[delta_off + 2 * s:
                                    delta_off + 2 * s + 2])[0]
                ro = struct.unpack(
                    ">H", self.data[range_off + 2 * s:
                                    range_off + 2 * s + 2])[0]
                for cp in range(start, min(end, 0xFFFE) + 1):
                    if ro == 0:
                        gid = (cp + delta) & 0xFFFF
                    else:
                        glyph_off = range_off + 2 * s + ro + 2 * (cp - start)
                        gid = struct.unpack(
                            ">H", self.data[glyph_off:glyph_off + 2])[0]
                        if gid:
                            gid = (gid + delta) & 0xFFFF
                    if gid:
                        cmap[cp] = gid
        return cmap

    def _parse_widths(self):
        off = self.tables["hmtx"][0]
        widths = []
        last = 0
        for gid in range(self.num_glyphs):
            if gid < self.num_hmtx:
                last = struct.unpack(
                    ">H", self.data[off + gid * 4:off + gid * 4 + 2])[0]
            widths.append(last)
        return widths

    def glyph(self, ch):
        return self.cmap.get(ord(ch), 0)

    def text_width(self, text, size):
        total = sum(self.widths[self.glyph(ch)] for ch in text)
        return total * size / self.units


class PersianPDF:
    """Build a one-page PDF with shaped Persian text and embedded font."""

    def __init__(self, font_dir=None):
        base = font_dir or os.path.join(os.path.dirname(__file__), "assets")
        self.regular = _TTF(os.path.join(base, "NotoSansArabic-Regular.ttf"))
        self.bold = _TTF(os.path.join(base, "NotoSansArabic-Bold.ttf"))
        self.commands = []
        self.used = {id(self.regular): {}, id(self.bold): {}}

    def text(self, x, y, value, size=11, bold=False, align="right"):
        """Draw a logical-order line; Latin/digit runs use Helvetica."""
        font = self.bold if bold else self.regular
        visual = visual_order(value)
        runs = []
        for ch in visual:
            rtl = ord(ch) >= 0x600
            if runs and runs[-1][1] == rtl:
                runs[-1][0] += ch
            else:
                runs.append([ch, rtl])

        def run_width(run, rtl):
            if rtl:
                return font.text_width(run, size)
            return sum(size * (0.32 if c in " .,:/%|()" else 0.58)
                       for c in run)

        width = sum(run_width(run, rtl) for run, rtl in runs)
        cursor = x - width if align == "right" else x
        for run, rtl in runs:
            if rtl:
                hex_glyphs = ""
                for ch in run:
                    gid = font.glyph(ch)
                    self.used[id(font)][gid] = ch
                    hex_glyphs += f"{gid:04X}"
                name = "FB" if bold else "FR"
                self.commands.append(
                    f"BT /{name} {size} Tf {cursor:.1f} {y:.1f} Td "
                    f"<{hex_glyphs}> Tj ET")
            else:
                escaped = run.replace("\\", "\\\\").replace(
                    "(", "\\(").replace(")", "\\)")
                name = "HB" if bold else "HL"
                self.commands.append(
                    f"BT /{name} {size} Tf {cursor:.1f} {y:.1f} Td "
                    f"({escaped}) Tj ET")
            cursor += run_width(run, rtl)
        return width

    def rect(self, x, y, w, h, rgb):
        r, g, b = rgb
        self.commands.append(
            f"{r} {g} {b} rg {x} {y} {w} {h} re f 0 0 0 rg")

    def _font_objects(self, font, name, first_obj):
        used = self.used[id(font)]
        scale = 1000 / font.units
        widths = " ".join(
            f"{gid} [{round(font.widths[gid] * scale)}]"
            for gid in sorted(used))
        to_unicode = ["/CIDInit /ProcSet findresource begin",
                      "12 dict begin", "begincmap",
                      "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS)"
                      " /Supplement 0 >> def",
                      "/CMapName /Adobe-Identity-UCS def", "/CMapType 2 def",
                      "1 begincodespacerange", "<0000> <FFFF>",
                      "endcodespacerange"]
        entries = sorted(used.items())
        for i in range(0, len(entries), 100):
            chunk = entries[i:i + 100]
            to_unicode.append(f"{len(chunk)} beginbfchar")
            for gid, ch in chunk:
                to_unicode.append(f"<{gid:04X}> <{ord(ch):04X}>")
            to_unicode.append("endbfchar")
        to_unicode += ["endcmap", "CMapName currentdict /CMap defineresource"
                       " pop", "end", "end"]
        tu_stream = zlib.compress("\n".join(to_unicode).encode())
        font_stream = zlib.compress(font.data)
        bbox = " ".join(str(round(v * scale)) for v in font.bbox)
        objects = [
            (f"<< /Type /Font /Subtype /Type0 /BaseFont /{name} "
             f"/Encoding /Identity-H /DescendantFonts [{first_obj + 1} 0 R] "
             f"/ToUnicode {first_obj + 4} 0 R >>").encode(),
            (f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /{name} "
             "/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) "
             f"/Supplement 0 >> /FontDescriptor {first_obj + 2} 0 R "
             f"/DW 1000 /W [{widths}] /CIDToGIDMap /Identity >>").encode(),
            (f"<< /Type /FontDescriptor /FontName /{name} /Flags 4 "
             f"/FontBBox [{bbox}] /Ascent {round(font.ascent * scale)} "
             f"/Descent {round(font.descent * scale)} /CapHeight 700 "
             f"/StemV 80 /FontFile2 {first_obj + 3} 0 R >>").encode(),
            (f"<< /Length {len(font_stream)} /Filter /FlateDecode "
             f"/Length1 {len(font.data)} >>\nstream\n").encode()
            + font_stream + b"\nendstream",
            (f"<< /Length {len(tu_stream)} /Filter /FlateDecode >>\n"
             "stream\n").encode() + tu_stream + b"\nendstream",
        ]
        return objects

    def save(self, path):
        content = "\n".join(self.commands).encode()
        content_stream = zlib.compress(content)
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
             b"/Contents 4 0 R /Resources << /Font << /FR 5 0 R "
             b"/FB 10 0 R /HL 15 0 R /HB 16 0 R >> >> >>"),
            (f"<< /Length {len(content_stream)} /Filter /FlateDecode >>\n"
             "stream\n").encode() + content_stream + b"\nendstream",
        ]
        objects += self._font_objects(self.regular, "NotoSansArabic", 5)
        objects += self._font_objects(self.bold, "NotoSansArabic-Bold", 10)
        objects.append(b"<< /Type /Font /Subtype /Type1 "
                       b"/BaseFont /Helvetica >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 "
                       b"/BaseFont /Helvetica-Bold >>")
        out = bytearray(b"%PDF-1.4\n")
        offsets = []
        for i, obj in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n".encode()
        out += b"0000000000 65535 f \n"
        for offset in offsets:
            out += f"{offset:010d} 00000 n \n".encode()
        out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
                f"startxref\n{xref}\n%%EOF\n").encode()
        with open(path, "wb") as fh:
            fh.write(out)
