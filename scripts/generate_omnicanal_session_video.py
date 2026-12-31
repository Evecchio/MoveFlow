from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import scipy.io.wavfile as wavfile

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
ROOT = Path(r"c:\Projects\MonitTour")
SCRATCH = Path(r"C:\Users\eivec\.gemini\antigravity\brain\e2dc5a85-b217-47b0-9b51-96d5d68437d4\scratch")
CLIPS_DIR = SCRATCH / "scene_videos"
VOICE_DIR = SCRATCH / "voice_clips"
WORK_DIR = SCRATCH / "compose_work"
WORK_DIR.mkdir(parents=True, exist_ok=True)

OUT_MP4 = ROOT / "02_videos_y_demo" / "Monit_Tour_Sesion_Completa_Omnicanal.mp4"

W, H = 1920, 1080
FPS = 30

STAGES = [
    "1. Consulta",
    "2. 1ª Aprob.",
    "3. Presup.",
    "4. Despacho",
    "5. Chofer",
    "6. En curso",
    "7. Fin + KPI",
]

FONT_REG_PATH = r"C:\Windows\Fonts\segoeui.ttf"
FONT_BOLD_PATH = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_SEMI_PATH = r"C:\Windows\Fonts\seguisb.ttf"


def font(size: int, bold: bool = False, semi: bool = False) -> ImageFont.FreeTypeFont:
    p = FONT_BOLD_PATH if bold else (FONT_SEMI_PATH if semi else FONT_REG_PATH)
    return ImageFont.truetype(p, size)


def probe_duration(path: Path) -> float:
    proc = subprocess.run([FFMPEG, "-i", str(path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    for line in proc.stderr.splitlines():
        if "Duration:" in line:
            t = line.split("Duration:")[1].split(",")[0].strip()
            if t == "N/A":
                return 0.0
            h, m, s = t.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 0.0


def make_studio_bg() -> Image.Image:
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(0, 1, W)[None, :]
    r = 7 + 8 * (1 - y) + 6 * np.exp(-((x - 0.16) ** 2 + (y - 0.22) ** 2) / 0.12)
    g = 12 + 14 * (1 - y) + 22 * np.exp(-((x - 0.16) ** 2 + (y - 0.22) ** 2) / 0.12) + 14 * np.exp(-((x - 0.84) ** 2 + (y - 0.78) ** 2) / 0.14)
    b = 26 + 24 * (1 - y) + 20 * np.exp(-((x - 0.16) ** 2 + (y - 0.22) ** 2) / 0.12) + 30 * np.exp(-((x - 0.84) ** 2 + (y - 0.78) ** 2) / 0.14)
    arr = np.stack([np.clip(r, 0, 255), np.clip(g, 0, 255), np.clip(b, 0, 255)], axis=-1).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB").convert("RGBA")


BASE_BG = make_studio_bg()


def draw_hud(img: Image.Image, active_stages: list[int], done_until: int, badge_text: str, bottom_text: str) -> Image.Image:
    canvas = img.copy()
    draw = ImageDraw.Draw(canvas, "RGBA")

    # Top glass bar
    draw.rectangle([0, 0, W, 74], fill=(10, 17, 32, 236))
    draw.line([(0, 74), (W, 74)], fill=(51, 65, 85, 190), width=1)

    # Brand pill left
    draw.rounded_rectangle([24, 15, 68, 59], radius=10, fill=(34, 197, 94, 255))
    draw.text((33, 24), "MT", font=font(20, bold=True), fill=(5, 46, 22, 255))
    draw.text((80, 17), "Monit Tour", font=font(18, bold=True), fill=(248, 250, 252, 255))
    draw.text((80, 40), "Central Operativa 24/7", font=font(12, semi=True), fill=(148, 163, 184, 255))

    # 7-Stage pills
    start_x = 294
    pill_w = 162
    gap = 18
    for idx, label in enumerate(STAGES, start=1):
        px = start_x + (idx - 1) * (pill_w + gap)
        py = 18
        ph = 38
        is_active = idx in active_stages
        is_done = idx <= done_until and not is_active
        if is_active:
            fill = (34, 197, 94, 52)
            outline = (74, 222, 128, 255)
            txt_col = (240, 253, 244, 255)
        elif is_done:
            fill = (16, 185, 129, 24)
            outline = (34, 197, 94, 115)
            txt_col = (134, 239, 172, 225)
        else:
            fill = (30, 41, 59, 165)
            outline = (51, 65, 85, 170)
            txt_col = (148, 163, 184, 210)
        draw.rounded_rectangle([px, py, px + pill_w, py + ph], radius=19, fill=fill, outline=outline, width=2 if is_active else 1)
        bbox = draw.textbbox((0, 0), label, font=font(13, bold=is_active, semi=not is_active))
        tw = bbox[2] - bbox[0]
        draw.text((px + (pill_w - tw) / 2, py + 10), label, font=font(13, bold=is_active, semi=not is_active), fill=txt_col)
        if idx < len(STAGES):
            ax = px + pill_w + 3
            arrow_col = (56, 189, 248, 255) if (idx in active_stages or (idx + 1) in active_stages) else (71, 85, 105, 200)
            draw.text((ax, py + 7), "→", font=font(15, bold=True), fill=arrow_col)

    # Right view badge
    bw = 290
    bx = W - bw - 24
    draw.rounded_rectangle([bx, 19, bx + bw, 55], radius=18, fill=(14, 165, 233, 38), outline=(56, 189, 248, 190), width=1)
    bbox = draw.textbbox((0, 0), badge_text, font=font(13, bold=True))
    tw = bbox[2] - bbox[0]
    draw.text((bx + (bw - tw) / 2, 28), badge_text, font=font(13, bold=True), fill=(186, 230, 253, 255))

    # Bottom caption bar
    draw.rectangle([0, H - 54, W, H], fill=(10, 17, 32, 238))
    draw.line([(0, H - 54), (W, H - 54)], fill=(51, 65, 85, 185), width=1)
    bbox = draw.textbbox((0, 0), bottom_text, font=font(17, semi=True))
    tw = bbox[2] - bbox[0]
    draw.text(((W - tw) / 2, H - 39), bottom_text, font=font(17, semi=True), fill=(241, 245, 249, 255))
    return canvas


def draw_frame_shadow(canvas: Image.Image, box: tuple[int, int, int, int], radius: int = 20, shadow_alpha: int = 165):
    x1, y1, x2, y2 = box
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle([x1 - 4, y1 + 10, x2 + 4, y2 + 18], radius=radius + 4, fill=(0, 0, 0, shadow_alpha))
    sh = sh.filter(ImageFilter.GaussianBlur(16))
    canvas.alpha_composite(sh)


def draw_top_pill(draw: ImageDraw.ImageDraw, center_x: int, y: int, label: str, accent: str = "wa", min_w: int = 250):
    if accent == "tg":
        fill = (14, 165, 233, 46)
        outline = (56, 189, 248, 220)
        txt_col = (186, 230, 253, 255)
    elif accent == "crm":
        fill = (99, 102, 241, 38)
        outline = (129, 140, 248, 200)
        txt_col = (224, 231, 255, 255)
    else:  # wa
        fill = (34, 197, 94, 42)
        outline = (74, 222, 128, 210)
        txt_col = (187, 247, 208, 255)
    f = font(13, bold=True)
    bbox = draw.textbbox((0, 0), label, font=f)
    tw = bbox[2] - bbox[0]
    pw = max(min_w, tw + 34)
    lx = int(center_x - pw / 2)
    draw.rounded_rectangle([lx, y, lx + pw, y + 30], radius=15, fill=fill, outline=outline, width=1)
    draw.text((lx + (pw - tw) / 2, y + 6), label, font=f, fill=txt_col)


def draw_phone_bezel(canvas: Image.Image, sx: int, sy: int, sw: int, sh_h: int, top_label: str, accent: str = "wa", pad: int = 12):
    bx1, by1, bx2, by2 = sx - pad, sy - pad, sx + sw + pad, sy + sh_h + pad
    draw_frame_shadow(canvas, (bx1, by1, bx2, by2), radius=38, shadow_alpha=185)
    draw = ImageDraw.Draw(canvas, "RGBA")
    rim_col = (56, 189, 248, 210) if accent == "tg" else (100, 116, 139, 210)
    draw.rounded_rectangle([bx1, by1, bx2, by2], radius=38, fill=(22, 28, 42, 255), outline=rim_col, width=2)
    draw.rounded_rectangle([bx1 + 3, by1 + 3, bx2 - 3, by2 - 3], radius=35, fill=(8, 12, 22, 255), outline=(51, 65, 85, 180), width=1)
    draw.rounded_rectangle([sx, sy, sx + sw, sy + sh_h], radius=24, fill=(15, 23, 42, 255))
    if top_label:
        draw_top_pill(draw, (bx1 + bx2) // 2, by1 - 40, top_label, accent=accent, min_w=min(290, sw + 16))


def draw_phones_overlay(key: str, phones: list[tuple[int, int, int, int]]) -> Path:
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    for sx, sy, sw, sh_h in phones:
        # Subtle punch-hole camera dot + bottom gesture bar + inner glass rim
        cx = sx + sw // 2
        d.ellipse([cx - 6, sy + 7, cx + 6, sy + 19], fill=(5, 7, 12, 245))
        hw = 104
        hx = sx + (sw - hw) // 2
        d.rounded_rectangle([hx, sy + sh_h - 9, hx + hw, sy + sh_h - 5], radius=2, fill=(226, 232, 240, 135))
        d.rounded_rectangle([sx, sy, sx + sw, sy + sh_h], radius=22, outline=(148, 163, 184, 75), width=2)
    p = WORK_DIR / f"ov_{key}.png"
    ov.save(p)
    return p


def build_desktop_bg(scene_key: str, active: list[int], done_until: int, badge: str, caption: str) -> tuple[Path, tuple[int, int, int, int]]:
    canvas = draw_hud(BASE_BG, active, done_until, badge, caption)
    vw, vh = 1600, 890
    vx = (W - vw) // 2
    vy = 104
    draw_frame_shadow(canvas, (vx - 2, vy - 2, vx + vw + 2, vy + vh + 2), radius=16)
    d = ImageDraw.Draw(canvas, "RGBA")
    d.rounded_rectangle([vx - 2, vy - 2, vx + vw + 2, vy + vh + 2], radius=16, fill=(15, 23, 42, 255), outline=(71, 85, 105, 220), width=2)
    bg_path = WORK_DIR / f"bg_{scene_key}.png"
    canvas.convert("RGB").save(bg_path)
    return bg_path, (vx, vy, vw, vh)


def draw_bidir_icon(d: ImageDraw.ImageDraw, cx: int, cy: int, col: tuple[int, int, int, int]):
    # Top arrow pointing right
    y1 = cy - 5
    d.line([(cx - 8, y1), (cx + 7, y1)], fill=col, width=2)
    d.polygon([(cx + 9, y1), (cx + 3, y1 - 4), (cx + 3, y1 + 4)], fill=col)
    # Bottom arrow pointing left
    y2 = cy + 5
    d.line([(cx - 7, y2), (cx + 8, y2)], fill=col, width=2)
    d.polygon([(cx - 9, y2), (cx - 3, y2 - 4), (cx - 3, y2 + 4)], fill=col)


def draw_check_icon(d: ImageDraw.ImageDraw, x: int, y: int, col: tuple[int, int, int, int]):
    d.line([(x + 10, y + 19), (x + 16, y + 25), (x + 27, y + 12)], fill=col, width=3)


def build_dual_bg(
    scene_key: str,
    active: list[int],
    done_until: int,
    badge: str,
    caption: str,
    phone_label: str,
    phone_accent: str = "wa",
) -> tuple[Path, tuple[int, int, int, int], tuple[int, int, int, int], Path]:
    canvas = draw_hud(BASE_BG, active, done_until, badge, caption)
    sw, sh = 366, 794
    sx, sy = 72, 158
    draw_phone_bezel(canvas, sx, sy, sw, sh, phone_label, accent=phone_accent, pad=13)

    dw, dh = 1316, 822
    dx, dy = 532, 134
    draw_frame_shadow(canvas, (dx - 2, dy - 2, dx + dw + 2, dy + dh + 2), radius=16)
    d = ImageDraw.Draw(canvas, "RGBA")
    d.rounded_rectangle([dx - 2, dy - 2, dx + dw + 2, dy + dh + 2], radius=16, fill=(15, 23, 42, 255), outline=(71, 85, 105, 220), width=2)
    draw_top_pill(d, dx + dw // 2, dy - 38, "CENTRAL OPERATIVA 24/7  ·  PANEL SERGIO", accent="crm", min_w=360)

    # Bidirectional connector pill
    d.rounded_rectangle([463, 526, 511, 574], radius=24, fill=(34, 197, 94, 44), outline=(74, 222, 128, 220), width=2)
    draw_bidir_icon(d, 487, 550, (134, 239, 172, 255))

    bg_path = WORK_DIR / f"bg_{scene_key}.png"
    canvas.convert("RGB").save(bg_path)
    ov = draw_phones_overlay(scene_key, [(sx, sy, sw, sh)])
    return bg_path, (sx, sy, sw, sh), (dx, dy, dw, dh), ov


def build_triple_bg(
    scene_key: str,
    active: list[int],
    done_until: int,
    badge: str,
    caption: str,
    left_label: str,
    left_accent: str,
    right_label: str,
    right_accent: str,
) -> tuple[Path, tuple[int, int, int, int], tuple[int, int, int, int], tuple[int, int, int, int], Path]:
    canvas = draw_hud(BASE_BG, active, done_until, badge, caption)

    # Left phone (Passenger): 304x660
    lw, lh = 304, 660
    lx, ly = 38, 222
    draw_phone_bezel(canvas, lx, ly, lw, lh, left_label, accent=left_accent, pad=11)

    # Center Desktop CRM: 1112x696
    dw, dh = 1112, 696
    dx, dy = 404, 204
    draw_frame_shadow(canvas, (dx - 2, dy - 2, dx + dw + 2, dy + dh + 2), radius=16)
    d = ImageDraw.Draw(canvas, "RGBA")
    d.rounded_rectangle([dx - 2, dy - 2, dx + dw + 2, dy + dh + 2], radius=16, fill=(15, 23, 42, 255), outline=(71, 85, 105, 225), width=2)
    draw_top_pill(d, dx + dw // 2, dy - 40, "CENTRAL OPERATIVA 24/7  ·  TABLERO Y SEGUIMIENTO EN VIVO", accent="crm", min_w=460)

    # Right phone (Driver): 304x660
    rw, rh = 304, 660
    rx, ry = 1578, 222
    draw_phone_bezel(canvas, rx, ry, rw, rh, right_label, accent=right_accent, pad=11)

    # Left & Right bidirectional connectors
    d.rounded_rectangle([356, 530, 394, 568], radius=19, fill=(34, 197, 94, 44), outline=(74, 222, 128, 220), width=2)
    draw_bidir_icon(d, 375, 549, (134, 239, 172, 255))

    r_fill = (14, 165, 233, 44) if right_accent == "tg" else (34, 197, 94, 44)
    r_out = (56, 189, 248, 225) if right_accent == "tg" else (74, 222, 128, 220)
    r_txt = (186, 230, 253, 255) if right_accent == "tg" else (134, 239, 172, 255)
    d.rounded_rectangle([1526, 530, 1564, 568], radius=19, fill=r_fill, outline=r_out, width=2)
    draw_bidir_icon(d, 1545, 549, r_txt)

    bg_path = WORK_DIR / f"bg_{scene_key}.png"
    canvas.convert("RGB").save(bg_path)
    ov = draw_phones_overlay(scene_key, [(lx, ly, lw, lh), (rx, ry, rw, rh)])
    return bg_path, (lx, ly, lw, lh), (dx, dy, dw, dh), (rx, ry, rw, rh), ov


def build_mobile_showcase_bg(scene_key: str, active: list[int], done_until: int, badge: str, caption: str) -> tuple[Path, tuple[int, int, int, int], Path]:
    canvas = draw_hud(BASE_BG, active, done_until, badge, caption)
    d = ImageDraw.Draw(canvas, "RGBA")

    cx1, cy1, cx2, cy2 = 110, 170, 1030, 912
    draw_frame_shadow(canvas, (cx1, cy1, cx2, cy2), radius=24, shadow_alpha=150)
    d.rounded_rectangle([cx1, cy1, cx2, cy2], radius=24, fill=(18, 28, 48, 235), outline=(56, 189, 248, 125), width=2)
    d.rounded_rectangle([cx1 + 42, cy1 + 40, cx1 + 310, cy1 + 76], radius=18, fill=(34, 197, 94, 42), outline=(74, 222, 128, 195), width=1)
    d.text((cx1 + 60, cy1 + 48), "APP MÓVIL (PWA) DEL DUEÑO", font=font(14, bold=True), fill=(134, 239, 172, 255))

    d.text((cx1 + 42, cy1 + 102), "Toda la Central Operativa,\nen el bolsillo de Sergio", font=font(42, bold=True), fill=(248, 250, 252, 255))
    d.text((cx1 + 42, cy1 + 228), "Instalable en Android y iPhone con alertas Push reales.\nOperación completa de WhatsApp y Telegram desde un solo lugar.", font=font(20), fill=(148, 163, 184, 255))

    bullets = [
        ("Operación táctil por etapas", "Aprobá presupuestos y despachá choferes en 1 toque."),
        ("Chats unificados WA + TG", "Pausá la IA y respondé directo al pasajero desde tu celular."),
        ("Choferes por WhatsApp o Telegram", "Seguimiento en vivo de aceptación y las 4 etapas del viaje."),
        ("Tarifario y KPIs al instante", "Actualizá precios y consultá el Resumen Semanal donde estés."),
    ]
    by = cy1 + 324
    for title, desc in bullets:
        d.rounded_rectangle([cx1 + 42, by, cx1 + 78, by + 36], radius=10, fill=(34, 197, 94, 48), outline=(74, 222, 128, 200), width=1)
        draw_check_icon(d, cx1 + 42, by, (74, 222, 128, 255))
        d.text((cx1 + 96, by - 2), title, font=font(20, bold=True), fill=(241, 245, 249, 255))
        d.text((cx1 + 96, by + 27), desc, font=font(15), fill=(148, 163, 184, 255))
        by += 92

    sw, sh = 384, 832
    sx, sy = 1236, 136
    draw_phone_bezel(canvas, sx, sy, sw, sh, "PANEL CRM EN TU CELULAR", accent="crm", pad=13)
    bg_path = WORK_DIR / f"bg_{scene_key}.png"
    canvas.convert("RGB").save(bg_path)
    ov = draw_phones_overlay(scene_key, [(sx, sy, sw, sh)])
    return bg_path, (sx, sy, sw, sh), ov


def build_outro_image() -> Path:
    canvas = draw_hud(BASE_BG, [1, 2, 3, 4, 5, 6, 7], 7, "SESIÓN OMNICANAL", "Monit Tour · Central Operativa 24/7 — Clientes, Central y Choferes conectados en vivo")
    d = ImageDraw.Draw(canvas, "RGBA")

    title = "Monit Tour — Central Operativa 24/7"
    tb = d.textbbox((0, 0), title, font=font(50, bold=True))
    d.text(((W - (tb[2] - tb[0])) / 2, 146), title, font=font(50, bold=True), fill=(248, 250, 252, 255))

    sub = "WhatsApp + Telegram + Panel Web/Móvil · Clientes y Choferes sincronizados de punta a punta"
    sb = d.textbbox((0, 0), sub, font=font(23))
    d.text(((W - (sb[2] - sb[0])) / 2, 222), sub, font=font(23), fill=(125, 211, 252, 255))

    cards = [
        ("01", "Clientes WA y Telegram", "Atención 24/7 en ES/EN/PT + audios.\nVehículo y tarifa sin errores."),
        ("02", "Doble Control o Híbrido", "1ª aprobación de Sergio y pausa\nde IA para chat manual en vivo."),
        ("03", "Confirmación Simple", "El pasajero responde CONFIRMO\nen su WhatsApp o en @Monit_Tour_bot."),
        ("04", "Despacho Inteligente", "Recomendador de flota y re-asignación\nautomática si un chofer rechaza."),
        ("05", "Choferes WA + Telegram", "Ficha operativa con botones inline\no comandos ACEPTO / RECHAZO."),
        ("06", "4 Etapas + Vuelos EZE/AEP", "En camino · En puerta · A bordo · Fin\ncon avisos en vivo al pasajero."),
        ("07", "Reseñas y KPIs", "4–5 pts a Google Reviews, 1–3 alerta\nprivada y Resumen Semanal."),
    ]

    cw, ch = 392, 214
    gap = 28
    top_x0 = (W - (4 * cw + 3 * gap)) // 2
    bot_x0 = (W - (3 * cw + 2 * gap)) // 2

    for i, (num, head, body) in enumerate(cards):
        if i < 4:
            x = top_x0 + i * (cw + gap)
            y = 314
        else:
            x = bot_x0 + (i - 4) * (cw + gap)
            y = 564
        draw_frame_shadow(canvas, (x, y, x + cw, y + ch), radius=18, shadow_alpha=120)
        d.rounded_rectangle([x, y, x + cw, y + ch], radius=18, fill=(22, 32, 52, 240), outline=(56, 189, 248, 125), width=2)
        d.rounded_rectangle([x + 20, y + 20, x + 68, y + 52], radius=10, fill=(34, 197, 94, 48), outline=(74, 222, 128, 220), width=1)
        d.text((x + 31, y + 25), num, font=font(18, bold=True), fill=(134, 239, 172, 255))
        d.text((x + 80, y + 24), head, font=font(20, bold=True), fill=(248, 250, 252, 255))
        d.text((x + 20, y + 76), body, font=font(16), fill=(203, 213, 225, 255))

    foot = "Desarrollado por FVision para Monit Tour Buenos Aires"
    fb = d.textbbox((0, 0), foot, font=font(19, semi=True))
    d.text(((W - (fb[2] - fb[0])) / 2, 864), foot, font=font(19, semi=True), fill=(148, 163, 184, 255))

    out_p = WORK_DIR / "outro_card.png"
    canvas.convert("RGB").save(out_p)
    return out_p


def render_ambient_music(duration_sec: float, out_wav: Path):
    sr = 44100
    n = int(duration_sec * sr)
    t = np.linspace(0, duration_sec, n, dtype=np.float32)
    chords = [
        [220.0, 261.63, 329.63, 392.0, 493.88],
        [174.61, 220.0, 261.63, 329.63, 392.0],
        [130.81, 196.0, 246.94, 329.63, 392.0],
        [196.0, 246.94, 293.66, 329.63, 440.0],
    ]
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)
    chord_len = 6.0
    n_chords = int(math.ceil(duration_sec / chord_len))

    for ci in range(n_chords):
        freqs = chords[ci % len(chords)]
        i0 = int(ci * chord_len * sr)
        i1 = min(n, int((ci + 1) * chord_len * sr))
        seg_n = i1 - i0
        if seg_n <= 0:
            continue
        st = t[i0:i1] - ci * chord_len
        env = np.ones(seg_n, dtype=np.float32)
        fade = min(int(1.2 * sr), seg_n // 3)
        if fade > 0:
            env[:fade] = np.linspace(0, 1, fade, dtype=np.float32) ** 1.5
            env[-fade:] = np.linspace(1, 0, fade, dtype=np.float32) ** 1.5
        pad_l = np.zeros(seg_n, dtype=np.float32)
        pad_r = np.zeros(seg_n, dtype=np.float32)
        for fi, f in enumerate(freqs):
            detune = 1.0 + (0.002 if fi % 2 == 0 else -0.002)
            pad_l += 0.14 * np.sin(2 * np.pi * f * st)
            pad_r += 0.14 * np.sin(2 * np.pi * f * detune * st + 0.4)
        bass = 0.18 * np.sin(2 * np.pi * (freqs[0] / 2.0) * st) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.5 * st))
        left[i0:i1] += (pad_l + bass) * env
        right[i0:i1] += (pad_r + bass) * env

    mf = int(2.5 * sr)
    left[:mf] *= np.linspace(0, 1, mf, dtype=np.float32)
    right[:mf] *= np.linspace(0, 1, mf, dtype=np.float32)
    left[-mf:] *= np.linspace(1, 0, mf, dtype=np.float32)
    right[-mf:] *= np.linspace(1, 0, mf, dtype=np.float32)

    stereo = np.stack([left, right], axis=-1)
    stereo = np.clip(stereo * 0.08, -0.95, 0.95)
    wavfile.write(str(out_wav), sr, (stereo * 32767).astype(np.int16))


def resolve_clip(name: str) -> Path:
    for ext in (".mp4", ".webm", ".mkv"):
        p = CLIPS_DIR / f"{name}{ext}"
        if p.exists():
            return p
    raise FileNotFoundError(f"Clip no encontrado en {CLIPS_DIR}: {name}")


def fit_video_filter(src_path: Path, target_dur: float, tw: int, th: int) -> str:
    src_dur = probe_duration(src_path)
    if src_dur <= 0.1:
        src_dur = target_dur
    ratio = target_dur / src_dur
    pts = max(0.72, min(1.38, ratio))
    scaled_dur = src_dur * pts
    pad_extra = max(0.0, target_dur - scaled_dur + 0.4)
    return (
        f"setpts={pts:.4f}*PTS,"
        f"scale={tw}:{th}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={tw}:{th},"
        f"fps={FPS},"
        f"tpad=stop_mode=clone:stop_duration={pad_extra:.3f},"
        f"trim=duration={target_dur:.3f},setpts=PTS-STARTPTS"
    )


def render_desktop_scene(scene_key: str, desk_clip: str, voice_wav: Path, target_dur: float, active: list[int], done_until: int, badge: str, caption: str) -> Path:
    out_mp4 = WORK_DIR / f"scene_{scene_key}.mp4"
    if out_mp4.exists() and out_mp4.stat().st_size > 100_000:
        print(f"REUSING {scene_key}", flush=True)
        return out_mp4
    bg_path, (vx, vy, vw, vh) = build_desktop_bg(scene_key, active, done_until, badge, caption)
    src = resolve_clip(desk_clip)
    vf = fit_video_filter(src, target_dur, vw, vh)
    fc = f"[1:v]{vf}[vid];[0:v][vid]overlay={vx}:{vy}:shortest=1[vout]"
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-loop", "1", "-t", f"{target_dur:.3f}", "-i", str(bg_path),
        "-i", str(src),
        "-i", str(voice_wav),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "2:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-af", f"apad=whole_dur={target_dur:.3f}",
        "-t", f"{target_dur:.3f}",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    print(f"RENDERED DESKTOP {scene_key} ({target_dur:.2f}s)", flush=True)
    return out_mp4


def render_dual_scene(
    scene_key: str,
    phone_clip: str,
    desk_clip: str,
    voice_wav: Path,
    target_dur: float,
    active: list[int],
    done_until: int,
    badge: str,
    caption: str,
    phone_label: str,
    phone_accent: str = "wa",
) -> Path:
    out_mp4 = WORK_DIR / f"scene_{scene_key}.mp4"
    if out_mp4.exists() and out_mp4.stat().st_size > 100_000:
        print(f"REUSING {scene_key}", flush=True)
        return out_mp4
    bg_path, (sx, sy, sw, sh), (dx, dy, dw, dh), ov = build_dual_bg(
        scene_key, active, done_until, badge, caption, phone_label, phone_accent
    )
    m_src = resolve_clip(phone_clip)
    d_src = resolve_clip(desk_clip)
    mvf = fit_video_filter(m_src, target_dur, sw, sh)
    dvf = fit_video_filter(d_src, target_dur, dw, dh)
    fc = (
        f"[1:v]{mvf}[mob];"
        f"[2:v]{dvf}[desk];"
        f"[0:v][mob]overlay={sx}:{sy}[s1];"
        f"[s1][desk]overlay={dx}:{dy}[s2];"
        f"[s2][3:v]overlay=0:0:shortest=1[vout]"
    )
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-loop", "1", "-t", f"{target_dur:.3f}", "-i", str(bg_path),
        "-i", str(m_src),
        "-i", str(d_src),
        "-loop", "1", "-t", f"{target_dur:.3f}", "-i", str(ov),
        "-i", str(voice_wav),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "4:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-af", f"apad=whole_dur={target_dur:.3f}",
        "-t", f"{target_dur:.3f}",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    print(f"RENDERED DUAL {scene_key} ({target_dur:.2f}s)", flush=True)
    return out_mp4


def render_triple_scene(
    scene_key: str,
    left_clip: str,
    desk_clip: str,
    right_clip: str,
    voice_wav: Path,
    target_dur: float,
    active: list[int],
    done_until: int,
    badge: str,
    caption: str,
    left_label: str,
    left_accent: str,
    right_label: str,
    right_accent: str,
) -> Path:
    out_mp4 = WORK_DIR / f"scene_{scene_key}.mp4"
    if out_mp4.exists() and out_mp4.stat().st_size > 100_000:
        print(f"REUSING {scene_key}", flush=True)
        return out_mp4
    bg_path, (lx, ly, lw, lh), (dx, dy, dw, dh), (rx, ry, rw, rh), ov = build_triple_bg(
        scene_key, active, done_until, badge, caption, left_label, left_accent, right_label, right_accent
    )
    l_src = resolve_clip(left_clip)
    d_src = resolve_clip(desk_clip)
    r_src = resolve_clip(right_clip)
    lvf = fit_video_filter(l_src, target_dur, lw, lh)
    dvf = fit_video_filter(d_src, target_dur, dw, dh)
    rvf = fit_video_filter(r_src, target_dur, rw, rh)
    fc = (
        f"[1:v]{lvf}[lp];"
        f"[2:v]{dvf}[dk];"
        f"[3:v]{rvf}[rp];"
        f"[0:v][lp]overlay={lx}:{ly}[s1];"
        f"[s1][dk]overlay={dx}:{dy}[s2];"
        f"[s2][rp]overlay={rx}:{ry}[s3];"
        f"[s3][4:v]overlay=0:0:shortest=1[vout]"
    )
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-loop", "1", "-t", f"{target_dur:.3f}", "-i", str(bg_path),
        "-i", str(l_src),
        "-i", str(d_src),
        "-i", str(r_src),
        "-loop", "1", "-t", f"{target_dur:.3f}", "-i", str(ov),
        "-i", str(voice_wav),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "5:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-af", f"apad=whole_dur={target_dur:.3f}",
        "-t", f"{target_dur:.3f}",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    print(f"RENDERED TRIPLE {scene_key} ({target_dur:.2f}s)", flush=True)
    return out_mp4


def render_mobile_and_outro_scene(scene_key: str, mobile_clip: str, voice_wav: Path, target_dur: float) -> Path:
    """First ~62% shows Sergio's Mobile PWA live; last ~38% crossfades to Executive Summary Outro Card."""
    out_mp4 = WORK_DIR / f"scene_{scene_key}.mp4"
    if out_mp4.exists() and out_mp4.stat().st_size > 100_000:
        print(f"REUSING {scene_key}", flush=True)
        return out_mp4
    part1_dur = round(target_dur * 0.62, 3)
    part2_dur = round(target_dur - part1_dur, 3)

    bg_path, (sx, sy, sw, sh), ov = build_mobile_showcase_bg(
        scene_key, [1, 2, 3, 4, 5, 6, 7], 7, "PWA MÓVIL SERGIO",
        "VISTA MÓVIL  ·  Panel CRM adaptable como App en el celular de Sergio + Notificaciones Push"
    )
    m_src = resolve_clip(mobile_clip)
    outro_img = build_outro_image()

    mvf = fit_video_filter(m_src, part1_dur, sw, sh)
    fc = (
        f"[1:v]{mvf}[mob];"
        f"[0:v][mob]overlay={sx}:{sy}[s1];"
        f"[s1][2:v]overlay=0:0:shortest=1,fps={FPS},trim=duration={part1_dur:.3f},setpts=PTS-STARTPTS[v1];"
        f"[3:v]fps={FPS},trim=duration={part2_dur:.3f},setpts=PTS-STARTPTS,"
        f"fade=t=in:st=0:d=0.45,fade=t=out:st={max(0.4, part2_dur - 0.85):.3f}:d=0.85[v2];"
        f"[v1][v2]concat=n=2:v=1:a=0[vout]"
    )
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-loop", "1", "-t", f"{part1_dur:.3f}", "-i", str(bg_path),
        "-i", str(m_src),
        "-loop", "1", "-t", f"{part1_dur:.3f}", "-i", str(ov),
        "-loop", "1", "-t", f"{part2_dur:.3f}", "-i", str(outro_img),
        "-i", str(voice_wav),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "4:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-af", f"apad=whole_dur={target_dur:.3f}",
        "-t", f"{target_dur:.3f}",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    print(f"RENDERED MOBILE+OUTRO {scene_key} ({target_dur:.2f}s)", flush=True)
    return out_mp4


def main():
    manifest = json.loads((VOICE_DIR / "manifest.json").read_text(encoding="utf-8"))

    def dur(key: str, extra: float = 0.70) -> float:
        return round(float(manifest[key]["duration"]) + extra, 3)

    def wav(key: str) -> Path:
        return Path(manifest[key]["wav"])

    rendered: list[Path] = []

    rendered.append(render_desktop_scene(
        "01_intro", "01_desk", wav("01_intro"), dur("01_intro"),
        active=[], done_until=0, badge="PANEL CENTRAL 24/7",
        caption="INICIO  ·  Panel Privado de Sergio — WhatsApp, IA y Bot de Telegram conectados en tiempo real",
    ))

    rendered.append(render_dual_scene(
        "02_wa_inquiry", "02_wa_client", "02_desk", wav("02_wa_inquiry"), dur("02_wa_inquiry"),
        active=[1, 2], done_until=0, badge="WHATSAPP + CENTRAL",
        caption="ETAPA 1 → 2  ·  Consulta de pasajera en WhatsApp → asignación de Minivan y 1ª Aprobación de Sergio",
        phone_label="PASAJERA · WHATSAPP", phone_accent="wa",
    ))

    rendered.append(render_dual_scene(
        "03_approve_manual_chat", "03_wa_client", "03_desk", wav("03_approve_manual_chat"), dur("03_approve_manual_chat"),
        active=[2, 3, 4], done_until=1, badge="PAUSA IA + CHAT MANUAL",
        caption="ETAPA 2 → 4  ·  Presupuesto enviado · Sergio pausa la IA para responder en vivo y la pasajera envía CONFIRMO",
        phone_label="PASAJERA · WHATSAPP", phone_accent="wa",
    ))

    rendered.append(render_triple_scene(
        "04_wa_driver_reject", "04_wa_client", "04_desk", "04_wa_driver1", wav("04_wa_driver_reject"), dur("04_wa_driver_reject"),
        active=[4, 5], done_until=3, badge="VISTA TRIPLE · CHOFER WA",
        caption="ETAPA 4 ↔ 5  ·  Despacho a Chofer 1 por WhatsApp → responde RECHAZO → alerta y re-recomendación automática",
        left_label="PASAJERA · WHATSAPP", left_accent="wa",
        right_label="CHOFER 1 · WHATSAPP", right_accent="wa",
    ))

    rendered.append(render_triple_scene(
        "05_tg_driver_accept", "05_wa_client", "05_desk", "05_tg_driver2", wav("05_tg_driver_accept"), dur("05_tg_driver_accept"),
        active=[4, 5, 6], done_until=3, badge="VISTA TRIPLE · TELEGRAM REAL",
        caption="ETAPA 5 → 6  ·  Re-despacho a Chofer 2 en Telegram Real → toca 'Acepto' y la pasajera recibe auto y patente",
        left_label="PASAJERA · WHATSAPP", left_accent="wa",
        right_label="CHOFER 2 · TELEGRAM REAL", right_accent="tg",
    ))

    rendered.append(render_triple_scene(
        "06_live_trip_stages", "06_wa_client", "06_desk", "06_tg_driver2", wav("06_live_trip_stages"), dur("06_live_trip_stages"),
        active=[6], done_until=5, badge="4 ETAPAS EN VIVO",
        caption="ETAPA 6  ·  Chofer reporta 1·En camino, 2·En puerta y 3·A bordo en Telegram Real → avisos en vivo al WhatsApp",
        left_label="PASAJERA · WHATSAPP", left_accent="wa",
        right_label="CHOFER 2 · TELEGRAM REAL", right_accent="tg",
    ))

    rendered.append(render_triple_scene(
        "07_flights_and_ratings", "07_wa_client", "07_desk", "07_tg_driver2", wav("07_flights_and_ratings"), dur("07_flights_and_ratings"),
        active=[6, 7], done_until=5, badge="VUELOS + ENCUESTA 1 A 5",
        caption="ETAPA 6 → 7  ·  Demora de vuelo EZE · Chofer toca 4·Finalizado → nota 5 envía Google Reviews (1–3 alerta privada)",
        left_label="PASAJERA · WHATSAPP", left_accent="wa",
        right_label="CHOFER 2 · TELEGRAM REAL", right_accent="tg",
    ))

    rendered.append(render_dual_scene(
        "08_tg_client_and_pricing", "08_tg_client", "08_desk", wav("08_tg_client_and_pricing"), dur("08_tg_client_and_pricing"),
        active=[1, 3, 4], done_until=7, badge="CLIENTE EN TELEGRAM REAL",
        caption="TARIFAS EN VIVO + TELEGRAM  ·  Cambio de precio instantáneo y pasajero reservando directo en @Monit_Tour_bot",
        phone_label="PASAJERO · TELEGRAM REAL", phone_accent="tg",
    ))

    rendered.append(render_desktop_scene(
        "09_metrics_and_settings", "09_desk", wav("09_metrics_and_settings"), dur("09_metrics_and_settings"),
        active=[7], done_until=7, badge="KPIs Y AJUSTES",
        caption="CONTROL INTEGRAL  ·  Resumen Semanal ejecutivo · Interruptor de Central · Canales WA/TG y Lista Blanca QR",
    ))

    rendered.append(render_mobile_and_outro_scene(
        "10_mobile_pwa_and_outro", "10_mobile_pwa", wav("10_mobile_pwa_and_outro"), dur("10_mobile_pwa_and_outro", extra=1.6),
    ))

    total_dur = sum(probe_duration(p) for p in rendered)
    bgm_wav = WORK_DIR / "ambient_bgm.wav"
    render_ambient_music(total_dur + 1.0, bgm_wav)

    OUT_MP4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [FFMPEG, "-y", "-v", "error"]
    for p in rendered:
        cmd.extend(["-i", str(p)])
    cmd.extend(["-i", str(bgm_wav)])
    n = len(rendered)
    concat_in = "".join(f"[{i}:v][{i}:a]" for i in range(n))
    fc = (
        f"{concat_in}concat=n={n}:v=1:a=1[vcat][acat];"
        f"[acat]volume=1.0[va];[{n}:a]volume=0.85[ma];"
        f"[va][ma]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[aout]"
    )
    cmd.extend([
        "-filter_complex", fc,
        "-map", "[vcat]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-r", str(FPS), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-movflags", "+faststart",
        str(OUT_MP4),
    ])
    subprocess.run(cmd, check=True)
    final_dur = probe_duration(OUT_MP4)
    mb = OUT_MP4.stat().st_size / (1024 * 1024)
    print(f"FINAL_VIDEO_READY: {OUT_MP4} ({mb:.2f} MB, {final_dur:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
