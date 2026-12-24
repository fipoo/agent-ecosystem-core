#!/usr/bin/env python3
"""Render detailed Indonesian AEC architecture guides as presentation-ready PNGs."""
from __future__ import annotations

from html import escape
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "images-render"
W, H = 2400, 1600
BG = "#f4f8fc"
INK = "#142d4e"
MUTED = "#526d8a"
TEAL = "#087f80"
LINE = "#aac0d6"
PALETTE = ["#e0eafe", "#d9f1ed", "#fff0d7", "#eee5fa", "#dcf2e5", "#fce4df", "#e5edf5"]
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
REG = ImageFont.truetype(str(FONT_DIR / "DejaVuSans.ttf"), 27)
BOLD = ImageFont.truetype(str(FONT_DIR / "DejaVuSans-Bold.ttf"), 32)
TITLE = ImageFont.truetype(str(FONT_DIR / "DejaVuSans-Bold.ttf"), 58)
SUBTITLE = ImageFont.truetype(str(FONT_DIR / "DejaVuSans.ttf"), 29)
SMALL = ImageFont.truetype(str(FONT_DIR / "DejaVuSans.ttf"), 23)
SVG_COMMANDS: list[str] = []


class Draw:
    """Draw with Pillow and keep a parallel, editable SVG representation."""
    def __init__(self, im: Image.Image):
        self.native = ImageDraw.Draw(im)

    def textlength(self, text, font):
        return self.native.textlength(text, font=font)

    def text(self, xy, text, font, fill):
        self.native.text(xy, text, font=font, fill=fill)
        weight = "700" if "Bold" in font.getname()[1] else "400"
        SVG_COMMANDS.append(
            f'<text x="{xy[0]}" y="{xy[1]}" font-family="DejaVu Sans, sans-serif" '
            f'font-size="{font.size}" font-weight="{weight}" fill="{fill}" '
            f'dominant-baseline="hanging">{escape(str(text))}</text>'
        )

    def rounded_rectangle(self, box, radius, fill=None, outline=None, width=1):
        self.native.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)
        x1, y1, x2, y2 = box
        SVG_COMMANDS.append(
            f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" rx="{radius}" '
            f'fill="{fill or "none"}" stroke="{outline or "none"}" stroke-width="{width}"/>'
        )

    def rectangle(self, box, fill=None, outline=None, width=1):
        self.native.rectangle(box, fill=fill, outline=outline, width=width)
        x1, y1, x2, y2 = box
        SVG_COMMANDS.append(
            f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" '
            f'fill="{fill or "none"}" stroke="{outline or "none"}" stroke-width="{width}"/>'
        )

    def ellipse(self, box, fill=None, outline=None, width=1):
        self.native.ellipse(box, fill=fill, outline=outline, width=width)
        x1, y1, x2, y2 = box
        SVG_COMMANDS.append(
            f'<ellipse cx="{(x1+x2)/2}" cy="{(y1+y2)/2}" rx="{(x2-x1)/2}" ry="{(y2-y1)/2}" '
            f'fill="{fill or "none"}" stroke="{outline or "none"}" stroke-width="{width}"/>'
        )

    def line(self, points, fill, width=1):
        self.native.line(points, fill=fill, width=width)
        if points and isinstance(points[0], (int, float)):
            points = list(zip(points[::2], points[1::2]))
        pts = " ".join(f"{p[0]},{p[1]}" for p in points)
        SVG_COMMANDS.append(f'<polyline points="{pts}" fill="none" stroke="{fill}" stroke-width="{width}"/>')

    def polygon(self, points, fill):
        self.native.polygon(points, fill=fill)
        pts = " ".join(f"{p[0]},{p[1]}" for p in points)
        SVG_COMMANDS.append(f'<polygon points="{pts}" fill="{fill}"/>')


def wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and draw.textlength(candidate, font=font) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def base(title: str, subtitle: str, idx: int, total: int = 7):
    SVG_COMMANDS.clear()
    im = Image.new("RGB", (W, H), BG)
    d = Draw(im)
    d.rounded_rectangle((90, 50, 190, 104), radius=20, fill=TEAL)
    d.text((111, 59), f"{idx:02d}/{total:02d}", font=SMALL, fill="white")
    d.text((220, 43), title, font=TITLE, fill=INK)
    d.text((95, 132), subtitle, font=SUBTITLE, fill=MUTED)
    d.line((95, 195, W - 95, 195), fill=LINE, width=3)
    return im, d


def card(d, x, y, w, h, title, body, fill, badge=None, body_font=REG):
    d.rounded_rectangle((x, y, x + w, y + h), radius=28, fill="white", outline=LINE, width=3)
    d.rounded_rectangle((x + 3, y + 3, x + w - 3, y + 105), radius=25, fill=fill)
    d.rectangle((x + 3, y + 78, x + w - 3, y + 105), fill=fill)
    tx = x + 28
    if badge:
        d.ellipse((tx, y + 25, tx + 54, y + 79), fill=TEAL)
        d.text((tx + 14, y + 31), str(badge), font=SMALL, fill="white")
        tx += 72
    title_lines = wrap(d, title, BOLD, w - (tx - x) - 28)
    ty = y + 24
    for line in title_lines[:2]:
        d.text((tx, ty), line, font=BOLD, fill=INK)
        ty += 39
    by = y + 130 + (len(title_lines) - 1) * 34
    for item in body:
        lines = wrap(d, item, body_font, w - 60)
        d.ellipse((x + 29, by + 9, x + 40, by + 20), fill=TEAL)
        for k, line in enumerate(lines):
            d.text((x + 54, by + k * 36), line, font=body_font, fill=MUTED)
        by += len(lines) * 36 + 18
    if by > y + h - 18:
        raise ValueError(f"Text overflow in card: {title!r} (ends at {by}, card ends {y+h})")


def arrow(d, start, end, label=None, color=TEAL):
    x1, y1 = start
    x2, y2 = end
    d.line((x1, y1, x2, y2), fill=color, width=9)
    import math
    angle = math.atan2(y2 - y1, x2 - x1)
    size = 24
    p1 = (x2, y2)
    p2 = (x2 - size * math.cos(angle - .5), y2 - size * math.sin(angle - .5))
    p3 = (x2 - size * math.cos(angle + .5), y2 - size * math.sin(angle + .5))
    d.polygon((p1, p2, p3), fill=color)
    if label:
        mx, my = (x1 + x2) // 2, (y1 + y2) // 2
        d.rounded_rectangle((mx - 98, my - 23, mx + 98, my + 20), radius=12, fill=BG)
        d.text((mx - 85, my - 17), label, font=SMALL, fill=INK)


def footer(d, text):
    d.line((95, 1470, W - 95, 1470), fill=LINE, width=2)
    lines = wrap(d, text, SMALL, W - 200)
    for i, line in enumerate(lines[:2]):
        d.text((100, 1490 + i * 31), line, font=SMALL, fill=MUTED)


def save(im, name):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    im.save(path, optimize=True)
    svg_name = name.removesuffix(".png") + ".svg"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
           f'viewBox="0 0 {W} {H}">\n<rect width="100%" height="100%" fill="{BG}"/>\n'
           + "\n".join(SVG_COMMANDS) + "\n</svg>\n")
    (OUT / svg_name).write_text(svg, encoding="utf-8")
    return path


def grid_cards(title, subtitle, idx, cards, footer_text, cols=3, y0=245, h=470):
    im, d = base(title, subtitle, idx)
    gap_x, gap_y = 38, 35
    margin, bottom = 95, 1415
    rows = (len(cards) + cols - 1) // cols
    card_w = (W - 2 * margin - (cols - 1) * gap_x) // cols
    card_h = min(h, (bottom - y0 - (rows - 1) * gap_y) // rows)
    for i, (head, body, fill) in enumerate(cards):
        row, col = divmod(i, cols)
        x = margin + col * (card_w + gap_x)
        y = y0 + row * (card_h + gap_y)
        card(d, x, y, card_w, card_h, head, body, fill, badge=i + 1)
    footer(d, footer_text)
    return im


def render_system():
    im, d = base("Peta struktur AEC", "Siapa yang menjalankan, memberi panduan, menyimpan memori, dan mengendalikan akses?", 1)
    boxes = [
        (95, 260, 500, 425, "Pengguna", ["Memberi tujuan, masalah, dan hasil yang diharapkan.", "Menentukan persetujuan bila tindakan memerlukannya."], PALETTE[2]),
        (685, 260, 500, 425, "Client aktif", ["Contoh: Codex CLI/VS Code atau Claude CLI.", "Coordinator pakai model sesi; client mengatur worker, alat, dan izin."], PALETTE[0]),
        (1275, 260, 500, 425, "AEC framework", ["core/: kebijakan.", "skills/: workflow.", "scripts/aec: CLI dan integrasi.", "Role native Codex/Claude + test runner."], PALETTE[1]),
        (1865, 260, 440, 425, "Proyek terpilih", ["AGENTS.md/CLAUDE.md dan Markdown kanonis.", "Kode, skema, dokumentasi, serta tes."], PALETTE[4]),
        (95, 850, 690, 420, "Tool + agent milik client", ["MCP, browser, desktop, image tools, atau worker native.", "User memilih model worker; izin tetap dari sesi client."], PALETTE[5]),
        (855, 850, 690, 420, "State AEC lokal", ["Config, registry, laporan, backup, dan ledger test-run.", "Chat memory memakai JSONL + transcript gzip lokal.", "Import berjalan sebagai worker sekali jalan."], PALETTE[6]),
        (1615, 850, 690, 420, "Graphify per proyek", ["Graph berada di storage eksternal AEC.", "Dibangun dari sumber terpilih; dipakai sebagai peta hubungan."], PALETTE[3]),
    ]
    for i, (x, y, w, h, head, body, fill) in enumerate(boxes):
        card(d, x, y, w, h, head, body, fill, badge=i + 1)
    arrow(d, (595, 470), (685, 470), "prompt")
    arrow(d, (1275, 470), (1185, 470))
    arrow(d, (1185, 600), (1275, 600), "hook", color=MUTED)
    arrow(d, (1275, 640), (1185, 640), "recall", color=TEAL)
    arrow(d, (1775, 470), (1865, 470), "konteks")
    arrow(d, (1950, 685), (1500, 850), "baca sumber terpilih", color=TEAL)
    arrow(d, (780, 590), (450, 850), "jika tersedia", color=MUTED)
    arrow(d, (1350, 685), (1200, 850), "AEC state", color=MUTED)
    footer(d, "AEC memberi workflow dan perintah. Client/OS yang aktif menentukan kemampuan, izin, tool, dan apakah skill benar-benar dimuat.")
    return im


def render_prompt():
    steps = [
        ("Pahami permintaan", ["Apa masalahnya?", "Apa hasil yang diinginkan?", "Apa bukti selesai?"], PALETTE[0]),
        ("Pilih proyek + Graphify", ["Tentukan root; baca aturan kontrol.", "Query graph proyek sebelum analisis.", "Verifikasi temuan dengan sumber."], PALETTE[1]),
        ("Siapkan memori", ["Jika proyek besar dan memori hilang: buat baseline terverifikasi.", "Jika read-only: simpan konteks di sesi."], PALETTE[2]),
        ("Route skill lokal", ["Baca instruksi dan memori kanonis sesudah Graphify.", "Pilih skill relevan sesuai intent dan urutan workflow."], PALETTE[3]),
        ("Preflight", ["Pastikan cakupan, bukti, izin, dan hal yang belum diketahui.", "Tanya hanya bila jawabannya mengubah tindakan."], PALETTE[4]),
        ("Koordinator membagi task", ["Coordinator pakai model sesi; user pilih model worker.", "Pilih solo, paralel independen, atau urutan dependency."], PALETTE[4]),
        ("Worker native", ["Maksimal tiga worker independen; scope dan izin tetap terbatas.", "Worker mengembalikan breakdown, usulan test, risiko, dan evidence."], PALETTE[0]),
        ("Test, sinkronkan, laporkan", ["Selesaikan task; jalankan focused test; fix/retest jika gagal.", "Update docs + Graphify; siapkan next task setelah lulus."], PALETTE[1]),
    ]
    im, d = base("Satu prompt sampai selesai", "Alur kerja menjaga fokus tujuan, memeriksa hasil, lalu menyimpan pengetahuan yang berguna.", 2)
    margin, gap, cw, ch, y1 = 95, 35, 525, 435, 255
    for i, (head, body, fill) in enumerate(steps):
        if i < 4:
            row, col = 0, i
        else:
            row, col = 1, 7 - i
        x, y = margin + col * (cw + gap), y1 + row * 520
        card(d, x, y, cw, ch, head, body, fill, badge=i + 1)
    for i in range(3):
        x = margin + i * (cw + gap)
        arrow(d, (x + cw + 5, y1 + 215), (x + cw + gap - 7, y1 + 215))
    arrow(d, (margin + 3 * (cw + gap) + cw // 2, y1 + ch + 12), (margin + 3 * (cw + gap) + cw // 2, y1 + 520 - 12))
    for col in (3, 2, 1):
        x = margin + col * (cw + gap)
        arrow(d, (x - 6, y1 + 520 + 215), (x - gap + 7, y1 + 520 + 215))
    footer(d, "Perubahan kecil dapat memakai alur ringan. AEC tidak menjanjikan satu kali jalan bila bukti, akses, atau izin belum cukup.")
    return im


def render_skills():
    cards = [
        ("Project + intent", ["Pahami prompt dan aturan proyek.", "Route lokal memberi maksimum lima kandidat; client mengonfirmasi."], PALETTE[0]),
        ("Skill proses", ["Discovery/design/planning sebelum implementasi bila berlaku.", "Debugging atau TDD sebelum perbaikan bila diwajibkan."], PALETTE[2]),
        ("Skill domain AEC", ["Requirements, architecture, implementation.", "Security/performance, UI, desktop, atau image bila relevan."], PALETTE[1]),
        ("Satu koordinator", ["Menjaga tujuan, cakupan, persetujuan, dan integrasi.", "Delegasi hanya untuk bagian independen dan bila client mendukung."], PALETTE[3]),
        ("QA & release", ["Cek bukti terhadap acceptance.", "Review dan release readiness bila cakupan memerlukannya."], PALETTE[4]),
        ("Kembali ke pengguna", ["Laporan singkat dengan bukti, hasil, dan limit.", "Urutan dipilih per tugas; bukan ranking global."], PALETTE[0]),
    ]
    im, d = base("Bagaimana skill dipilih", "Skill adalah alur instruksi yang dibaca oleh client; tidak semuanya dimuat untuk setiap prompt.", 3)
    margin, gap, cw, ch, y1 = 95, 38, 710, 500, 250
    for i, (head, body, fill) in enumerate(cards):
        row = 0 if i < 3 else 1
        col = i if i < 3 else 5 - i  # reverse the bottom row for a clear snake flow
        card(d, margin + col * (cw + gap), y1 + row * 560, cw, ch, head, body, fill, badge=i + 1)
    xs = [margin + i * (cw + gap) for i in range(3)]
    for i in range(2): arrow(d, (xs[i] + cw + 5, y1 + 250), (xs[i] + cw + gap - 7, y1 + 250))
    arrow(d, (xs[2] + cw // 2, y1 + ch + 10), (xs[2] + cw // 2, y1 + 560 - 10))
    for col in (2, 1):
        x = margin + col * (cw + gap)
        arrow(d, (x - 6, y1 + 560 + 250), (x - gap + 7, y1 + 560 + 250))
    footer(d, "Client tetap menentukan apakah skill terdeteksi dan dijalankan. AEC tidak mengubah urutan instalasi menjadi prioritas tetap.")
    return im


def render_memory():
    im, d = base("Memori proyek, chat lokal, dan graph", "Empat jenis pengetahuan punya tempat dan peran yang berbeda.", 4)
    card(d, 75, 285, 540, 900, "1 · Memori proyek", [
        "Lokasi: di repo proyek, mengikuti kebiasaan tim.",
        "Contoh: AGENTS.md / CLAUDE.md, PROJECT.md, STATUS.md, atau docs/PROJECT_INDEX.md.",
        "Menyimpan aturan pengguna, tujuan, keputusan, status, dan catatan handoff.",
        "Ini sumber kebenaran untuk proyek; AEC menjaga blok yang dikelolanya saja saat adopt."
    ], PALETTE[0], badge="P")
    card(d, 645, 285, 540, 900, "2 · AEC global", [
        "Lokasi: profil AEC/client pengguna.",
        "core/: kebijakan umum.",
        "skills/: workflow yang dibagikan antar proyek.",
        "registry/, installation/, reports/, backups/: state AEC berbasis file."
    ], PALETTE[1], badge="A")
    card(d, 1215, 285, 540, 900, "3 · Chat memory lokal", [
        "Opsional: arsip transkrip Codex dan Claude Code.",
        "JSONL + transcript gzip di data pengguna OS atau AEC_MEMORY_HOME.",
        "Keyword recall menyuntikkan konteks terbatas sebagai data tak tepercaya.",
        "Native compaction tetap dikendalikan oleh client."
    ], PALETTE[2], badge="C")
    card(d, 1785, 285, 540, 900, "4 · Graphify per proyek", [
        "Lokasi default: ~/.local/share/ai-engineering/graphs/",
        "Dengan XDG_DATA_HOME: <data-home>/ai-engineering/graphs/",
        "Setiap graf: <project-key>/graphify-out/.",
        "project-key: SHA-256 dari jalur kanonis proyek.",
        "Graphify membaca sumber terpilih, lalu --out menulis graf ke storage AEC.",
        "Graf adalah indeks hubungan, bukan pengganti aturan atau dokumentasi proyek."
    ], PALETTE[3], badge="G")
    footer(d, "Folder produk berisi memori proyek. Chat archive dan Graphify disimpan lokal di luar folder produk; Graphify tetap indeks, bukan sumber kebenaran.")
    return im


def render_sync():
    steps = [
        ("Perubahan dibuat", ["Fitur atau skema berubah.", "Pahami dampaknya pada kode, kontrak, dan dokumentasi."], PALETTE[0]),
        ("Periksa", ["Jalankan bukti yang relevan.", "Hanya perubahan terverifikasi yang disimpan sebagai fakta."], PALETTE[2]),
        ("Update memori", ["Perbarui dokumen kanonis dan status proyek.", "Catat keputusan, sumber, verifikasi, dan handoff."], PALETTE[1]),
        ("Pastikan graph", ["Jika belum ada: buat di storage eksternal AEC.", "Ikuti warning corpus dan pilih cakupan melalui alur native."], PALETTE[3]),
        ("Refresh terbatas", ["Update hanya sumber yang terdampak.", "Jangan scan proyek lain atau memasukkan secret."], PALETTE[4]),
        ("Query masalah inti", ["Tanyakan lagi masalah awal melalui graph.", "Periksa setiap klaim terhadap sumber proyek."], PALETTE[0]),
        ("Siap untuk sesi berikut", ["Memori memberi indeks dan status.", "Sesi berikutnya membaca ulang dan memvalidasi fakta."], PALETTE[1]),
    ]
    im, d = base("Saat fitur atau skema berubah", "Ini loop pemeliharaan setelah perubahan penting selesai diverifikasi.", 5)
    margin, gap, cw, ch, y1 = 95, 35, 525, 435, 255
    for i, (head, body, fill) in enumerate(steps):
        if i < 4: row, col = 0, i
        else: row, col = 1, 6 - i
        card(d, margin + col * (cw + gap), y1 + row * 520, cw, ch, head, body, fill, badge=i + 1)
    for i in range(3):
        x = margin + i * (cw + gap)
        arrow(d, (x + cw + 5, y1 + 215), (x + cw + gap - 7, y1 + 215))
    arrow(d, (margin + 3 * (cw + gap) + cw // 2, y1 + ch + 12), (margin + 3 * (cw + gap) + cw // 2, y1 + 520 - 12))
    for col in (2, 1, 0):
        x = margin + col * (cw + gap)
        if col:
            arrow(d, (x - 6, y1 + 520 + 215), (x - gap + 7, y1 + 520 + 215))
    footer(d, "Keamanan: Graphify mengecualikan file sensitif. Jangan kirim konten proyek ke API/model eksternal tanpa izin. Graf tidak menggantikan AGENTS.md/CLAUDE.md.")
    return im


def render_boundaries():
    cards = [
        ("AEC memberi panduan", ["Policy, skill, template, dan perintah lokal.", "Tidak otomatis menjadi daemon atau hook eksekusi."], PALETTE[0]),
        ("Client + OS memberi izin", ["Model/worker dipilih di kontrol native client.", "Sandbox, tools, login, dan approval tetap milik sesi."], PALETTE[2]),
        ("Proyek memberi aturan", ["AGENTS.md/CLAUDE.md dan dokumen kanonis punya prioritas proyek.", "Aturan khusus tidak boleh diam-diam diganti kebijakan global."], PALETTE[1]),
        ("Tool + native agent", ["Hanya jika client menyediakan dan mengizinkannya.", "Model berbeda tidak menambah tool atau izin worker."], PALETTE[3]),
        ("Data graph", ["Graf disimpan di sisi AEC, terpisah per proyek.", "Sumber dibatasi; output tidak masuk ke repo produk."], PALETTE[4]),
        ("Privasi", ["Jangan indeks secret/sensitive files.", "Tidak mengirim konten ke model/API lain tanpa otorisasi."], PALETTE[5]),
    ]
    return grid_cards("Batas keamanan dan kemampuan", "AEC membantu mengarahkan tindakan, tetapi tidak memperluas hak akses client.", 6, cards, "Jika akses atau penyimpanan eksternal terblokir, jelaskan buktinya dan berhenti pada batas itu. Jangan mengakali sandbox.", cols=3, h=500)


def render_cli():
    cards = [
        ("Setup & cek", ["setup / sync: instruksi, link, native worker roles.", "agents status/setup/remove: cek dan kelola role."], PALETTE[0]),
        ("Kenali proyek", ["scan PATH: baca terbatas, tidak menulis.", "init PATH: buat proyek baru dari template."], PALETTE[1]),
        ("Adopsi proyek", ["adopt PATH: tambah/refresh template terpilih.", "read-only / dry-run: tidak mengubah proyek."], PALETTE[2]),
        ("Kelola skill", ["skill add/update/remove: sumber, link, registry, backup.", "Skill eksternal divalidasi dan dibatasi pada folder terpilih."], PALETTE[3]),
        ("Kualitas & laporan", ["quality: bukti, skor, dan gate.", "audit/report: cek dan ringkas status."], PALETTE[4]),
        ("Pulihkan", ["backup/rollback: simpan dan pulihkan perubahan AEC yang didukung.", "Target luar batas atau manifest tidak aman ditolak."], PALETTE[5]),
        ("Test & cleanup", ["test run --cwd PATH -- CMD: proses tes terisolasi.", "Sisa proses milik tes ditutup sebelum hasil kembali."], PALETTE[6]),
    ]
    return grid_cards("Peta perintah AEC", "Setiap keluarga perintah punya target dan efek tulis yang berbeda.", 7, cards, "Periksa output perintah sebelum menganggap perubahan diterima. `scan` read-only; `init` dan `adopt` menulis hanya pada target yang dipilih.", cols=3, h=500)


def main():
    guides = [
        ("aec-guide-01-system-map.png", render_system),
        ("aec-guide-02-prompt-lifecycle.png", render_prompt),
        ("aec-guide-03-skill-routing.png", render_skills),
        ("aec-guide-04-memory-and-graph-storage.png", render_memory),
        ("aec-guide-05-feature-schema-sync.png", render_sync),
        ("aec-guide-06-security-boundaries.png", render_boundaries),
        ("aec-guide-07-cli-state-map.png", render_cli),
    ]
    for name, render in guides:
        path = save(render(), name)
        print(path)


if __name__ == "__main__":
    main()
