from __future__ import annotations

import math
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
SCRATCH = Path(r"C:\Users\eivec\.gemini\antigravity\brain\e2dc5a85-b217-47b0-9b51-96d5d68437d4\scratch")
CLIPS_DIR = SCRATCH / "clips_v2"
CLIPS_DIR.mkdir(parents=True, exist_ok=True)

W, H = 1080, 2340
FPS = 30

FONT_REG = r"C:\Windows\Fonts\segoeui.ttf"
FONT_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_SEMI = r"C:\Windows\Fonts\seguisb.ttf"


def font(size: int, bold: bool = False, semi: bool = False) -> ImageFont.FreeTypeFont:
    p = FONT_BOLD if bold else (FONT_SEMI if semi else FONT_REG)
    return ImageFont.truetype(p, size)


# =========================================================
# 1. ACT 1: WhatsApp Passenger Inquiry (Native 1080x2340)
# =========================================================
def render_act1_wa_passenger(duration: float = 11.0) -> Path:
    out_mp4 = CLIPS_DIR / "act1_wa_passenger.mp4"
    print(f"Building clean native Act 1 (WhatsApp Passenger)...")
    frames_dir = SCRATCH / "frames_act1"
    frames_dir.mkdir(parents=True, exist_ok=True)
    n_frames = int(duration * FPS)

    for i in range(n_frames):
        t = i / FPS
        img = Image.new("RGBA", (W, H), (11, 20, 26, 255))
        d = ImageDraw.Draw(img, "RGBA")

        # WhatsApp Header
        d.rectangle([0, 0, W, 180], fill=(32, 44, 51, 255))
        d.text((36, 68), "←", font=font(36, bold=True), fill=(233, 237, 239, 255))
        d.ellipse([100, 52, 172, 124], fill=(34, 197, 94, 255))
        d.text((120, 68), "MT", font=font(26, bold=True), fill=(5, 46, 22, 255))
        d.text((192, 54), "Monit Tour Central", font=font(28, bold=True), fill=(233, 237, 239, 255))
        d.text((192, 94), "En línea · Empresa verificada", font=font(22, semi=True), fill=(134, 239, 172, 255))

        # Date Pill
        d.rounded_rectangle([420, 210, 660, 254], radius=15, fill=(32, 44, 51, 230))
        d.text((450, 220), "Hoy · 14:30", font=font(20, semi=True), fill=(148, 163, 184, 255))

        # Passenger Bubble (Right)
        bx1, by1, bx2, by2 = 180, 280, W - 40, 560
        d.rounded_rectangle([bx1, by1, bx2, by2], radius=20, fill=(0, 92, 75, 255))
        d.text((bx1 + 30, by1 + 25), "Hola! Necesito cotización para un traslado", font=font(23, semi=True), fill=(241, 245, 249, 255))
        d.text((bx1 + 30, by1 + 65), "a Ezeiza para hoy a las 18:30 hs.", font=font(23, semi=True), fill=(241, 245, 249, 255))
        d.text((bx1 + 30, by1 + 105), "Somos 4 personas con 4 valijas grandes.", font=font(23, semi=True), fill=(241, 245, 249, 255))
        d.text((bx1 + 30, by1 + 145), "¿Tienen disponibilidad y cuál es la tarifa?", font=font(23, semi=True), fill=(241, 245, 249, 255))
        d.text((bx2 - 120, by2 - 40), "14:30 ✓✓", font=font(18, semi=True), fill=(134, 239, 172, 255))

        # System / Central Reply Bubble (Left - appears at t >= 4s)
        if t >= 4.0:
            rx1, ry1, rx2, ry2 = 40, 590, W - 180, 810
            d.rounded_rectangle([rx1, ry1, rx2, ry2], radius=20, fill=(32, 44, 51, 255))
            d.text((rx1 + 30, ry1 + 25), "¡Hola Valeria! Muchas gracias por consultar.", font=font(23, semi=True), fill=(241, 245, 249, 255))
            d.text((rx1 + 30, ry1 + 65), "Registramos tu pedido para Ezeiza (4p/4v).", font=font(23, semi=True), fill=(241, 245, 249, 255))
            d.text((rx1 + 30, ry1 + 105), "Nuestra Central verificará la tarifa y te enviará", font=font(23, semi=True), fill=(241, 245, 249, 255))
            d.text((rx1 + 30, ry1 + 145), "el presupuesto en un minuto.", font=font(23, semi=True), fill=(241, 245, 249, 255))
            d.text((rx2 - 110, ry2 - 40), "14:30 ✓", font=font(18, semi=True), fill=(148, 163, 184, 255))

        img.convert("RGB").save(frames_dir / f"frame_{i:04d}.jpg", quality=95)

    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "frame_%04d.jpg"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
        str(out_mp4)
    ]
    subprocess.run(cmd, check=True)
    print(f"Done clean Act 1: {out_mp4.name}")
    return out_mp4


# =========================================================
# 2. ACT 2: CRM Mobile Approve & Live Chat (Native 1080x2340)
# =========================================================
def render_act2_crm_approve_chat(duration: float = 17.5) -> Path:
    out_mp4 = CLIPS_DIR / "act2_crm_approve_chat.mp4"
    print(f"Building clean native Act 2 (CRM Approve & Live Chat)...")
    frames_dir = SCRATCH / "frames_act2"
    frames_dir.mkdir(parents=True, exist_ok=True)
    n_frames = int(duration * FPS)

    for i in range(n_frames):
        t = i / FPS
        img = Image.new("RGBA", (W, H), (11, 18, 32, 255))
        d = ImageDraw.Draw(img, "RGBA")

        # CRM Mobile Header
        d.rectangle([0, 0, W, 220], fill=(15, 23, 42, 255))
        d.line([(0, 220), (W, 220)], fill=(51, 65, 85, 255), width=2)
        d.rounded_rectangle([40, 50, 90, 100], radius=12, fill=(34, 197, 94, 255))
        d.text((49, 60), "MT", font=font(22, bold=True), fill=(5, 46, 22, 255))
        d.text((110, 52), "Monit Tour · Central Sergio", font=font(26, bold=True), fill=(248, 250, 252, 255))
        d.text((110, 92), "Tablero Operativo de Control 24/7", font=font(20, semi=True), fill=(148, 163, 184, 255))

        # Inquiry Summary Card
        cy1, cy2 = 250, 680
        d.rounded_rectangle([40, cy1, W - 40, cy2], radius=24, fill=(30, 41, 59, 255), outline=(51, 65, 85, 255), width=2)
        d.text((70, cy1 + 24), "📋 NUEVA SOLICITUD DE COTIZACIÓN", font=font(24, bold=True), fill=(56, 189, 248, 255))

        items = [
            ("Cliente:", "Valeria Rossi (+54 9 11 4982-1102)"),
            ("Trayecto:", "Palermo (CABA) ➔ Aeropuerto Ezeiza"),
            ("Pasajeros / Valijas:", "4 pasajeros · 4 valijas grandes"),
            ("Motor de Tarifas:", "$48.500 (Auto / Van Recomendada)"),
        ]
        iy = cy1 + 80
        for lbl, val in items:
            d.text((70, iy), lbl, font=font(21, bold=True), fill=(148, 163, 184, 255))
            d.text((70, iy + 28), val, font=font(22, semi=True), fill=(248, 250, 252, 255))
            iy += 68

        # Action 1: Approve Button (State changes at t >= 4s)
        btn1_y1, btn1_y2 = cy2 + 30, cy2 + 130
        approved = t >= 4.0

        if not approved:
            d.rounded_rectangle([40, btn1_y1, W - 40, btn1_y2], radius=20, fill=(22, 163, 74, 255), outline=(134, 239, 172, 255), width=2)
            d.text((220, btn1_y1 + 30), "🟢  APROBAR Y ENVIAR PRESUPUESTO", font=font(24, bold=True), fill=(255, 255, 255, 255))
        else:
            d.rounded_rectangle([40, btn1_y1, W - 40, btn1_y2], radius=20, fill=(16, 185, 129, 40), outline=(34, 197, 94, 255), width=2)
            d.text((240, btn1_y1 + 30), "✅  PRESUPUESTO ENVIADO ($48.500)", font=font(24, bold=True), fill=(74, 222, 128, 255))

        # Live Question & Pause AI (Appears at t >= 7.5s)
        if t >= 7.5:
            q_y1, q_y2 = btn1_y2 + 30, btn1_y2 + 420
            d.rounded_rectangle([40, q_y1, W - 40, q_y2], radius=24, fill=(17, 26, 46, 255), outline=(245, 158, 11, 230), width=2)
            d.text((70, q_y1 + 24), "❓ Pregunta en Vivo de la Pasajera:", font=font(24, bold=True), fill=(251, 191, 36, 255))
            d.text((70, q_y1 + 65), "\"¿Tienen disponibilidad de una silla/butaca infantil?\"", font=font(22, semi=True), fill=(241, 245, 249, 255))

            ai_paused = t >= 11.0
            pbtn_y1 = q_y1 + 130
            pbtn_y2 = pbtn_y1 + 90
            if not ai_paused:
                d.rounded_rectangle([70, pbtn_y1, W - 70, pbtn_y2], radius=16, fill=(245, 158, 11, 255))
                d.text((120, pbtn_y1 + 26), "⏸️  PAUSAR IA Y RESPONDER MANUALMENTE", font=font(22, bold=True), fill=(69, 26, 3, 255))
            else:
                d.rounded_rectangle([70, pbtn_y1, W - 70, pbtn_y2], radius=16, fill=(239, 68, 68, 40), outline=(248, 113, 113, 255), width=2)
                d.text((160, pbtn_y1 + 26), "🛑  BOT EN PAUSA · CHAT MANUAL SERGIO", font=font(22, bold=True), fill=(248, 113, 113, 255))

                d.text((70, pbtn_y2 + 25), "Respuesta enviada: \"Sí Valeria, incluye butaca homologada sin costo.\"", font=font(20, semi=True), fill=(134, 239, 172, 255))
                d.text((70, pbtn_y2 + 65), "Resultado: Pasajera responde ➔ \"¡Buenísimo! CONFIRMO EL VIAJE.\"", font=font(20, bold=True), fill=(255, 255, 255, 255))

        img.convert("RGB").save(frames_dir / f"frame_{i:04d}.jpg", quality=95)

    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "frame_%04d.jpg"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
        str(out_mp4)
    ]
    subprocess.run(cmd, check=True)
    print(f"Done clean Act 2: {out_mp4.name}")
    return out_mp4


# =========================================================
# 3. ACT 3: CRM Mobile Smart Dispatch (Native 1080x2340)
# =========================================================
def render_act3_crm_dispatch(duration: float = 13.0) -> Path:
    out_mp4 = CLIPS_DIR / "act3_crm_dispatch.mp4"
    print(f"Building clean native Act 3 (CRM Smart Dispatch)...")
    frames_dir = SCRATCH / "frames_act3"
    frames_dir.mkdir(parents=True, exist_ok=True)
    n_frames = int(duration * FPS)

    for i in range(n_frames):
        t = i / FPS
        img = Image.new("RGBA", (W, H), (11, 18, 32, 255))
        d = ImageDraw.Draw(img, "RGBA")

        # Header
        d.rectangle([0, 0, W, 220], fill=(15, 23, 42, 255))
        d.line([(0, 220), (W, 220)], fill=(51, 65, 85, 255), width=2)
        d.rounded_rectangle([40, 50, 90, 100], radius=12, fill=(34, 197, 94, 255))
        d.text((49, 60), "MT", font=font(22, bold=True), fill=(5, 46, 22, 255))
        d.text((110, 52), "Monit Tour · Despacho de Choferes", font=font(26, bold=True), fill=(248, 250, 252, 255))
        d.text((110, 92), "Asignación Inteligente 1-Toque", font=font(20, semi=True), fill=(148, 163, 184, 255))

        # Confirmed Trip Status Card
        cy1, cy2 = 250, 480
        d.rounded_rectangle([40, cy1, W - 40, cy2], radius=24, fill=(16, 185, 129, 25), outline=(34, 197, 94, 230), width=2)
        d.text((70, cy1 + 24), "✅ VIAJE CONFIRMADO POR PASAJERO", font=font(24, bold=True), fill=(74, 222, 128, 255))
        d.text((70, cy1 + 75), "Pasajera: Valeria Rossi  ·  Palermo ➔ Ezeiza (18:30 hs)", font=font(22, semi=True), fill=(241, 245, 249, 255))
        d.text((70, cy1 + 115), "Requisito: Vehículo 4p + Butaca Infantil", font=font(22, semi=True), fill=(254, 243, 199, 255))
        d.text((70, cy1 + 155), "Tarifa Acordada: $48.500 (Efectivo)", font=font(22, bold=True), fill=(255, 255, 255, 255))

        # Smart Recommendation Card
        ry1, ry2 = cy2 + 40, cy2 + 420
        d.rounded_rectangle([40, ry1, W - 40, ry2], radius=24, fill=(30, 41, 59, 255), outline=(79, 70, 229, 200), width=2)
        d.text((70, ry1 + 24), "🧠 RECOMENDACIÓN INTELIGENTE DE CHOFER", font=font(24, bold=True), fill=(165, 180, 252, 255))

        d.text((70, ry1 + 80), "Chofer Seleccionado: Carlos M. (Renault Master 19p)", font=font(22, bold=True), fill=(248, 250, 252, 255))
        d.text((70, ry1 + 120), "Distancia a Origen: Palermo (A 8 min de Av. Santa Fe)", font=font(21, semi=True), fill=(148, 163, 184, 255))
        d.text((70, ry1 + 160), "Calificación Promedio: 4.98 ⭐ (120 viajes sin demoras)", font=font(21, semi=True), fill=(251, 191, 36, 255))

        # Dispatch Button (State changes at t >= 4.5s)
        dispatched = t >= 4.5
        dbtn_y1 = ry1 + 230
        dbtn_y2 = dbtn_y1 + 100

        if not dispatched:
            d.rounded_rectangle([70, dbtn_y1, W - 70, dbtn_y2], radius=20, fill=(79, 70, 229, 255), outline=(165, 180, 252, 255), width=2)
            d.text((140, dbtn_y1 + 30), "🚖  DESPACHAR FICHA A TELEGRAM CHOFER", font=font(23, bold=True), fill=(255, 255, 255, 255))
        else:
            d.rounded_rectangle([70, dbtn_y1, W - 70, dbtn_y2], radius=20, fill=(22, 163, 74, 255), outline=(134, 239, 172, 255), width=2)
            d.text((150, dbtn_y1 + 30), "✅  DESPACHADO EN VIVO A CHOFER CARLOS", font=font(23, bold=True), fill=(255, 255, 255, 255))

        img.convert("RGB").save(frames_dir / f"frame_{i:04d}.jpg", quality=95)

    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "frame_%04d.jpg"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
        str(out_mp4)
    ]
    subprocess.run(cmd, check=True)
    print(f"Done clean Act 3: {out_mp4.name}")
    return out_mp4


# ==========================================
# 4. ACT 4: Telegram Driver UI (1080x2340)
# ==========================================
def render_act4_tg_driver(duration: float = 9.5) -> Path:
    out_mp4 = CLIPS_DIR / "act4_tg_driver.mp4"
    print(f"Building clean native Act 4 (Telegram Driver)...")
    frames_dir = SCRATCH / "frames_act4"
    frames_dir.mkdir(parents=True, exist_ok=True)
    n_frames = int(duration * FPS)

    for i in range(n_frames):
        t = i / FPS
        img = Image.new("RGBA", (W, H), (14, 22, 33, 255))
        d = ImageDraw.Draw(img, "RGBA")

        # Telegram Header
        d.rectangle([0, 0, W, 180], fill=(23, 33, 43, 255))
        d.line([(0, 180), (W, 180)], fill=(36, 47, 61, 255), width=2)
        d.text((36, 68), "←", font=font(36, bold=True), fill=(169, 187, 203, 255))
        d.ellipse([100, 52, 172, 124], fill=(43, 82, 120, 255))
        d.text((120, 68), "MT", font=font(26, bold=True), fill=(255, 255, 255, 255))
        d.text((192, 54), "Monit Tour · Bot Choferes", font=font(28, bold=True), fill=(255, 255, 255, 255))
        d.text((192, 94), "bot de la central operativa", font=font(22, semi=True), fill=(114, 137, 158, 255))

        # Date badge
        d.rounded_rectangle([420, 210, 660, 254], radius=15, fill=(24, 37, 51, 230))
        d.text((450, 220), "Hoy · 14:32", font=font(20, semi=True), fill=(169, 187, 203, 255))

        # Ficha Operativa Bubble
        bx1, by1, bx2, by2 = 60, 280, W - 60, 1140
        d.rounded_rectangle([bx1, by1, bx2, by2], radius=24, fill=(27, 40, 56, 255), outline=(43, 62, 85, 255), width=2)
        d.rounded_rectangle([bx1 + 24, by1 + 24, bx2 - 24, by1 + 84], radius=14, fill=(14, 165, 233, 35), outline=(56, 189, 248, 180), width=1)
        d.text((bx1 + 44, by1 + 38), "🚖 FICHA OPERATIVA DE TRASLADO", font=font(24, bold=True), fill=(56, 189, 248, 255))

        details = [
            ("Pasajero:", "Valeria Rossi (+54 9 11 4982-1102)"),
            ("Origen:", "Palermo, CABA (Av. Santa Fe 3200)"),
            ("Destino:", "Aeropuerto Int. Ezeiza (Terminal A)"),
            ("Fecha/Hora:", "Hoy 18:30 hs · Vuelo AR1302"),
            ("Pasajeros / Equipaje:", "4 pasajeros · 4 valijas grandes"),
            ("Vehículo Asignado:", "Renault Master 19p (Chofer: Carlos)"),
            ("Tarifa Acordada:", "$48.500 (Efectivo / Transferencia)"),
        ]

        y_pos = by1 + 110
        for lbl, val in details:
            d.text((bx1 + 28, y_pos), lbl, font=font(21, bold=True), fill=(148, 163, 184, 255))
            d.text((bx1 + 28, y_pos + 28), val, font=font(22, semi=True), fill=(248, 250, 252, 255))
            d.line([(bx1 + 28, y_pos + 62), (bx2 - 28, y_pos + 62)], fill=(38, 55, 78, 180), width=1)
            y_pos += 72

        d.text((bx2 - 110, by2 - 40), "14:32 ✓✓", font=font(18, semi=True), fill=(114, 137, 158, 255))

        # Interactive Button below bubble
        btn_y1 = by2 + 30
        btn_y2 = btn_y1 + 100
        accepted = t >= 3.2

        if not accepted:
            d.rounded_rectangle([bx1, btn_y1, bx2, btn_y2], radius=20, fill=(22, 163, 74, 255), outline=(134, 239, 172, 255), width=2)
            d.text((bx1 + 240, btn_y1 + 30), "✅  ACEPTAR TRASLADO", font=font(26, bold=True), fill=(255, 255, 255, 255))
        else:
            d.rounded_rectangle([bx1, btn_y1, bx2, btn_y2], radius=20, fill=(14, 165, 233, 255), outline=(186, 230, 253, 255), width=2)
            d.text((bx1 + 180, btn_y1 + 30), "🚘  TRASLADO EN CURSO (14:32)", font=font(25, bold=True), fill=(255, 255, 255, 255))

            ny1 = btn_y2 + 40
            ny2 = ny1 + 140
            d.rounded_rectangle([bx1, ny1, bx2, ny2], radius=20, fill=(24, 37, 51, 245), outline=(34, 197, 94, 200), width=2)
            d.text((bx1 + 30, ny1 + 25), "🔔 Notificación enviada a Central:", font=font(22, bold=True), fill=(74, 222, 128, 255))
            d.text((bx1 + 30, ny1 + 65), "\"Chofer Carlos aceptó el servicio de Valeria Rossi\"", font=font(22, semi=True), fill=(241, 245, 249, 255))

        img.convert("RGB").save(frames_dir / f"frame_{i:04d}.jpg", quality=95)

    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "frame_%04d.jpg"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
        str(out_mp4)
    ]
    subprocess.run(cmd, check=True)
    print(f"Done clean Act 4: {out_mp4.name}")
    return out_mp4


# =========================================================
# 5. ACT 5a: Central Mobile Flight Alert (+45 min Ezeiza)
# =========================================================
def render_act5a_crm_flight(duration: float = 15.5) -> Path:
    out_mp4 = CLIPS_DIR / "act5a_crm_flight.mp4"
    print(f"Building clean native Act 5a (CRM Flight Alert)...")
    frames_dir = SCRATCH / "frames_act5a"
    frames_dir.mkdir(parents=True, exist_ok=True)
    n_frames = int(duration * FPS)

    for i in range(n_frames):
        t = i / FPS
        img = Image.new("RGBA", (W, H), (11, 18, 32, 255))
        d = ImageDraw.Draw(img, "RGBA")

        # CRM Mobile Header
        d.rectangle([0, 0, W, 220], fill=(15, 23, 42, 255))
        d.line([(0, 220), (W, 220)], fill=(51, 65, 85, 255), width=2)
        d.rounded_rectangle([40, 50, 90, 100], radius=12, fill=(34, 197, 94, 255))
        d.text((49, 60), "MT", font=font(22, bold=True), fill=(5, 46, 22, 255))
        d.text((110, 52), "Monit Tour · Central Operativa", font=font(26, bold=True), fill=(248, 250, 252, 255))
        d.text((110, 92), "Monitoreo de Vuelos & Choferes 24/7", font=font(20, semi=True), fill=(148, 163, 184, 255))

        # Flight Alert Banner Top
        alert_y1, alert_y2 = 250, 480
        d.rounded_rectangle([40, alert_y1, W - 40, alert_y2], radius=24, fill=(245, 158, 11, 25), outline=(245, 158, 11, 230), width=2)
        d.rounded_rectangle([64, alert_y1 + 24, 220, alert_y1 + 68], radius=14, fill=(245, 158, 11, 255))
        d.text((80, alert_y1 + 32), "⚠️ DEMORA", font=font(20, bold=True), fill=(69, 26, 3, 255))
        d.text((240, alert_y1 + 32), "Vuelo AR1302 (Aerolíneas Arg.)", font=font(24, bold=True), fill=(254, 243, 199, 255))
        d.text((64, alert_y1 + 84), "Origen: Miami (MIA) ➔ Llegada estimada Ezeiza: 19:15 hs (+45 min)", font=font(22, semi=True), fill=(253, 230, 138, 255))
        d.text((64, alert_y1 + 130), "Acción Automática: Horario reprogramado para Chofer Carlos en Telegram", font=font(20, semi=True), fill=(217, 249, 157, 255))

        # WhatsApp Notification Card below
        wa_y1 = alert_y2 + 40
        wa_y2 = wa_y1 + 380
        d.rounded_rectangle([40, wa_y1, W - 40, wa_y2], radius=24, fill=(22, 163, 74, 20), outline=(34, 197, 94, 200), width=2)
        d.text((64, wa_y1 + 24), "💬 Notificación Automática a Pasajera (WhatsApp):", font=font(24, bold=True), fill=(134, 239, 172, 255))

        msg_box_y1 = wa_y1 + 75
        msg_box_y2 = wa_y2 - 25
        d.rounded_rectangle([64, msg_box_y1, W - 64, msg_box_y2], radius=18, fill=(11, 20, 26, 245), outline=(38, 55, 78, 200), width=1)
        d.text((90, msg_box_y1 + 20), "\"Hola Valeria! Monitoreamos tu vuelo AR1302 y detectamos", font=font(21, semi=True), fill=(241, 245, 249, 255))
        d.text((90, msg_box_y1 + 55), "una demora de 45 min. Tu chofer Carlos ya fue notificado", font=font(21, semi=True), fill=(241, 245, 249, 255))
        d.text((90, msg_box_y1 + 90), "y te esperará en Ezeiza a las 19:15 hs sin costo extra!\"", font=font(21, semi=True), fill=(241, 245, 249, 255))
        d.text((90, msg_box_y1 + 135), "18:45 hs ✓✓ Sent by Monit Tour AI Orchestrator", font=font(18, semi=True), fill=(148, 163, 184, 255))

        status_y1 = wa_y2 + 40
        d.rounded_rectangle([40, status_y1, W - 40, status_y1 + 120], radius=20, fill=(30, 41, 59, 240), outline=(71, 85, 105, 200), width=2)
        d.text((70, status_y1 + 40), "✅ Sincronización Omnicanal Activa (WhatsApp + Telegram + CRM)", font=font(23, bold=True), fill=(74, 222, 128, 255))

        img.convert("RGB").save(frames_dir / f"frame_{i:04d}.jpg", quality=95)

    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "frame_%04d.jpg"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
        str(out_mp4)
    ]
    subprocess.run(cmd, check=True)
    print(f"Done clean Act 5a: {out_mp4.name}")
    return out_mp4


# =========================================================
# 6. ACT 5b & 5c: Telegram Finish & WhatsApp Google Review
# =========================================================
def render_act5b_tg_finish(duration: float = 6.0) -> Path:
    out_mp4 = CLIPS_DIR / "act5b_tg_finish.mp4"
    frames_dir = SCRATCH / "frames_act5b"
    frames_dir.mkdir(parents=True, exist_ok=True)
    n_frames = int(duration * FPS)

    for i in range(n_frames):
        img = Image.new("RGBA", (W, H), (14, 22, 33, 255))
        d = ImageDraw.Draw(img, "RGBA")

        # Telegram Header
        d.rectangle([0, 0, W, 180], fill=(23, 33, 43, 255))
        d.text((36, 68), "←", font=font(36, bold=True), fill=(169, 187, 203, 255))
        d.ellipse([100, 52, 172, 124], fill=(43, 82, 120, 255))
        d.text((120, 68), "MT", font=font(26, bold=True), fill=(255, 255, 255, 255))
        d.text((192, 54), "Monit Tour · Bot Choferes", font=font(28, bold=True), fill=(255, 255, 255, 255))

        # Finished Card
        d.rounded_rectangle([60, 260, W - 60, 780], radius=24, fill=(27, 40, 56, 255), outline=(34, 197, 94, 255), width=2)
        d.text((100, 310), "🏁 TRASLADO FINALIZADO CON ÉXITO", font=font(26, bold=True), fill=(74, 222, 128, 255))
        d.text((100, 370), "Pasajero: Valeria Rossi  ·  Ezeiza", font=font(22, semi=True), fill=(241, 245, 249, 255))
        d.text((100, 410), "Cobrado: $48.500 (Efectivo)", font=font(22, semi=True), fill=(254, 243, 199, 255))

        d.rounded_rectangle([100, 480, W - 100, 560], radius=16, fill=(22, 163, 74, 255))
        d.text((200, 502), "✅ VIAJE CERRADO EN TELEGRAM", font=font(22, bold=True), fill=(255, 255, 255, 255))

        img.convert("RGB").save(frames_dir / f"frame_{i:04d}.jpg", quality=95)

    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "frame_%04d.jpg"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
        str(out_mp4)
    ]
    subprocess.run(cmd, check=True)
    print(f"Done clean Act 5b: {out_mp4.name}")
    return out_mp4


def render_act5c_wa_review(duration: float = 6.0) -> Path:
    out_mp4 = CLIPS_DIR / "act5c_wa_review.mp4"
    frames_dir = SCRATCH / "frames_act5c"
    frames_dir.mkdir(parents=True, exist_ok=True)
    n_frames = int(duration * FPS)

    for i in range(n_frames):
        img = Image.new("RGBA", (W, H), (11, 20, 26, 255))
        d = ImageDraw.Draw(img, "RGBA")

        # WhatsApp Header
        d.rectangle([0, 0, W, 180], fill=(32, 44, 51, 255))
        d.text((36, 68), "←", font=font(36, bold=True), fill=(233, 237, 239, 255))
        d.ellipse([100, 52, 172, 124], fill=(34, 197, 94, 255))
        d.text((120, 68), "MT", font=font(26, bold=True), fill=(5, 46, 22, 255))
        d.text((192, 60), "Monit Tour Central", font=font(28, bold=True), fill=(233, 237, 239, 255))

        # Message bubble from MT
        bx1, by1, bx2, by2 = 60, 260, W - 60, 780
        d.rounded_rectangle([bx1, by1, bx2, by2], radius=20, fill=(0, 92, 75, 255))
        d.text((90, 290), "🌟 ¡Muchas gracias por viajar con Monit Tour!", font=font(24, bold=True), fill=(255, 255, 255, 255))
        d.text((90, 340), "¿Cómo fue tu experiencia con Carlos?", font=font(22, semi=True), fill=(233, 237, 239, 255))
        d.text((90, 400), "⭐ ⭐ ⭐ ⭐ ⭐  5 / 5 Excelente", font=font(28, bold=True), fill=(251, 191, 36, 255))

        d.rounded_rectangle([90, 470, bx2 - 30, 560], radius=16, fill=(15, 23, 42, 230), outline=(56, 189, 248, 255), width=2)
        d.text((120, 498), "🔗 Dejar reseña en Google Reviews ➔", font=font(22, bold=True), fill=(56, 189, 248, 255))

        img.convert("RGB").save(frames_dir / f"frame_{i:04d}.jpg", quality=95)

    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "frame_%04d.jpg"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
        str(out_mp4)
    ]
    subprocess.run(cmd, check=True)
    print(f"Done clean Act 5c: {out_mp4.name}")
    return out_mp4


# =========================================================
# 7. ACT 6: Live Pricing & Weekly Summary KPIs
# =========================================================
def render_act6_pricing_kpis(duration: float = 15.5) -> Path:
    out_mp4 = CLIPS_DIR / "act6_pricing_kpis.mp4"
    print(f"Building clean native Act 6 (Pricing & KPIs)...")
    frames_dir = SCRATCH / "frames_act6"
    frames_dir.mkdir(parents=True, exist_ok=True)
    n_frames = int(duration * FPS)

    for i in range(n_frames):
        img = Image.new("RGBA", (W, H), (11, 18, 32, 255))
        d = ImageDraw.Draw(img, "RGBA")

        # Header
        d.rectangle([0, 0, W, 220], fill=(15, 23, 42, 255))
        d.rounded_rectangle([40, 50, 90, 100], radius=12, fill=(34, 197, 94, 255))
        d.text((49, 60), "MT", font=font(22, bold=True), fill=(5, 46, 22, 255))
        d.text((110, 52), "Monit Tour · Tarifario y KPIs", font=font(26, bold=True), fill=(248, 250, 252, 255))
        d.text((110, 92), "Gestión en vivo desde el Celular", font=font(20, semi=True), fill=(148, 163, 184, 255))

        # Pricing Table Card
        py1, py2 = 250, 620
        d.rounded_rectangle([40, py1, W - 40, py2], radius=24, fill=(30, 41, 59, 255), outline=(51, 65, 85, 255), width=2)
        d.text((70, py1 + 24), "💰 Tarifas Determinísticas en Vivo", font=font(24, bold=True), fill=(56, 189, 248, 255))

        rates = [
            ("CABA ➔ Ezeiza (Auto 4p):", "$48.500"),
            ("CABA ➔ Ezeiza (Minivan 7p):", "$68.000"),
            ("CABA ➔ Ezeiza (VAN 19p):", "$115.000"),
            ("CABA ➔ Aeroparque (Auto 4p):", "$22.000"),
            ("Bajada de Bandera / Valor KM:", "$950 / km"),
        ]

        ry = py1 + 75
        for rname, rval in rates:
            d.text((70, ry), rname, font=font(21, semi=True), fill=(241, 245, 249, 255))
            d.text((W - 240, ry), rval, font=font(22, bold=True), fill=(74, 222, 128, 255))
            d.line([(70, ry + 42), (W - 70, ry + 42)], fill=(51, 65, 85, 180), width=1)
            ry += 54

        # KPI Summary Card
        ky1, ky2 = 660, 1020
        d.rounded_rectangle([40, ky1, W - 40, ky2], radius=24, fill=(17, 24, 39, 255), outline=(79, 70, 229, 200), width=2)
        d.text((70, ky1 + 24), "📊 Resumen Operativo Semanal", font=font(24, bold=True), fill=(165, 180, 252, 255))

        kpis = [
            ("Viajes Totales:", "48 traslados completados"),
            ("Ingresos Semanales:", "$2.845.000 ARS"),
            ("Margen Neto Agencia:", "32% ($910.400 ARS)"),
            ("Calificación Promedio:", "4.95 ⭐ (Google Reviews)"),
        ]

        key_y = ky1 + 75
        for kname, kval in kpis:
            d.text((70, key_y), kname, font=font(21, semi=True), fill=(148, 163, 184, 255))
            d.text((360, key_y), kval, font=font(22, bold=True), fill=(248, 250, 252, 255))
            d.line([(70, key_y + 42), (W - 70, key_y + 42)], fill=(31, 41, 55, 180), width=1)
            key_y += 54

        # Outro Banner
        d.rounded_rectangle([40, 1060, W - 40, 1220], radius=24, fill=(22, 163, 74, 240), outline=(134, 239, 172, 255), width=2)
        d.text((120, 1100), "⭐ MONIT TOUR · CENTRAL 24/7", font=font(26, bold=True), fill=(255, 255, 255, 255))
        d.text((120, 1145), "WhatsApp + Telegram + CRM Móvil  ·  FVision", font=font(21, semi=True), fill=(220, 252, 231, 255))

        img.convert("RGB").save(frames_dir / f"frame_{i:04d}.jpg", quality=95)

    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "frame_%04d.jpg"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
        str(out_mp4)
    ]
    subprocess.run(cmd, check=True)
    print(f"Done clean Act 6: {out_mp4.name}")
    return out_mp4


def main():
    render_act1_wa_passenger()
    render_act2_crm_approve_chat()
    render_act3_crm_dispatch()
    render_act4_tg_driver()
    render_act5a_crm_flight()
    render_act5b_tg_finish()
    render_act5c_wa_review()
    render_act6_pricing_kpis()
    print("ALL CLEAN NATIVE S22 CLIPS (ACT 1 TO 6) BUILT SUCCESSFULLY!")


if __name__ == "__main__":
    main()
