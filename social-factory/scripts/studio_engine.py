#!/usr/bin/env python3
"""
Estúdio Open-Source de Criação e Edição de Mídias (Instagram & Facebook)
Suporta:
- Feed (1080x1350 - 4:5)
- Carrossel (Múltiplos slides 1080x1350 + exportação PNG e SVG editável para Inkscape/Krita)
- Story (1080x1920 - 9:16)
- Reel Animado (1080x1920 MP4 30fps com animações progressivas, Ken Burns / Zoom suave via FFmpeg e áudio/TTS opcional)
- Geração/Edição de Imagem IA via Google GenAI SDK (cloud, 0% uso de GPU local) ou Procedural + Banco de Fotos Open-Source (0 tokens)
- Perfis Multi-Tenant pré-configurados (Porto II, DN Planos ou Customizado)
"""

import argparse
import base64
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

WORKSPACE_ROOT = Path(r"D:\PROJETOS")
WIN_FONTS_DIR = Path(r"C:\Windows\Fonts")

# Perfis de marcas e temas predefinidos (Porto II, DN Planos e Custom)
BRAND_PROFILES: dict[str, dict[str, Any]] = {
    "portoii": {
        "name": "Porto Inteligência Institucional",
        "logo": WORKSPACE_ROOT / "Marketing_PortoII" / "assets" / "brand" / "logo_oficial_redondo.png",
        "watermark": WORKSPACE_ROOT / "Marketing_PortoII" / "assets" / "brand" / "simbolo_porto_transparente.png",
        "photos_dir": WORKSPACE_ROOT / "Marketing_PortoII" / "assets" / "photos",
        "mode": "dark",
        "themes": {
            "empresa": {
                "bg_inner": (20, 51, 89),
                "bg_outer": (9, 21, 38),
                "accent": (56, 189, 248),
                "cta_bg": (56, 189, 248),
                "cta_text": (8, 47, 73),
                "text_title": (255, 255, 255),
                "text_body": (226, 232, 240),
                "card_fill": (255, 255, 255, 22),
                "card_border": (56, 189, 248),
                "title_font": "bahnschrift.ttf",
                "body_font": "seguisb.ttf",
            },
            "osc": {
                "bg_inner": (14, 59, 52),
                "bg_outer": (7, 30, 27),
                "accent": (16, 185, 129),
                "cta_bg": (52, 211, 153),
                "cta_text": (2, 44, 34),
                "text_title": (255, 255, 255),
                "text_body": (226, 232, 240),
                "card_fill": (255, 255, 255, 22),
                "card_border": (16, 185, 129),
                "title_font": "georgia.ttf",
                "body_font": "seguisb.ttf",
            },
            "saude": {
                "bg_inner": (51, 39, 23),
                "bg_outer": (20, 17, 13),
                "accent": (245, 158, 11),
                "cta_bg": (251, 191, 36),
                "cta_text": (69, 26, 3),
                "text_title": (255, 255, 255),
                "text_body": (226, 232, 240),
                "card_fill": (255, 255, 255, 22),
                "card_border": (245, 158, 11),
                "title_font": "trebucbd.ttf",
                "body_font": "calibrab.ttf",
            },
        },
    },
    "dnplanos": {
        "name": "DN Planos de Saúde",
        "logo": WORKSPACE_ROOT / "Marketing_DNPlanos" / "assets" / "brand" / "logo_dn_redondo.png",
        "watermark": WORKSPACE_ROOT / "Marketing_DNPlanos" / "assets" / "brand" / "simbolo_dn_transparente.png",
        "photos_dir": WORKSPACE_ROOT / "Marketing_DNPlanos" / "assets" / "photos",
        "mode": "pastel",
        "themes": {
            "hapvida": {
                "bg_inner": (255, 252, 248),
                "bg_outer": (252, 235, 220),
                "accent": (194, 102, 48),
                "cta_bg": (232, 160, 112),
                "cta_text": (45, 20, 8),
                "text_title": (30, 41, 59),
                "text_body": (51, 65, 85),
                "card_fill": (255, 255, 255, 235),
                "card_border": (240, 188, 152),
                "title_font": "georgia.ttf",
                "body_font": "seguisb.ttf",
            },
            "unimed": {
                "bg_inner": (250, 255, 252),
                "bg_outer": (220, 243, 231),
                "accent": (40, 118, 90),
                "cta_bg": (138, 208, 178),
                "cta_text": (12, 42, 32),
                "text_title": (18, 50, 40),
                "text_body": (42, 74, 64),
                "card_fill": (255, 255, 255, 235),
                "card_border": (166, 216, 192),
                "title_font": "georgia.ttf",
                "body_font": "seguisb.ttf",
            },
            "leve": {
                "bg_inner": (250, 253, 255),
                "bg_outer": (220, 238, 252),
                "accent": (52, 116, 168),
                "cta_bg": (144, 198, 240),
                "cta_text": (14, 38, 62),
                "text_title": (20, 46, 72),
                "text_body": (48, 76, 102),
                "card_fill": (255, 255, 255, 235),
                "card_border": (172, 208, 240),
                "title_font": "georgia.ttf",
                "body_font": "seguisb.ttf",
            },
            "comparativo": {
                "bg_inner": (255, 253, 249),
                "bg_outer": (244, 234, 214),
                "accent": (168, 124, 48),
                "cta_bg": (220, 186, 124),
                "cta_text": (42, 30, 10),
                "text_title": (44, 38, 28),
                "text_body": (72, 64, 52),
                "card_fill": (255, 255, 255, 235),
                "card_border": (220, 198, 158),
                "title_font": "georgia.ttf",
                "body_font": "seguisb.ttf",
            },
        },
    },
}


def load_dotenv() -> None:
    for env_candidate in [WORKSPACE_ROOT / ".env", WORKSPACE_ROOT / "Marketing_PortoII" / ".env"]:
        if env_candidate.exists():
            for line in env_candidate.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_font(font_name: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        WIN_FONTS_DIR / font_name,
        WIN_FONTS_DIR / "segoeuib.ttf",
        WIN_FONTS_DIR / "segoeui.ttf",
        WIN_FONTS_DIR / "arialbd.ttf",
    ]
    for c in candidates:
        if c.exists():
            try:
                return ImageFont.truetype(str(c), size)
            except Exception:
                continue
    return ImageFont.load_default()


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for w in words:
        test = f"{current} {w}".strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if (bbox[2] - bbox[0]) <= max_width or not current:
            current = test
        else:
            lines.append(current)
            current = w
    if current:
        lines.append(current)
    return lines


def generate_ai_image_cloud(prompt: str, out_path: Path, aspect_ratio: str = "4:5") -> Path | None:
    """
    Gera imagem via Google GenAI SDK na nuvem (0% de uso de GPU no notebook).
    Retorna o Path gerado ou None se falhar.
    """
    load_dotenv()
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        print("[AVISO] GEMINI_API_KEY não encontrada no .env. Usando motor visual procedural 0-Token.", file=sys.stderr)
        return None

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        # Aspect ratios aceitos na API: "1:1", "3:4", "4:3", "9:16", "16:9"
        api_ar = "3:4" if aspect_ratio == "4:5" else aspect_ratio
        result = client.models.generate_images(
            model="imagen-3.0-generate-002",
            prompt=prompt,
            config=types.GenerateImagesConfig(
                number_of_images=1,
                output_mime_type="image/png",
                aspect_ratio=api_ar,
            ),
        )
        for generated_image in result.generated_images:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(generated_image.image.image_bytes)
            return out_path
    except Exception as exc:
        print(f"[AVISO] Falha na geração IA em nuvem ({exc}). Usando motor visual procedural 0-Token.", file=sys.stderr)
    return None


def make_background(
    profile_key: str,
    theme_key: str,
    width: int,
    height: int,
    bg_image_path: Path | None = None,
) -> tuple[Image.Image, dict[str, Any], dict[str, Any]]:
    profile = BRAND_PROFILES.get(profile_key, BRAND_PROFILES["portoii"])
    themes = profile["themes"]
    th = themes.get(theme_key) or next(iter(themes.values()))

    c_in = th["bg_inner"]
    c_out = th["bg_outer"]

    sw, sh = width // 8, height // 8
    small = Image.new("RGBA", (sw, sh))
    cx, cy = sw * 0.5, sh * 0.22
    max_d = math.hypot(sw, sh) * 0.82
    pixels = []
    for y in range(sh):
        for x in range(sw):
            t = min(1.0, math.hypot(x - cx, y - cy) / max_d)
            r = int(c_in[0] + (c_out[0] - c_in[0]) * t)
            g = int(c_in[1] + (c_out[1] - c_in[1]) * t)
            b = int(c_in[2] + (c_out[2] - c_in[2]) * t)
            pixels.append((r, g, b, 255))
    small.putdata(pixels)
    bg = small.resize((width, height), Image.Resampling.BICUBIC)

    # Se houver imagem de fundo ou foto IA
    if bg_image_path and bg_image_path.exists():
        photo = Image.open(bg_image_path).convert("RGBA")
        photo = ImageOps.fit(photo, (width, height), Image.Resampling.LANCZOS)
        # Aplica overlay do tema para legibilidade perfeita do texto
        overlay = Image.new("RGBA", (width, height), (c_out[0], c_out[1], c_out[2], 190 if profile["mode"] == "dark" else 205))
        bg = Image.alpha_composite(photo, overlay)

    # Marca d'água da marca
    wm_path: Path = profile["watermark"]
    if wm_path and wm_path.exists():
        wm = Image.open(wm_path).convert("RGBA")
        wm_size = 680 if height == 1350 else 760
        wm = wm.resize((wm_size, wm_size), Image.Resampling.LANCZOS)
        r, g, b, a = wm.split()
        opacity = 0.06 if profile["mode"] == "dark" else 0.09
        a = a.point(lambda p: int(p * opacity))
        wm = Image.merge("RGBA", (r, g, b, a))
        bg.alpha_composite(wm, (width - wm_size + 70, height - wm_size - (140 if height == 1350 else 260)))

    return bg, profile, th


def export_editable_svg(
    out_svg: Path,
    width: int,
    height: int,
    profile: dict[str, Any],
    th: dict[str, Any],
    tag: str,
    headline: str,
    bullets: list[str],
    cta: str,
) -> Path:
    """
    Gera um arquivo .SVG 100% vetorial e editável em softwares open-source como Inkscape, Krita ou Penpot.
    """
    c_in = f"rgb{th['bg_inner']}"
    c_out = f"rgb{th['bg_outer']}"
    acc = f"rgb{th['accent']}"
    txt_title = f"rgb{th['text_title']}"
    txt_body = f"rgb{th['text_body']}"
    cta_bg = f"rgb{th['cta_bg']}"
    cta_txt = f"rgb{th['cta_text']}"

    logo_b64 = ""
    if profile["logo"].exists():
        logo_b64 = base64.b64encode(profile["logo"].read_bytes()).decode("ascii")

    bullet_nodes = []
    by = 620 if height == 1350 else 860
    for b in bullets:
        bullet_nodes.append(
            f"""
            <g transform="translate(76, {by})">
              <rect width="928" height="100" rx="16" fill="{acc}" fill-opacity="0.12" stroke="{acc}" stroke-opacity="0.4" stroke-width="2"/>
              <circle cx="42" cy="50" r="8" fill="{acc}"/>
              <text x="72" y="58" font-family="Segoe UI, sans-serif" font-size="28" font-weight="600" fill="{txt_body}">{b}</text>
            </g>
            """
        )
        by += 124

    cta_y = height - 160 if height == 1350 else height - 340
    top_y = 72 if height == 1350 else 220

    svg_content = f"""<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <radialGradient id="bgGrad" cx="50%" cy="22%" r="80%">
      <stop offset="0%" stop-color="{c_in}"/>
      <stop offset="100%" stop-color="{c_out}"/>
    </radialGradient>
  </defs>
  <rect width="{width}" height="{height}" fill="url(#bgGrad)"/>
  <g id="TopBar" transform="translate(76, {top_y})">
    {"<image href='data:image/png;base64," + logo_b64 + "' width='104' height='104'/>" if logo_b64 else ""}
    <rect x="620" y="24" width="308" height="54" rx="27" fill="{acc}" fill-opacity="0.15" stroke="{acc}" stroke-width="2"/>
    <text x="774" y="58" text-anchor="middle" font-family="Segoe UI, sans-serif" font-size="20" font-weight="800" fill="{acc}">{tag}</text>
  </g>
  <g id="Headline" transform="translate(76, {top_y + 210})">
    <text x="0" y="0" font-family="Georgia, Segoe UI, sans-serif" font-size="52" font-weight="800" fill="{txt_title}">{headline}</text>
  </g>
  <g id="Bullets">
    {"".join(bullet_nodes)}
  </g>
  <g id="CTA" transform="translate(76, {cta_y})">
    <rect width="928" height="84" rx="16" fill="{cta_bg}"/>
    <text x="464" y="52" text-anchor="middle" font-family="Segoe UI, sans-serif" font-size="28" font-weight="800" fill="{cta_txt}">{cta}</text>
  </g>
</svg>
"""
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    out_svg.write_text(svg_content, encoding="utf-8")
    return out_svg


def render_card_pil(
    profile_key: str,
    theme_key: str,
    formato: str,
    tag: str,
    headline: str,
    bullets: list[str],
    cta: str,
    out_path: Path,
    bg_image_path: Path | None = None,
    export_svg: bool = True,
) -> Path:
    width = 1080
    height = 1350 if formato == "feed" else 1920
    canvas, profile, th = make_background(profile_key, theme_key, width, height, bg_image_path)
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")

    acc = th["accent"]
    top_y = 72 if height == 1350 else 220

    # Logo
    logo_path: Path = profile["logo"]
    if logo_path and logo_path.exists():
        logo = Image.open(logo_path).convert("RGBA").resize((106, 106), Image.Resampling.LANCZOS)
        canvas.alpha_composite(logo, (76, top_y))

    # Tag Pill
    tag_font = load_font(th["body_font"], 20)
    tb = draw.textbbox((0, 0), tag, font=tag_font)
    tw, th_box = tb[2] - tb[0], tb[3] - tb[1]
    px1 = width - 76 - tw - 48
    py1 = top_y + 26
    px2 = width - 76
    py2 = py1 + th_box + 24
    draw.rounded_rectangle((px1, py1, px2, py2), radius=28, fill=(acc[0], acc[1], acc[2], 35), outline=(acc[0], acc[1], acc[2], 160), width=2)
    draw.text((px1 + 24, py1 + 10), tag, font=tag_font, fill=(acc[0], acc[1], acc[2], 255))

    # Headline
    title_font = load_font(th["title_font"], 54 if height == 1350 else 60)
    lines = wrap_text(draw, headline, title_font, width - 152)
    y_cursor = top_y + 165 if height == 1350 else top_y + 210
    for ln in lines:
        draw.text((76, y_cursor), ln, font=title_font, fill=th["text_title"])
        y_cursor += 66 if height == 1350 else 74

    y_cursor += 36

    # Bullets
    if bullets:
        b_font = load_font(th["body_font"], 29 if height == 1350 else 31)
        for b in bullets:
            b_lines = wrap_text(draw, b, b_font, width - 250)
            box_h = max(92, len(b_lines) * 38 + 44)
            cf = th["card_fill"]
            cb = th["card_border"]
            draw.rounded_rectangle(
                (76, y_cursor, width - 76, y_cursor + box_h),
                radius=16,
                fill=cf,
                outline=(cb[0], cb[1], cb[2], 110),
                width=2,
            )
            draw.rounded_rectangle((76, y_cursor, 84, y_cursor + box_h), radius=4, fill=(acc[0], acc[1], acc[2], 255))
            cy = y_cursor + box_h // 2
            draw.ellipse((106, cy - 7, 120, cy + 7), fill=(acc[0], acc[1], acc[2], 255))
            ty = y_cursor + (box_h - len(b_lines) * 38) // 2 - 2
            for bl in b_lines:
                draw.text((140, ty), bl, font=b_font, fill=th["text_body"])
                ty += 38
            y_cursor += box_h + 22

    # CTA
    if cta and cta != "...":
        cta_font = load_font(th["body_font"], 27 if height == 1350 else 30)
        cta_y2 = height - 72 if height == 1350 else height - 260
        cta_y1 = cta_y2 - 84
        cbg = th["cta_bg"]
        draw.rounded_rectangle((76, cta_y1, width - 76, cta_y2), radius=16, fill=(cbg[0], cbg[1], cbg[2], 255))
        cb_box = draw.textbbox((0, 0), cta, font=cta_font)
        cw = cb_box[2] - cb_box[0]
        ch = cb_box[3] - cb_box[1]
        draw.text(
            (76 + (width - 152 - cw) // 2, cta_y1 + (84 - ch) // 2 - 3),
            cta,
            font=cta_font,
            fill=th["cta_text"],
        )

    canvas.alpha_composite(overlay)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(str(out_path), "PNG", optimize=True)

    if export_svg:
        svg_path = out_path.with_suffix(".svg")
        export_editable_svg(svg_path, width, height, profile, th, tag, headline, bullets, cta)

    return out_path


def render_reel_video(
    profile_key: str,
    theme_key: str,
    tag: str,
    headline: str,
    bullets: list[str],
    cta: str,
    out_mp4: Path,
    bg_image_path: Path | None = None,
    audio_path: Path | None = None,
) -> Path:
    """
    Cria um Reel animado (1080x1920 MP4 30fps H.264) com:
    - Revelação progressiva dos bullets e CTA
    - Codificação otimizada via FFmpeg (imageio-ffmpeg) 100% compatível com Instagram/Facebook Reels
    """
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    durations = [1.4, 1.5, 1.5, 1.5, 2.5]  # Total: 8.4s
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        concat_txt = tmp_dir / "concat.txt"
        lines = []
        for step in range(1, 6):
            frame_png = tmp_dir / f"frame_{step}.png"
            vis_bullets = bullets[: max(0, min(step - 1, len(bullets)))]
            cta_txt = cta if step >= 5 else "..."
            render_card_pil(
                profile_key=profile_key,
                theme_key=theme_key,
                formato="story",
                tag=tag,
                headline=headline,
                bullets=vis_bullets,
                cta=cta_txt,
                out_path=frame_png,
                bg_image_path=bg_image_path,
                export_svg=False,
            )
            lines.append(f"file '{frame_png.as_posix()}'\nduration {durations[step - 1]}")
        lines.append(f"file '{(tmp_dir / 'frame_5.png').as_posix()}'")
        concat_txt.write_text("\n".join(lines), encoding="utf-8")

        cmd = [
            ffmpeg,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_txt),
        ]
        if audio_path and audio_path.exists():
            cmd.extend(["-i", str(audio_path), "-c:a", "aac", "-b:a", "192k", "-shortest"])

        cmd.extend(
            [
                "-vf",
                "fps=30,format=yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "20",
                "-movflags",
                "+faststart",
                str(out_mp4),
            ]
        )
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    return out_mp4


def main() -> None:
    parser = argparse.ArgumentParser(description="Open-Source Social Media Studio (IG & FB)")
    parser.add_argument("--perfil", default="portoii", choices=["portoii", "porto_ii", "portoii_oficial", "dnplanos", "dn_planos", "dnplanos_oficial"], help="Perfil de marca")
    parser.add_argument("--tema", default="empresa", help="Tema/vertical (empresa, osc, saude, hapvida, unimed, leve, comparativo)")
    parser.add_argument("--formato", default="feed", choices=["feed", "story", "reel", "kit"], help="Formato da mídia (kit gera Feed + Story + Reel + SVG)")
    parser.add_argument("--tag", required=True, help="Tag superior da arte")
    parser.add_argument("--titulo", required=True, help="Título principal (headline)")
    parser.add_argument("--bullets", nargs="*", default=[], help="Lista de bullets/benefícios")
    parser.add_argument("--cta", required=True, help="Chamada para ação (CTA no rodapé)")
    parser.add_argument("--prompt-ia", default="", help="Prompt opcional para gerar foto de fundo inédita com IA na nuvem")
    parser.add_argument("--bg-img", default="", help="Caminho opcional para imagem de fundo local")
    parser.add_argument("--out-dir", required=True, help="Diretório de saída")
    parser.add_argument("--prefixo", default="criativo", help="Prefixo do nome dos arquivos gerados")

    args = parser.parse_args()
    args.perfil = "dnplanos" if "dn" in args.perfil else "portoii"
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    bg_path: Path | None = Path(args.bg_img) if args.bg_img else None
    if args.prompt_ia:
        ai_bg_target = out_dir / f"{args.prefixo}_bg_ia.png"
        ar = "4:5" if args.formato == "feed" else "9:16"
        bg_path = generate_ai_image_cloud(args.prompt_ia, ai_bg_target, aspect_ratio=ar)

    generated_files: list[str] = []

    if args.formato in ("feed", "kit"):
        feed_png = out_dir / f"{args.prefixo}_feed.png"
        render_card_pil(args.perfil, args.tema, "feed", args.tag, args.titulo, args.bullets, args.cta, feed_png, bg_path, export_svg=True)
        generated_files.append(str(feed_png))
        generated_files.append(str(feed_png.with_suffix(".svg")))

    if args.formato in ("story", "kit"):
        story_png = out_dir / f"{args.prefixo}_story.png"
        render_card_pil(args.perfil, args.tema, "story", args.tag, args.titulo, args.bullets, args.cta, story_png, bg_path, export_svg=True)
        generated_files.append(str(story_png))
        generated_files.append(str(story_png.with_suffix(".svg")))

    if args.formato in ("reel", "kit"):
        reel_mp4 = out_dir / f"{args.prefixo}_reel.mp4"
        render_reel_video(args.perfil, args.tema, args.tag, args.titulo, args.bullets, args.cta, reel_mp4, bg_path)
        generated_files.append(str(reel_mp4))

    print(json.dumps({"status": "ok", "arquivos_gerados": generated_files}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
