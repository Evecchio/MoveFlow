from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import scipy.io.wavfile as wavfile

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
ROOT = Path(r"c:\Projects\MonitTour")
SCRATCH = Path(r"C:\Users\eivec\.gemini\antigravity\brain\e2dc5a85-b217-47b0-9b51-96d5d68437d4\scratch")
CLIPS_DIR = SCRATCH / "clips_v2"
VOICE_DIR = SCRATCH / "voice_v2"
WORK_DIR = SCRATCH / "work_v2"
WORK_DIR.mkdir(parents=True, exist_ok=True)

OUT_MP4 = ROOT / "02_videos_y_demo" / "Monit_Tour_Demo_Movil_Real_S22.mp4"

W, H = 1080, 2340
FPS = 30

FONT_REG = r"C:\Windows\Fonts\segoeui.ttf"
FONT_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_SEMI = r"C:\Windows\Fonts\seguisb.ttf"


def font(size: int, bold: bool = False, semi: bool = False) -> ImageFont.FreeTypeFont:
    p = FONT_BOLD if bold else (FONT_SEMI if semi else FONT_REG)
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


def make_vertical_bg() -> Image.Image:
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(0, 1, W)[None, :]
    r = 8 + 9 * (1 - y) + 10 * np.exp(-((x - 0.5) ** 2 + (y - 0.25) ** 2) / 0.14)
    g = 14 + 16 * (1 - y) + 28 * np.exp(-((x - 0.5) ** 2 + (y - 0.25) ** 2) / 0.14)
    b = 28 + 26 * (1 - y) + 38 * np.exp(-((x - 0.5) ** 2 + (y - 0.25) ** 2) / 0.14)
    arr = np.stack([np.clip(r, 0, 255), np.clip(g, 0, 255), np.clip(b, 0, 255)], axis=-1).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB").convert("RGBA")


VERT_BG = make_vertical_bg()


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), cand, font=f)
        if bbox[2] - bbox[0] <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def build_role_overlay(key: str, role_label: str, accent: str, cover_chrome_bar: bool = False, subtitle: str = "") -> Path:
    """
    Transparent 1080x2340 PNG overlaid on top of native S22 recording:
    - Masks Android status bar (y=0..81) for 100% privacy + displays clear role indicator pill.
    - When cover_chrome_bar=True, cleanly masks Chrome's localhost URL toolbar (y=81..248) with Monit Tour header.
    """
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")

    if accent == "wa":
        pill_fill = (22, 163, 74, 235)
        pill_out = (134, 239, 172, 255)
        bar_bg = (11, 20, 26, 248)
    elif accent == "tg":
        pill_fill = (2, 132, 199, 235)
        pill_out = (125, 211, 252, 255)
        bar_bg = (14, 22, 33, 248)
    else:  # crm
        pill_fill = (79, 70, 229, 235)
        pill_out = (165, 180, 252, 255)
        bar_bg = (11, 18, 32, 252)

    if not cover_chrome_bar:
        d.rectangle([0, 0, W, 82], fill=bar_bg)
        d.line([(0, 81), (W, 81)], fill=(71, 85, 105, 180), width=2)
        f = font(24, bold=True)
        bb = d.textbbox((0, 0), role_label, font=f)
        tw = bb[2] - bb[0]
        pw = tw + 56
        px = (W - pw) // 2
        d.rounded_rectangle([px, 16, px + pw, 66], radius=25, fill=pill_fill, outline=pill_out, width=2)
        d.text((px + 28, 23), role_label, font=f, fill=(255, 255, 255, 255))
    else:
        d.rectangle([0, 0, W, 248], fill=bar_bg)
        d.line([(0, 247), (W, 247)], fill=(79, 70, 229, 200), width=3)
        f = font(26, bold=True)
        bb = d.textbbox((0, 0), role_label, font=f)
        tw = bb[2] - bb[0]
        pw = tw + 64
        px = (W - pw) // 2
        d.rounded_rectangle([px, 46, px + pw, 106], radius=30, fill=pill_fill, outline=pill_out, width=2)
        d.text((px + 32, 58), role_label, font=f, fill=(255, 255, 255, 255))
        if subtitle:
            fs = font(26, semi=True)
            bbs = d.textbbox((0, 0), subtitle, font=fs)
            sw = bbs[2] - bbs[0]
            d.text(((W - sw) // 2, 148), subtitle, font=fs, fill=(203, 213, 225, 255))

    p = WORK_DIR / f"ov_{key}.png"
    ov.save(p)
    return p


def build_transition_card(key: str, step_pill: str, title: str, subtitle: str, accent: str = "wa") -> Path:
    canvas = VERT_BG.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if accent == "wa":
        p_fill, p_out, p_txt = (34, 197, 94, 48), (74, 222, 128, 230), (134, 239, 172, 255)
    elif accent == "tg":
        p_fill, p_out, p_txt = (14, 165, 233, 48), (56, 189, 248, 230), (186, 230, 253, 255)
    else:
        p_fill, p_out, p_txt = (99, 102, 241, 48), (129, 140, 248, 230), (224, 231, 255, 255)

    # Center glass card
    cx1, cy1, cx2, cy2 = 76, 720, W - 76, 1620
    d.rounded_rectangle([cx1, cy1, cx2, cy2], radius=42, fill=(17, 26, 46, 238), outline=p_out, width=3)

    # Brand mark top
    d.rounded_rectangle([490, 520, 590, 620], radius=24, fill=(34, 197, 94, 255))
    d.text((509, 542), "MT", font=font(42, bold=True), fill=(5, 46, 22, 255))

    # Step pill
    fp = font(27, bold=True)
    bb = d.textbbox((0, 0), step_pill, font=fp)
    pw = (bb[2] - bb[0]) + 64
    px = (W - pw) // 2
    d.rounded_rectangle([px, cy1 + 88, px + pw, cy1 + 154], radius=33, fill=p_fill, outline=p_out, width=2)
    d.text((px + 32, cy1 + 102), step_pill, font=fp, fill=p_txt)

    # Big readable title
    ft = font(56, bold=True)
    t_lines = wrap_lines(d, title, ft, cx2 - cx1 - 110)
    ty = cy1 + 235
    for ln in t_lines:
        b = d.textbbox((0, 0), ln, font=ft)
        d.text(((W - (b[2] - b[0])) // 2, ty), ln, font=ft, fill=(248, 250, 252, 255))
        ty += 76

    # Subtitle
    fs = font(34, semi=False)
    s_lines = wrap_lines(d, subtitle, fs, cx2 - cx1 - 120)
    sy = ty + 48
    for ln in s_lines:
        b = d.textbbox((0, 0), ln, font=fs)
        d.text(((W - (b[2] - b[0])) // 2, sy), ln, font=fs, fill=(148, 163, 184, 255))
        sy += 50

    p = WORK_DIR / f"card_{key}.png"
    canvas.convert("RGB").save(p)
    return p


def render_card_segment(key: str, img_path: Path, duration: float, voice_wav: Path | None = None) -> Path:
    out = WORK_DIR / f"seg_{key}.mp4"
    if out.exists():
        print(f"CACHE HIT CARD {key} ({duration:.2f}s)", flush=True)
        return out
    vf = f"fps={FPS},fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.25, duration - 0.28):.3f}:d=0.28"
    if voice_wav:
        cmd = [
            FFMPEG, "-y", "-v", "error",
            "-loop", "1", "-t", f"{duration:.3f}", "-i", str(img_path),
            "-i", str(voice_wav),
            "-vf", vf,
            "-af", f"adelay=300|300,aresample=44100,pan=stereo|c0=c0|c1=c0,apad=whole_dur={duration:.3f}",
            "-map", "0:v", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-t", f"{duration:.3f}",
            str(out),
        ]
    else:
        cmd = [
            FFMPEG, "-y", "-v", "error",
            "-loop", "1", "-t", f"{duration:.3f}", "-i", str(img_path),
            "-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-vf", vf,
            "-map", "0:v", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-t", f"{duration:.3f}",
            str(out),
        ]
    subprocess.run(cmd, check=True)
    print(f"RENDERED CARD {key} ({duration:.2f}s)", flush=True)
    return out


def render_1x_video_segment(key: str, raw_mp4: Path, overlay_png: Path, voice_wav: Path | None = None) -> Path:
    """
    STRICT 1.0x REAL-TIME PLAYBACK:
    Never speeds up or slows down the recorded S22 video!
    If voice_wav is longer than raw_mp4, gently clones the last frame so speech is never cut off.
    If raw_mp4 is longer than voice_wav (the normal case!), voice plays calmly at start and leaves natural silence to read.
    """
    vid_dur = probe_duration(raw_mp4)
    voice_dur = (probe_duration(voice_wav) + 0.8) if voice_wav else 0.0
    final_dur = round(max(vid_dur, voice_dur), 3)
    pad_tail = max(0.0, final_dur - vid_dur + 0.25)

    out = WORK_DIR / f"seg_{key}.mp4"
    if out.exists():
        print(f"CACHE HIT 1.0x ACT {key} ({final_dur:.2f}s)", flush=True)
        return out
    fc_v = (
        f"[0:v]scale={W}:{H}:flags=lanczos,fps={FPS},"
        f"tpad=stop_mode=clone:stop_duration={pad_tail:.3f},"
        f"trim=duration={final_dur:.3f},setpts=PTS-STARTPTS[base];"
        f"[base][1:v]overlay=0:0:shortest=1[vout]"
    )
    if voice_wav:
        cmd = [
            FFMPEG, "-y", "-v", "error",
            "-i", str(raw_mp4),
            "-loop", "1", "-t", f"{final_dur:.3f}", "-i", str(overlay_png),
            "-i", str(voice_wav),
            "-filter_complex", fc_v,
            "-map", "[vout]", "-map", "2:a",
            "-af", f"adelay=450|450,aresample=44100,pan=stereo|c0=c0|c1=c0,apad=whole_dur={final_dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-t", f"{final_dur:.3f}",
            str(out),
        ]
    else:
        cmd = [
            FFMPEG, "-y", "-v", "error",
            "-i", str(raw_mp4),
            "-loop", "1", "-t", f"{final_dur:.3f}", "-i", str(overlay_png),
            "-f", "lavfi", "-t", f"{final_dur:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-filter_complex", fc_v,
            "-map", "[vout]", "-map", "2:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-t", f"{final_dur:.3f}",
            str(out),
        ]
    subprocess.run(cmd, check=True)
    print(f"RENDERED 1.0x ACT {key} (raw={vid_dur:.2f}s -> final={final_dur:.2f}s, voice={voice_dur:.2f}s)", flush=True)
    return out


def render_ambient_music(duration_sec: float, out_wav: Path) -> None:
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
    chord_len = 7.0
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
        fade = min(int(1.4 * sr), seg_n // 3)
        if fade > 0:
            env[:fade] = np.linspace(0, 1, fade, dtype=np.float32) ** 1.5
            env[-fade:] = np.linspace(1, 0, fade, dtype=np.float32) ** 1.5
        pad_l = np.zeros(seg_n, dtype=np.float32)
        pad_r = np.zeros(seg_n, dtype=np.float32)
        for fi, f in enumerate(freqs):
            detune = 1.0 + (0.002 if fi % 2 == 0 else -0.002)
            pad_l += 0.14 * np.sin(2 * np.pi * f * st)
            pad_r += 0.14 * np.sin(2 * np.pi * f * detune * st + 0.4)
        bass = 0.16 * np.sin(2 * np.pi * (freqs[0] / 2.0) * st) * (0.75 + 0.25 * np.sin(2 * np.pi * 0.4 * st))
        left[i0:i1] += (pad_l + bass) * env
        right[i0:i1] += (pad_r + bass) * env
    mf = int(2.5 * sr)
    left[:mf] *= np.linspace(0, 1, mf, dtype=np.float32)
    right[:mf] *= np.linspace(0, 1, mf, dtype=np.float32)
    left[-mf:] *= np.linspace(1, 0, mf, dtype=np.float32)
    right[-mf:] *= np.linspace(1, 0, mf, dtype=np.float32)
    stereo = np.clip(np.stack([left, right], axis=-1) * 0.065, -0.95, 0.95)
    wavfile.write(str(out_wav), sr, (stereo * 32767).astype(np.int16))


def main() -> None:
    manifest = json.loads((VOICE_DIR / "manifest.json").read_text(encoding="utf-8"))
    wav = lambda k: Path(manifest[k]["wav"])
    vdur = lambda k: float(manifest[k]["duration"])

    ov_wa = build_role_overlay("wa", "ROL: PASAJERA  ·  WHATSAPP REAL", "wa", cover_chrome_bar=False)
    ov_tg = build_role_overlay("tg", "ROL: CHOFER  ·  TELEGRAM REAL", "tg", cover_chrome_bar=False)
    ov_crm_op = build_role_overlay("crm_op", "ROL: SERGIO  ·  CENTRAL MÓVIL", "crm", cover_chrome_bar=True, subtitle="Aprobación de presupuesto y chat manual en vivo")
    ov_crm_disp = build_role_overlay("crm_disp", "ROL: SERGIO  ·  CENTRAL MÓVIL", "crm", cover_chrome_bar=True, subtitle="Rechazo de Chofer 1 y re-recomendación automática")
    ov_crm_flt = build_role_overlay("crm_flt", "ROL: SERGIO  ·  CENTRAL MÓVIL", "crm", cover_chrome_bar=True, subtitle="Alerta de demora de vuelo en Ezeiza (+45 min)")
    ov_crm_kpi = build_role_overlay("crm_kpi", "ROL: SERGIO  ·  CENTRAL MÓVIL", "crm", cover_chrome_bar=True, subtitle="Lista de Precios en vivo y Resumen Semanal")

    segs: list[Path] = []

    # 0. Intro Card (with 00_intro studio voice)
    c0 = build_transition_card("00_intro", "SESIÓN EN CELULAR REAL", "Monit Tour\nCentral Operativa 24/7", "Recorrido completo de un traslado real entre Pasajero, Sergio y Chofer", "wa")
    segs.append(render_card_segment("00_intro", c0, round(vdur("00_intro") + 1.0, 3), voice_wav=wav("00_intro")))

    # 1. Act 1 — Passenger in Real WhatsApp
    c1 = build_transition_card("01_card", "PASO 1  ·  PASAJERO", "Consulta por WhatsApp", "El cliente pide un traslado a Ezeiza y la Central toma todos los datos", "wa")
    segs.append(render_card_segment("01_card", c1, 2.2))
    segs.append(render_1x_video_segment("01_act", CLIPS_DIR / "act1_wa_passenger.mp4", ov_wa, voice_wav=wav("01_wa_passenger")))

    # 2. Act 2 — Sergio in Mobile Central (Approve + Pause AI + Manual Reply + CONFIRMO)
    c2 = build_transition_card("02_card", "PASO 2  ·  CENTRAL MÓVIL", "Aprobación y Chat Manual", "Sergio envía el presupuesto, pausa la IA para responder una duda y recibe CONFIRMO", "crm")
    segs.append(render_card_segment("02_card", c2, 2.2))
    segs.append(render_1x_video_segment("02_act", CLIPS_DIR / "act2_crm_approve_chat.mp4", ov_crm_op, voice_wav=wav("02_crm_approve_chat")))

    # 3. Act 3 — Smart Dispatch & Re-recommendation
    c3 = build_transition_card("03_card", "PASO 3  ·  DESPACHO", "Reasignación Inteligente", "Si un chofer no puede tomarlo, el tablero sugiere al siguiente en 1 toque", "crm")
    segs.append(render_card_segment("03_card", c3, 2.2))
    segs.append(render_1x_video_segment("03_act", CLIPS_DIR / "act3_crm_dispatch.mp4", ov_crm_disp, voice_wav=wav("03_crm_dispatch")))

    # 4. Act 4 — Driver in Real Telegram
    c4 = build_transition_card("04_card", "PASO 4  ·  CHOFER", "Telegram Operativo", "El chofer recibe la ficha completa, acepta el viaje y marca cada etapa", "tg")
    segs.append(render_card_segment("04_card", c4, 2.2))
    segs.append(render_1x_video_segment("04_act", CLIPS_DIR / "act4_tg_driver.mp4", ov_tg, voice_wav=wav("04_tg_driver")))

    # 5. Act 5 — Flight Delay + Finalizado + 5★ Google Review in Real WhatsApp
    c5 = build_transition_card("05_card", "PASO 5  ·  VUELOS Y CIERRE", "Seguimiento y Reseña 5 Estrellas", "Aviso de vuelo demorado, cierre en Telegram y enlace a Google Reviews en WhatsApp", "wa")
    segs.append(render_card_segment("05_card", c5, 2.2))
    segs.append(render_1x_video_segment("05a_act", CLIPS_DIR / "act5a_crm_flight.mp4", ov_crm_flt, voice_wav=wav("05_flight_and_review")))
    segs.append(render_1x_video_segment("05b_act", CLIPS_DIR / "act5b_tg_finish.mp4", ov_tg, voice_wav=None))
    segs.append(render_1x_video_segment("05c_act", CLIPS_DIR / "act5c_wa_review.mp4", ov_wa, voice_wav=None))

    # 6. Act 6 — Live Pricing & Weekly Summary + Outro
    c6 = build_transition_card("06_card", "PASO 6  ·  GESTIÓN TOTAL", "Precios en Vivo y Resumen", "Actualización instantánea de tarifas y métricas semanales desde el celular", "crm")
    segs.append(render_card_segment("06_card", c6, 2.2))
    segs.append(render_1x_video_segment("06_act", CLIPS_DIR / "act6_pricing_kpis.mp4", ov_crm_kpi, voice_wav=wav("06_pricing_kpis_outro")))

    c_out = build_transition_card("07_outro", "MONIT TOUR  ·  BUENOS AIRES", "Central Operativa 24/7", "WhatsApp + Telegram + App Móvil sincronizados en tiempo real  ·  FVision", "wa")
    segs.append(render_card_segment("07_outro", c_out, 4.2))

    total_dur = sum(probe_duration(p) for p in segs)
    bgm_wav = WORK_DIR / "bgm_v2.wav"
    render_ambient_music(total_dur + 1.0, bgm_wav)

    OUT_MP4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [FFMPEG, "-y", "-v", "error"]
    for p in segs:
        cmd.extend(["-i", str(p)])
    cmd.extend(["-i", str(bgm_wav)])
    n = len(segs)
    sar_prep = "".join(f"[{i}:v]setsar=1[v{i}];" for i in range(n))
    concat_in = "".join(f"[v{i}][{i}:a]" for i in range(n))
    fc = (
        f"{sar_prep}{concat_in}concat=n={n}:v=1:a=1[vcat][acat];"
        f"[acat]volume=1.15[va];[{n}:a]volume=0.80[ma];"
        f"[va][ma]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.96[aout]"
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
    print(f"FINAL_S22_VIDEO_READY: {OUT_MP4} ({mb:.2f} MB, {final_dur:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
