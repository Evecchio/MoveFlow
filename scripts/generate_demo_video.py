from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import scipy.io.wavfile as wavfile

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
ROOT = Path(r"c:\Projects\MonitTour")
SCRATCH = Path(r"C:\Users\eivec\.gemini\antigravity\brain\711fbc9c-f6b2-40c3-9755-c89f5f91b882\scratch")
CLIPS_DIR = SCRATCH / "scene_videos"
VOICE_DIR = SCRATCH / "voice_clips"
WORK_DIR = SCRATCH / "compose_work"
WORK_DIR.mkdir(parents=True, exist_ok=True)
OUT_MP4 = ROOT / "02_videos_y_demo" / "Monit_Tour_Demo_Sistema_Completo.mp4"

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
    # Deep midnight navy base
    r = 7 + 8 * (1 - y) + 6 * np.exp(-((x - 0.18) ** 2 + (y - 0.22) ** 2) / 0.12)
    g = 12 + 14 * (1 - y) + 22 * np.exp(-((x - 0.18) ** 2 + (y - 0.22) ** 2) / 0.12) + 12 * np.exp(-((x - 0.85) ** 2 + (y - 0.8) ** 2) / 0.14)
    b = 26 + 24 * (1 - y) + 20 * np.exp(-((x - 0.18) ** 2 + (y - 0.22) ** 2) / 0.12) + 28 * np.exp(-((x - 0.85) ** 2 + (y - 0.8) ** 2) / 0.14)
    arr = np.stack([np.clip(r, 0, 255), np.clip(g, 0, 255), np.clip(b, 0, 255)], axis=-1).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB").convert("RGBA")


BASE_BG = make_studio_bg()


def draw_hud(img: Image.Image, active_stages: list[int], done_until: int, badge_text: str, bottom_text: str) -> Image.Image:
    canvas = img.copy()
    draw = ImageDraw.Draw(canvas, "RGBA")

    # Top glass bar
    draw.rectangle([0, 0, W, 76], fill=(10, 17, 32, 232))
    draw.line([(0, 76), (W, 76)], fill=(51, 65, 85, 190), width=1)

    # Brand pill left
    draw.rounded_rectangle([28, 16, 72, 60], radius=10, fill=(34, 197, 94, 255))
    draw.text((37, 25), "MT", font=font(20, bold=True), fill=(5, 46, 22, 255))
    draw.text((84, 18), "Monit Tour", font=font(18, bold=True), fill=(248, 250, 252, 255))
    draw.text((84, 41), "Central Operativa 24/7", font=font(12, semi=True), fill=(148, 163, 184, 255))

    # 7-Stage pills centered
    start_x = 305
    pill_w = 166
    gap = 20
    for idx, label in enumerate(STAGES, start=1):
        px = start_x + (idx - 1) * (pill_w + gap)
        py = 19
        ph = 38
        is_active = idx in active_stages
        is_done = idx <= done_until and not is_active
        if is_active:
            fill = (34, 197, 94, 48)
            outline = (74, 222, 128, 255)
            txt_col = (240, 253, 244, 255)
        elif is_done:
            fill = (16, 185, 129, 22)
            outline = (34, 197, 94, 110)
            txt_col = (134, 239, 172, 220)
        else:
            fill = (30, 41, 59, 165)
            outline = (51, 65, 85, 170)
            txt_col = (148, 163, 184, 210)
        draw.rounded_rectangle([px, py, px + pill_w, py + ph], radius=19, fill=fill, outline=outline, width=2 if is_active else 1)
        bbox = draw.textbbox((0, 0), label, font=font(14, bold=is_active, semi=not is_active))
        tw = bbox[2] - bbox[0]
        draw.text((px + (pill_w - tw) / 2, py + 9), label, font=font(14, bold=is_active, semi=not is_active), fill=txt_col)
        if idx < len(STAGES):
            ax = px + pill_w + 4
            arrow_col = (56, 189, 248, 255) if (idx in active_stages or (idx + 1) in active_stages) else (71, 85, 105, 200)
            draw.text((ax, py + 7), "→", font=font(16, bold=True), fill=arrow_col)

    # Right view badge
    bw = 250
    bx = W - bw - 28
    draw.rounded_rectangle([bx, 20, bx + bw, 56], radius=18, fill=(14, 165, 233, 35), outline=(56, 189, 248, 180), width=1)
    bbox = draw.textbbox((0, 0), badge_text, font=font(14, bold=True))
    tw = bbox[2] - bbox[0]
    draw.text((bx + (bw - tw) / 2, 28), badge_text, font=font(14, bold=True), fill=(186, 230, 253, 255))

    # Bottom caption pill
    draw.rectangle([0, H - 56, W, H], fill=(10, 17, 32, 235))
    draw.line([(0, H - 56), (W, H - 56)], fill=(51, 65, 85, 180), width=1)
    bbox = draw.textbbox((0, 0), bottom_text, font=font(18, semi=True))
    tw = bbox[2] - bbox[0]
    draw.text(((W - tw) / 2, H - 41), bottom_text, font=font(18, semi=True), fill=(241, 245, 249, 255))
    return canvas


def draw_frame_shadow(canvas: Image.Image, box: tuple[int, int, int, int], radius: int = 20, shadow_alpha: int = 165):
    x1, y1, x2, y2 = box
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle([x1 - 4, y1 + 10, x2 + 4, y2 + 18], radius=radius + 4, fill=(0, 0, 0, shadow_alpha))
    sh = sh.filter(ImageFilter.GaussianBlur(18))
    canvas.alpha_composite(sh)


def draw_phone_bezel(canvas: Image.Image, sx: int, sy: int, sw: int, sh_h: int, top_label: str):
    pad = 14
    bx1, by1, bx2, by2 = sx - pad, sy - pad, sx + sw + pad, sy + sh_h + pad
    draw_frame_shadow(canvas, (bx1, by1, bx2, by2), radius=46, shadow_alpha=190)
    draw = ImageDraw.Draw(canvas, "RGBA")
    # Titanium dark phone body
    draw.rounded_rectangle([bx1, by1, bx2, by2], radius=44, fill=(22, 28, 42, 255), outline=(100, 116, 139, 210), width=3)
    draw.rounded_rectangle([bx1 + 4, by1 + 4, bx2 - 4, by2 - 4], radius=40, fill=(8, 12, 22, 255), outline=(51, 65, 85, 180), width=1)
    # Screen cutout indicator (will be overlaid with live video)
    draw.rounded_rectangle([sx, sy, sx + sw, sy + sh_h], radius=30, fill=(15, 23, 42, 255))
    # Top label pill above phone
    if top_label:
        lw = 290
        lx = int((bx1 + bx2) / 2 - lw / 2)
        ly = by1 - 42
        draw.rounded_rectangle([lx, ly, lx + lw, ly + 30], radius=15, fill=(34, 197, 94, 38), outline=(74, 222, 128, 190), width=1)
        bbox = draw.textbbox((0, 0), top_label, font=font(13, bold=True))
        tw = bbox[2] - bbox[0]
        draw.text((lx + (lw - tw) / 2, ly + 6), top_label, font=font(13, bold=True), fill=(187, 247, 208, 255))


def draw_phone_dynamic_island_overlay(sx: int, sy: int, sw: int, sh_h: int) -> Path:
    """Transparent PNG with Dynamic Island + crisp inner bezel highlight placed ON TOP of mobile video."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Dynamic Island pill
    iw, ih = 104, 24
    ix = sx + (sw - iw) // 2
    iy = sy + 10
    d.rounded_rectangle([ix, iy, ix + iw, iy + ih], radius=12, fill=(5, 7, 12, 255))
    # Home indicator bar at bottom
    hw = 120
    hx = sx + (sw - hw) // 2
    d.rounded_rectangle([hx, sy + sh_h - 11, hx + hw, sy + sh_h - 6], radius=3, fill=(226, 232, 240, 140))
    # Subtle glass rim
    d.rounded_rectangle([sx, sy, sx + sw, sy + sh_h], radius=28, outline=(148, 163, 184, 70), width=2)
    p = WORK_DIR / f"island_{sx}_{sy}_{sw}.png"
    ov.save(p)
    return p


def build_desktop_bg(scene_key: str, active: list[int], done_until: int, badge: str, caption: str) -> tuple[Path, tuple[int, int, int, int]]:
    canvas = draw_hud(BASE_BG, active, done_until, badge, caption)
    # Browser window box: 1620x912 centered
    vw, vh = 1620, 912
    vx = (W - vw) // 2
    vy = 94
    draw_frame_shadow(canvas, (vx - 2, vy - 2, vx + vw + 2, vy + vh + 2), radius=16)
    d = ImageDraw.Draw(canvas, "RGBA")
    d.rounded_rectangle([vx - 2, vy - 2, vx + vw + 2, vy + vh + 2], radius=16, fill=(15, 23, 42, 255), outline=(71, 85, 105, 220), width=2)
    bg_path = WORK_DIR / f"bg_{scene_key}.png"
    canvas.convert("RGB").save(bg_path)
    return bg_path, (vx, vy, vw, vh)


def build_split_bg(scene_key: str, active: list[int], done_until: int, badge: str, caption: str, phone_label: str) -> tuple[Path, tuple[int, int, int, int], tuple[int, int, int, int], Path]:
    canvas = draw_hud(BASE_BG, active, done_until, badge, caption)
    # Left phone screen: 370x800
    sw, sh = 370, 800
    sx, sy = 76, 152
    draw_phone_bezel(canvas, sx, sy, sw, sh, phone_label)

    # Right desktop window: 1320x846
    dw, dh = 1320, 846
    dx, dy = 532, 118
    draw_frame_shadow(canvas, (dx - 2, dy - 2, dx + dw + 2, dy + dh + 2), radius=16)
    d = ImageDraw.Draw(canvas, "RGBA")
    d.rounded_rectangle([dx - 2, dy - 2, dx + dw + 2, dy + dh + 2], radius=16, fill=(15, 23, 42, 255), outline=(71, 85, 105, 220), width=2)

    # Connector arrow between phone and desktop
    d.rounded_rectangle([470, 518, 518, 566], radius=24, fill=(34, 197, 94, 42), outline=(74, 222, 128, 220), width=2)
    d.text((483, 526), "→", font=font(24, bold=True), fill=(134, 239, 172, 255))

    bg_path = WORK_DIR / f"bg_{scene_key}.png"
    canvas.convert("RGB").save(bg_path)
    island = draw_phone_dynamic_island_overlay(sx, sy, sw, sh)
    return bg_path, (sx, sy, sw, sh), (dx, dy, dw, dh), island


def build_mobile_showcase_bg(scene_key: str, active: list[int], done_until: int, badge: str, caption: str) -> tuple[Path, tuple[int, int, int, int], Path]:
    canvas = draw_hud(BASE_BG, active, done_until, badge, caption)
    d = ImageDraw.Draw(canvas, "RGBA")

    # Left executive feature card
    cx1, cy1, cx2, cy2 = 110, 175, 1020, 910
    draw_frame_shadow(canvas, (cx1, cy1, cx2, cy2), radius=24, shadow_alpha=150)
    d.rounded_rectangle([cx1, cy1, cx2, cy2], radius=24, fill=(18, 28, 48, 235), outline=(56, 189, 248, 120), width=2)
    d.rounded_rectangle([cx1 + 42, cy1 + 42, cx1 + 290, cy1 + 78], radius=18, fill=(34, 197, 94, 38), outline=(74, 222, 128, 190), width=1)
    d.text((cx1 + 62, cy1 + 50), "EXPERIENCIA MÓVIL REAL", font=font(15, bold=True), fill=(134, 239, 172, 255))

    d.text((cx1 + 42, cy1 + 106), "Tu Central Operativa,\nsiempre en el bolsillo", font=font(44, bold=True), fill=(248, 250, 252, 255))
    d.text((cx1 + 42, cy1 + 236), "El mismo Panel CRM se adapta en tiempo real a tu teléfono\nsin instalar aplicaciones pesadas.", font=font(21), fill=(148, 163, 184, 255))

    bullets = [
        ("Tablero Kanban táctil", "Deslizá por las 7 etapas y aprobá presupuestos en 1 toque."),
        ("Bandeja en Vivo unificada", "Pausá la IA y respondé directo a WhatsApp o Web desde el celular."),
        ("Lista de Precios responsive", "Tarifario en tarjetas claras con actualización instantánea."),
        ("Despacho y seguimiento", "Asigná choferes y dispará alertas de demora desde cualquier lugar."),
    ]
    by = cy1 + 330
    for title, desc in bullets:
        d.rounded_rectangle([cx1 + 42, by, cx1 + 78, by + 36], radius=10, fill=(34, 197, 94, 48), outline=(74, 222, 128, 200), width=1)
        d.text((cx1 + 52, by + 5), "✓", font=font(20, bold=True), fill=(74, 222, 128, 255))
        d.text((cx1 + 96, by - 2), title, font=font(21, bold=True), fill=(241, 245, 249, 255))
        d.text((cx1 + 96, by + 28), desc, font=font(16), fill=(148, 163, 184, 255))
        by += 92

    # Right phone: 394x852
    sw, sh = 394, 852
    sx, sy = 1230, 126
    draw_phone_bezel(canvas, sx, sy, sw, sh, "PANEL CRM EN TU CELULAR")
    bg_path = WORK_DIR / f"bg_{scene_key}.png"
    canvas.convert("RGB").save(bg_path)
    island = draw_phone_dynamic_island_overlay(sx, sy, sw, sh)
    return bg_path, (sx, sy, sw, sh), island


def build_outro_image() -> Path:
    canvas = draw_hud(BASE_BG, [1, 2, 3, 4, 5, 6, 7], 7, "CIRCUITO COMPLETO", "Monit Tour · Central Operativa 24/7 — Lista para operar en Desktop y Móvil")
    d = ImageDraw.Draw(canvas, "RGBA")

    title = "Monit Tour — Central Operativa 24/7"
    tb = d.textbbox((0, 0), title, font=font(52, bold=True))
    d.text(((W - (tb[2] - tb[0])) / 2, 155), title, font=font(52, bold=True), fill=(248, 250, 252, 255))

    sub = "Todo el proceso conectado en tiempo real · Desktop + Móvil + WhatsApp + Telegram"
    sb = d.textbbox((0, 0), sub, font=font(24))
    d.text(((W - (sb[2] - sb[0])) / 2, 232), sub, font=font(24), fill=(125, 211, 252, 255))

    cards = [
        ("01", "Nueva consulta 24/7", "WhatsApp y Web en ES/EN/PT + audios.\nVehículo y tarifa exactos sin errores."),
        ("02", "1ª Aprobación Sergio", "Doble control total o modo híbrido.\nAprobás o ajustás en 1 clic."),
        ("03", "Presupuesto enviado", "El pasajero recibe el importe y\nresponde CONFIRMO desde su celular."),
        ("04", "2ª Conf. y Despacho", "Chofer recomendado listo para asignar\nrecién cuando el pasajero confirma."),
        ("05", "Aceptación en Telegram", "El chofer acepta en su celular y el\npasajero recibe auto y patente."),
        ("06", "En curso + Vuelos", "Recordatorios 24h/3h y alertas de\ndemora de vuelo en EZE / AEP."),
        ("07", "Finalizada + KPIs", "Oferta de vuelta 48h, calificación\n1–5 y Resumen Semanal automático."),
    ]

    # Top row: 4 cards, Bottom row: 3 cards centered
    cw, ch = 390, 215
    gap = 28
    top_x0 = (W - (4 * cw + 3 * gap)) // 2
    bot_x0 = (W - (3 * cw + 2 * gap)) // 2

    for i, (num, head, body) in enumerate(cards):
        if i < 4:
            x = top_x0 + i * (cw + gap)
            y = 320
        else:
            x = bot_x0 + (i - 4) * (cw + gap)
            y = 570
        draw_frame_shadow(canvas, (x, y, x + cw, y + ch), radius=18, shadow_alpha=120)
        d.rounded_rectangle([x, y, x + cw, y + ch], radius=18, fill=(22, 32, 52, 240), outline=(56, 189, 248, 120), width=2)
        d.rounded_rectangle([x + 22, y + 22, x + 70, y + 54], radius=10, fill=(34, 197, 94, 48), outline=(74, 222, 128, 220), width=1)
        d.text((x + 33, y + 27), num, font=font(18, bold=True), fill=(134, 239, 172, 255))
        d.text((x + 84, y + 26), head, font=font(21, bold=True), fill=(248, 250, 252, 255))
        d.text((x + 22, y + 78), body, font=font(17), fill=(203, 213, 225, 255))

    foot = "Desarrollado por FVision para Monit Tour Buenos Aires"
    fb = d.textbbox((0, 0), foot, font=font(20, semi=True))
    d.text(((W - (fb[2] - fb[0])) / 2, 870), foot, font=font(20, semi=True), fill=(148, 163, 184, 255))

    out_p = WORK_DIR / "outro_card.png"
    canvas.convert("RGB").save(out_p)
    return out_p


def render_ambient_music(duration_sec: float, out_wav: Path):
    """Synthesize a clean, warm, unobtrusive corporate ambient pad bed (44.1kHz stereo)."""
    sr = 44100
    n = int(duration_sec * sr)
    t = np.linspace(0, duration_sec, n, dtype=np.float32)

    # Warm chord progression: Am9 -> Fmaj7 -> Cmaj7 -> G6 (each chord 6 seconds)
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
        # Smooth cosine crossfade envelope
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
        # Subtle warm bass pulse
        bass = 0.18 * np.sin(2 * np.pi * (freqs[0] / 2.0) * st) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.5 * st))
        left[i0:i1] += (pad_l + bass) * env
        right[i0:i1] += (pad_r + bass) * env

    # Master fade in/out
    mf = int(2.5 * sr)
    left[:mf] *= np.linspace(0, 1, mf, dtype=np.float32)
    right[:mf] *= np.linspace(0, 1, mf, dtype=np.float32)
    left[-mf:] *= np.linspace(1, 0, mf, dtype=np.float32)
    right[-mf:] *= np.linspace(1, 0, mf, dtype=np.float32)

    stereo = np.stack([left, right], axis=-1)
    stereo = np.clip(stereo * 0.085, -0.95, 0.95)  # Subtle background bed (~ -22 dB)
    wavfile.write(str(out_wav), sr, (stereo * 32767).astype(np.int16))


def fit_video_filter(src_path: Path, target_dur: float, tw: int, th: int, crop_mobile_quadrant: bool = False) -> str:
    src_dur = probe_duration(src_path)
    if src_dur <= 0.1:
        src_dur = target_dur
    ratio = target_dur / src_dur
    # Clamp natural speed adjustment to [0.80, 1.35]; pad end cleanly if still shorter
    pts = max(0.80, min(1.35, ratio))
    scaled_dur = src_dur * pts
    pad_extra = max(0.0, target_dur - scaled_dur + 0.3)
    crop_prefix = "crop=iw/2:ih/2:0:0," if crop_mobile_quadrant else ""
    return (
        f"setpts={pts:.4f}*PTS,"
        f"{crop_prefix}"
        f"scale={tw}:{th}:flags=lanczos,"
        f"fps={FPS},"
        f"tpad=stop_mode=clone:stop_duration={pad_extra:.3f},"
        f"trim=duration={target_dur:.3f},setpts=PTS-STARTPTS"
    )


def render_scene_desktop(scene_key: str, clip_name: str, voice_wav: Path, target_dur: float, active: list[int], done_until: int, badge: str, caption: str) -> Path:
    out_mp4 = WORK_DIR / f"scene_{scene_key}.mp4"
    if out_mp4.exists() and out_mp4.stat().st_size > 100_000:
        print(f"REUSING DESKTOP SCENE {scene_key}", flush=True)
        return out_mp4
    bg_path, (vx, vy, vw, vh) = build_desktop_bg(scene_key, active, done_until, badge, caption)
    src = CLIPS_DIR / f"{clip_name}.webm"
    vf = fit_video_filter(src, target_dur, vw, vh)
    fc = f"[1:v]{vf}[vid];[0:v][vid]overlay={vx}:{vy}:shortest=1[vout]"
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-loop", "1", "-t", f"{target_dur:.3f}", "-i", str(bg_path),
        "-i", str(src),
        "-i", str(voice_wav),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "2:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-af", f"apad=whole_dur={target_dur:.3f}",
        "-t", f"{target_dur:.3f}",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    print(f"RENDERED SCENE {scene_key} ({target_dur:.2f}s)", flush=True)
    return out_mp4


def render_scene_split(scene_key: str, mobile_clip: str, desktop_clip: str, voice_wav: Path, target_dur: float, active: list[int], done_until: int, badge: str, caption: str, phone_label: str) -> Path:
    bg_path, (sx, sy, sw, sh), (dx, dy, dw, dh), island = build_split_bg(scene_key, active, done_until, badge, caption, phone_label)
    m_src = CLIPS_DIR / f"{mobile_clip}.webm"
    d_src = CLIPS_DIR / f"{desktop_clip}.webm"
    out_mp4 = WORK_DIR / f"scene_{scene_key}.mp4"
    mvf = fit_video_filter(m_src, target_dur, sw, sh, crop_mobile_quadrant=True)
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
        "-loop", "1", "-t", f"{target_dur:.3f}", "-i", str(island),
        "-i", str(voice_wav),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "4:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-af", f"apad=whole_dur={target_dur:.3f}",
        "-t", f"{target_dur:.3f}",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    print(f"RENDERED SPLIT SCENE {scene_key} ({target_dur:.2f}s)", flush=True)
    return out_mp4


def render_scene_mobile_showcase(scene_key: str, mobile_clip: str, voice_wav: Path, target_dur: float, active: list[int], done_until: int, badge: str, caption: str) -> Path:
    bg_path, (sx, sy, sw, sh), island = build_mobile_showcase_bg(scene_key, active, done_until, badge, caption)
    m_src = CLIPS_DIR / f"{mobile_clip}.webm"
    out_mp4 = WORK_DIR / f"scene_{scene_key}.mp4"
    mvf = fit_video_filter(m_src, target_dur, sw, sh, crop_mobile_quadrant=True)
    fc = f"[1:v]{mvf}[mob];[0:v][mob]overlay={sx}:{sy}[s1];[s1][2:v]overlay=0:0:shortest=1[vout]"
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-loop", "1", "-t", f"{target_dur:.3f}", "-i", str(bg_path),
        "-i", str(m_src),
        "-loop", "1", "-t", f"{target_dur:.3f}", "-i", str(island),
        "-i", str(voice_wav),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "3:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-af", f"apad=whole_dur={target_dur:.3f}",
        "-t", f"{target_dur:.3f}",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    print(f"RENDERED MOBILE SHOWCASE {scene_key} ({target_dur:.2f}s)", flush=True)
    return out_mp4


def render_scene_outro(scene_key: str, voice_wav: Path, target_dur: float) -> Path:
    out_mp4 = WORK_DIR / f"scene_{scene_key}.mp4"
    if out_mp4.exists() and out_mp4.stat().st_size > 100_000:
        print(f"REUSING OUTRO SCENE {scene_key}", flush=True)
        return out_mp4
    card = build_outro_image()
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-loop", "1", "-t", f"{target_dur:.3f}", "-i", str(card),
        "-i", str(voice_wav),
        "-vf", f"fps={FPS},fade=t=in:st=0:d=0.4,fade=t=out:st={max(0.5, target_dur - 0.8):.3f}:d=0.8",
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-af", f"apad=whole_dur={target_dur:.3f}",
        "-t", f"{target_dur:.3f}",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    print(f"RENDERED OUTRO {scene_key} ({target_dur:.2f}s)", flush=True)
    return out_mp4


def main():
    manifest = json.loads((VOICE_DIR / "manifest.json").read_text(encoding="utf-8"))

    def dur(key: str) -> float:
        return round(float(manifest[key]["duration"]) + 0.65, 3)

    def wav(key: str) -> Path:
        return Path(manifest[key]["wav"])

    rendered: list[Path] = []
    rendered.append(render_scene_desktop(
        "01_intro", "01_intro_desktop", wav("01_intro"), dur("01_intro"),
        active=[], done_until=0, badge="PANEL PRIVADO",
        caption="INICIO  ·  Ingreso al Panel Privado de Sergio — WhatsApp, Telegram y Web unificados",
    ))
    rendered.append(render_scene_split(
        "02_stage1_mobile_inquiry", "02_mobile_passenger", "02_desktop_crm", wav("02_stage1_mobile_inquiry"), dur("02_stage1_mobile_inquiry"),
        active=[1], done_until=0, badge="MÓVIL + PANEL CRM",
        caption="ETAPA 1  ·  Nueva consulta en el celular del pasajero → vehículo y tarifa exactos al instante",
        phone_label="CELULAR DEL PASAJERO",
    ))
    rendered.append(render_scene_desktop(
        "03_stage2_to_3_approve", "03_approve_desktop", wav("03_stage2_to_3_approve"), dur("03_stage2_to_3_approve"),
        active=[2, 3], done_until=1, badge="TABLERO KANBAN",
        caption="ETAPA 2 → 3  ·  1ª Aprobación de Sergio (aprobar/ajustar en 1 clic) → Presupuesto enviado",
    ))
    rendered.append(render_scene_split(
        "04_stage3_to_4_confirm_dispatch", "04_mobile_confirm", "04_desktop_dispatch", wav("04_stage3_to_4_confirm_dispatch"), dur("04_stage3_to_4_confirm_dispatch"),
        active=[3, 4], done_until=2, badge="MÓVIL + PANEL CRM",
        caption="ETAPA 3 → 4  ·  El pasajero responde CONFIRMO → 2ª Confirmación y Despacho de chofer",
        phone_label="CONFIRMACIÓN PASAJERO",
    ))
    rendered.append(render_scene_split(
        "05_stage5_driver_telegram", "05_mobile_telegram", "05_desktop_driver_accept", wav("05_stage5_driver_telegram"), dur("05_stage5_driver_telegram"),
        active=[5, 6], done_until=4, badge="TELEGRAM + PANEL",
        caption="ETAPA 5 → 6  ·  El chofer acepta en Telegram → pasa a En curso y se notifica auto y patente",
        phone_label="TELEGRAM DEL CHOFER",
    ))
    rendered.append(render_scene_desktop(
        "06_stage6_en_curso_ops", "06_ops_desktop", wav("06_stage6_en_curso_ops"), dur("06_stage6_en_curso_ops"),
        active=[6], done_until=5, badge="CHOFERES Y VUELOS",
        caption="ETAPA 6  ·  Viaje En curso — Recordatorios 24h / 3h y alerta de demora de vuelo EZE / AEP",
    ))
    rendered.append(render_scene_desktop(
        "07_stage7_final_metrics", "07_metrics_desktop", wav("07_stage7_final_metrics"), dur("07_stage7_final_metrics"),
        active=[7], done_until=6, badge="RESUMEN SEMANAL",
        caption="ETAPA 7  ·  Traslado finalizado — Oferta de vuelta 48h, calificación 1–5 y Resumen Semanal",
    ))
    rendered.append(render_scene_desktop(
        "08_control_tabs", "08_control_desktop", wav("08_control_tabs"), dur("08_control_tabs"),
        active=[1, 2, 3, 4, 5, 6, 7], done_until=7, badge="CONTROL TOTAL",
        caption="CONTROL TOTAL  ·  Bandeja en Vivo (pausar IA) · Lista de Precios en vivo · WhatsApp QR seguro",
    ))
    rendered.append(render_scene_mobile_showcase(
        "09_mobile_crm", "09_mobile_crm", wav("09_mobile_crm"), dur("09_mobile_crm"),
        active=[1, 2, 3, 4, 5, 6, 7], done_until=7, badge="VISTA MÓVIL SERGIO",
        caption="VISTA MÓVIL  ·  Panel CRM 100% responsive para operar Monit Tour desde tu celular",
    ))
    rendered.append(render_scene_outro(
        "10_outro", wav("10_outro"), dur("10_outro") + 1.0,
    ))

    # Concatenate all 10 scenes via concat filter (exact frame-accurate duration) + subtle ambient BGM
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
