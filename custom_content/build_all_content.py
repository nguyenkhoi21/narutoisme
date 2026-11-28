"""Build 10 heroes (169..178) with authentic official anime portraits, multi-action .bpa/.emc, and 2 Red Equipment Sets (LV110 & LV120)."""
import io
import math
import os
import struct
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
import hyc_tool

ARTIFACT_DIR = r"C:\Users\pethu\.gemini\antigravity\brain\e4be8fa5-2b62-49dc-aae2-c4c5a8b1758f"
SCRATCH_DIR = os.path.join(ARTIFACT_DIR, "scratch")
OFFICIAL_DIR = r"d:\Naruto WebGame\work_data\official_portraits"
OUT_WEB = r"d:\Naruto WebGame\work_data\gen_deploy\web"
OUT_SRV = r"d:\Naruto WebGame\work_data\gen_deploy\server"
PREVIEW_DIR = r"d:\Naruto WebGame\work_data\gen_assets"

for d in (OUT_WEB, OUT_SRV, PREVIEW_DIR):
    os.makedirs(d, exist_ok=True)


def chroma_key_green(img: Image.Image) -> Image.Image:
    """Remove flat #00FF00 chroma-green background cleanly with edge despill."""
    rgba = img.convert("RGBA")
    px = rgba.load()
    w, h = rgba.size
    for y in range(h):
        for x in range(w):
            r, g, b, _ = px[x, y]
            mx_rb = max(r, b)
            if g > 110 and (g - mx_rb) > 45:
                px[x, y] = (0, 0, 0, 0)
            elif g > 80 and (g - mx_rb) > 18:
                excess = g - mx_rb
                alpha = max(0, min(255, int(255 * (1.0 - (excess - 18) / 28.0))))
                px[x, y] = (r, min(g, mx_rb), b, alpha)
    return rgba


def trim_and_fit(img: Image.Image, target_w: int, target_h: int, align_bottom: bool = False) -> Image.Image:
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    w, h = img.size
    scale = min(target_w / w, target_h / h)
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    ox = (target_w - nw) // 2
    oy = (target_h - nh) if align_bottom else (target_h - nh) // 2
    canvas.paste(resized, (ox, oy), resized)
    return canvas


def to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def make_official_bust(img_path: str, crop_box_frac=None, target_size: int = 256) -> Image.Image:
    """Create a crisp 256x256 character bust from an official anime image or clean card crop."""
    im = Image.open(img_path).convert("RGBA")
    w, h = im.size
    if crop_box_frac is not None:
        x0, y0, x1, y1 = crop_box_frac
        im = im.crop((int(w * x0), int(h * y0), int(w * x1), int(h * y1)))

    # If image has transparent background (e.g. Momoshiki full render), keep full alpha cleanly
    alpha = im.getchannel("A")
    extrema = alpha.getextrema()
    if extrema[0] < 240:
        return trim_and_fit(im, target_size, target_size, align_bottom=True)

    # Otherwise center-crop square portrait and apply a clean rounded frame mask
    cw, ch = im.size
    side = min(cw, ch)
    left = (cw - side) // 2
    top = max(0, (ch - side) // 4)
    sq = im.crop((left, top, left + side, top + side)).resize((target_size, target_size), Image.Resampling.LANCZOS)
    mask = Image.new("L", (target_size, target_size), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((4, 4, target_size - 5, target_size - 5), radius=14, fill=255)
    out = Image.new("RGBA", (target_size, target_size), (0, 0, 0, 0))
    out.paste(sq, (0, 0), mask)
    border = ImageDraw.Draw(out)
    border.rounded_rectangle((4, 4, target_size - 5, target_size - 5), radius=14, outline=(28, 20, 16, 230), width=3)
    return out


def make_cutin_head(img_path: str, eye_box_frac=None) -> bytes:
    """Render a 651x165 ultimate skill cut-in head banner from official anime art."""
    im = Image.open(img_path).convert("RGBA")
    w, h = im.size
    if eye_box_frac is not None:
        x0, y0, x1, y1 = eye_box_frac
        face = im.crop((int(w * x0), int(h * y0), int(w * x1), int(h * y1)))
    else:
        face = im.crop((0, int(h * 0.04), w, int(h * 0.56)))

    alpha = face.getchannel("A")
    canvas = Image.new("RGBA", (651, 165), (0, 0, 0, 0))
    if alpha.getextrema()[0] < 240:
        fitted = trim_and_fit(face, 260, 165, align_bottom=True)
        canvas.paste(fitted, (195, 0), fitted)
    else:
        fw, fh = face.size
        scale = max(320 / fw, 165 / fh)
        rw, rh = int(fw * scale), int(fh * scale)
        res = face.resize((rw, rh), Image.Resampling.LANCZOS)
        crop = res.crop((max(0, (rw - 320) // 2), max(0, (rh - 165) // 2), max(0, (rw - 320) // 2) + 320, max(0, (rh - 165) // 2) + 165))
        # Horizontal soft fade on left & right edges so cut-in blends into backdrop
        mask = Image.new("L", (320, 165), 255)
        mx = mask.load()
        for x in range(36):
            val = int(255 * (x / 36.0))
            for y in range(165):
                mx[x, y] = val
                mx[319 - x, y] = val
        canvas.paste(crop, (165, 0), mask)
    return to_png_bytes(canvas)


def slice_grid_sheet(sheet_path: str, expected_rows: int = 2, target_h: int = 152, min_area: int = 1200, expected_cols=None):
    """Slice a multi-row sprite sheet by horizontal & vertical alpha gaps cleanly."""
    rgba = chroma_key_green(Image.open(sheet_path))
    w, h = rgba.size
    alpha = rgba.getchannel("A")
    px = alpha.load()

    row_has = [any(px[x, y] > 20 for x in range(0, w, 2)) for y in range(h)]
    y_bands = []
    in_band = False
    y0 = 0
    for y, has in enumerate(row_has):
        if has and not in_band:
            in_band = True
            y0 = y
        elif not has and in_band:
            if y - y0 > 30:
                y_bands.append((y0, y))
            in_band = False
    if in_band and h - y0 > 30:
        y_bands.append((y0, h))

    if len(y_bands) != expected_rows:
        rh = h // expected_rows
        y_bands = [(i * rh, (i + 1) * rh if i < expected_rows - 1 else h) for i in range(expected_rows)]

    all_rows = []
    for r_idx, (yb0, yb1) in enumerate(y_bands):
        col_has = [any(px[x, y] > 20 for y in range(yb0, yb1, 2)) for x in range(w)]
        x_bands = []
        in_x = False
        x0 = 0
        for x, has in enumerate(col_has):
            if has and not in_x:
                in_x = True
                x0 = x
            elif not has and in_x:
                if x - x0 > 15:
                    x_bands.append([x0, x])
                in_x = False
        if in_x and w - x0 > 15:
            x_bands.append([x0, w])

        if expected_cols is not None and r_idx < len(expected_cols):
            want_c = expected_cols[r_idx]
            while len(x_bands) > want_c:
                gaps = [(x_bands[i + 1][0] - x_bands[i][1], i) for i in range(len(x_bands) - 1)]
                _, best_i = min(gaps)
                x_bands[best_i][1] = x_bands[best_i + 1][1]
                x_bands.pop(best_i + 1)

        row_imgs = []
        for xb0, xb1 in x_bands:
            cell = rgba.crop((xb0, yb0, xb1, yb1))
            bbox = cell.getbbox()
            if not bbox:
                continue
            cropped = cell.crop(bbox)
            cw, ch = cropped.size
            if cw * ch < min_area:
                continue
            scale = target_h / ch
            nw = max(1, int(round(cw * scale)))
            row_imgs.append(cropped.resize((nw, target_h), Image.Resampling.LANCZOS))
        all_rows.append(row_imgs)
    return all_rows


def scale_pose(img: Image.Image, height_px: int) -> Image.Image:
    w, h = img.size
    nw = max(1, int(round(w * (height_px / h))))
    return img.resize((nw, height_px), Image.Resampling.LANCZOS)


def add_chakra_fx(pose: Image.Image, glow_rgb, radius: int = 24, slash: bool = False, orb: bool = False, cube: bool = False, tilt_deg: float = 0.0, red_flash: float = 0.0) -> Image.Image:
    """Create dynamic combat/skill/hit variants from a base clean character sprite."""
    im = pose.copy()
    if tilt_deg != 0.0:
        im = im.rotate(tilt_deg, resample=Image.Resampling.BICUBIC, expand=True)
    if red_flash > 0.0:
        r, g, b, a = im.split()
        r = r.point(lambda p: min(255, int(p + (255 - p) * red_flash)))
        im = Image.merge("RGBA", (r, g, b, a))

    pw, ph = im.size
    pad = max(24, radius + 8)
    canvas = Image.new("RGBA", (pw + pad * 2, ph + pad * 2), (0, 0, 0, 0))

    if orb or slash or cube:
        fx = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(fx)
        cx, cy = pad + int(pw * 0.78), pad + int(ph * 0.42)
        if orb:
            for r_step in range(radius, 2, -3):
                t = 1.0 - r_step / radius
                col = (
                    int(glow_rgb[0] * (1 - t) + 255 * t),
                    int(glow_rgb[1] * (1 - t) + 255 * t),
                    int(glow_rgb[2] * (1 - t) + 255 * t),
                    int(180 + 70 * t),
                )
                d.ellipse((cx - r_step, cy - r_step, cx + r_step, cy + r_step), fill=col)
        if slash:
            d.arc((cx - radius - 14, cy - radius - 14, cx + radius + 14, cy + radius + 14), -65, 65, fill=(*glow_rgb, 235), width=6)
            d.arc((cx - radius - 6, cy - radius - 6, cx + radius + 6, cy + radius + 6), -50, 50, fill=(255, 255, 255, 240), width=3)
        if cube:
            s = radius
            pts = [(cx - s, cy - int(s * 0.7)), (cx, cy - s - 6), (cx + s, cy - int(s * 0.7)), (cx + s, cy + int(s * 0.7)), (cx, cy + s + 6), (cx - s, cy + int(s * 0.7))]
            d.polygon(pts, fill=(*glow_rgb, 95), outline=(255, 255, 255, 240))
            d.ellipse((cx - s // 3, cy - s // 3, cx + s // 3, cy + s // 3), fill=(255, 255, 255, 245))
        fx = fx.filter(ImageFilter.GaussianBlur(1.2))
        canvas.paste(im, (pad, pad), im)
        canvas = Image.alpha_composite(canvas, fx)
    else:
        canvas.paste(im, (pad, pad), im)

    bbox = canvas.getbbox()
    return canvas.crop(bbox) if bbox else pose


def synthesize_combat_and_skill_poses(run_frames, idle_frames, guard_frames, glow_rgb, skill_style="orb"):
    """Synthesize distinct attack, beaten, dodge, die, and skill frames from a 2x4 move_guard sheet."""
    atk_frames = [
        add_chakra_fx(idle_frames[1], glow_rgb, radius=14, tilt_deg=7.0),
        add_chakra_fx(run_frames[1], glow_rgb, radius=24, slash=True, tilt_deg=-8.0),
        add_chakra_fx(run_frames[2], glow_rgb, radius=22, slash=True, tilt_deg=-12.0),
        add_chakra_fx(run_frames[3], glow_rgb, radius=26, orb=True, tilt_deg=-10.0),
    ]
    beaten_frames = [
        add_chakra_fx(guard_frames[0], glow_rgb, tilt_deg=12.0, red_flash=0.45),
        add_chakra_fx(guard_frames[1], glow_rgb, tilt_deg=20.0, red_flash=0.70),
    ]
    dodge_frame = add_chakra_fx(run_frames[0], glow_rgb, tilt_deg=16.0)
    die_frame = scale_pose(add_chakra_fx(guard_frames[1], glow_rgb, tilt_deg=72.0, red_flash=0.25), 88)

    use_cube = skill_style == "cube"
    use_orb = skill_style in ("orb", "flame")
    skill_frames = [
        idle_frames[0],
        add_chakra_fx(guard_frames[0], glow_rgb, radius=14, orb=use_orb, cube=use_cube),
        add_chakra_fx(guard_frames[1], glow_rgb, radius=20, orb=use_orb, cube=use_cube, tilt_deg=-4.0),
        add_chakra_fx(run_frames[1], glow_rgb, radius=26, orb=use_orb, cube=use_cube, slash=True, tilt_deg=-8.0),
        add_chakra_fx(run_frames[2], glow_rgb, radius=32, orb=use_orb, cube=use_cube, slash=True, tilt_deg=-12.0),
        add_chakra_fx(run_frames[3], glow_rgb, radius=36, orb=use_orb, cube=use_cube, tilt_deg=-10.0),
    ]
    return atk_frames, beaten_frames, dodge_frame, die_frame, skill_frames


def make_full_bpa_set(
    res_prefix: str,
    run_frames,
    idle_frames,
    guard_frames,
    atk_frames,
    beaten_frames,
    dodge_frame,
    die_frame,
    skill_frames,
):
    """Build normal, battle, skill0 .bpa using exact 1024x1024 pivot math & AS3 encodeURI()."""
    all_actions = [
        ("idle0", 8, 8),
        ("move", 8, 6),
        ("idle1", 8, 8),
        ("attack1", 8, 4),
        ("attack2", 8, 4),
        ("attack3", 8, 4),
        ("protect", 8, 1),
        ("beaten", 8, 6),
        ("feint", 8, 8),
        ("die", 8, 4),
    ] + [(f"skill{i}", 8, 20) for i in range(9)]

    def pack_atlas_and_bpa(frames_meta, active_map, atlas_w=1024, atlas_h=1024):
        atlas = Image.new("RGBA", (atlas_w, atlas_h), (0, 0, 0, 0))
        x_cursor = 0
        y_cursor = 0
        row_h = 0
        seq_xml_lines = []
        for name, im, dx, dy in frames_meta:
            fw, fh = im.size
            if x_cursor + fw > atlas_w:
                x_cursor = 0
                y_cursor += row_h + 2
                row_h = 0
            if y_cursor + fh > atlas_h:
                raise RuntimeError(f"Atlas {atlas_w}x{atlas_h} overflow packing {name}!")
            atlas.paste(im, (x_cursor, y_cursor), im)
            x_off = (atlas_w // 2) - fw // 2 + dx
            y_off = (atlas_h // 2) - fh + 8 + dy
            seq_xml_lines.append(
                f'  <sequence name="{name}" x="{x_cursor}" y="{y_cursor}" '
                f'xOffset="{x_off}" yOffset="{y_off}" width="{fw}" height="{fh}"/>'
            )
            x_cursor += fw + 2
            row_h = max(row_h, fh)

        anim_lines = [f'<animation width="{atlas_w}" height="{atlas_h}">']
        for act_id, fps, total in all_actions:
            anim_lines.append(f'  <action id="{act_id}" fps="{fps}">')
            sources = active_map.get(act_id, [])
            for fi in range(total):
                src = sources[fi] if fi < len(sources) else ""
                anim_lines.append(f'    <sequence source="{src}" frame="{fi}"/>')
            anim_lines.append("  </action>")
        anim_lines.append("</animation>")
        anim_xml = "\n".join(anim_lines)
        tex_xml = (
            f'<texture id="0" width="{atlas_w}" height="{atlas_h}">\n'
            + "\n".join(seq_xml_lines)
            + "\n</texture>"
        )
        return hyc_tool.build_bpa(anim_xml, tex_xml, to_png_bytes(atlas))

    normal_frames = [
        (f"{res_prefix}_idle0_01.png", idle_frames[0], 0, 0),
        (f"{res_prefix}_idle0_02.png", idle_frames[1], 0, -2),
        (f"{res_prefix}_move_01.png", run_frames[0], 0, 0),
        (f"{res_prefix}_move_02.png", run_frames[1], 0, -3),
        (f"{res_prefix}_move_03.png", run_frames[2], 0, 0),
        (f"{res_prefix}_move_04.png", run_frames[3], 0, -3),
    ]
    normal_map = {
        "idle0": [
            f"{res_prefix}_idle0_01.png", f"{res_prefix}_idle0_01.png",
            f"{res_prefix}_idle0_02.png", f"{res_prefix}_idle0_02.png",
            f"{res_prefix}_idle0_02.png", f"{res_prefix}_idle0_01.png",
            f"{res_prefix}_idle0_01.png", f"{res_prefix}_idle0_01.png",
        ],
        "move": [
            f"{res_prefix}_move_01.png", f"{res_prefix}_move_02.png",
            f"{res_prefix}_move_03.png", f"{res_prefix}_move_04.png",
            f"{res_prefix}_move_01.png", f"{res_prefix}_move_02.png",
        ],
    }
    bpa_normal = pack_atlas_and_bpa(normal_frames, normal_map, 1024, 1024)

    battle_frames = [
        (f"{res_prefix}_idle1_01.png", idle_frames[0], 0, 0),
        (f"{res_prefix}_idle1_02.png", idle_frames[1], 0, -2),
        (f"{res_prefix}_atk_01.png", atk_frames[0], -8, 0),
        (f"{res_prefix}_atk_02.png", atk_frames[1], 8, 0),
        (f"{res_prefix}_atk_03.png", atk_frames[2], 6, -4),
        (f"{res_prefix}_atk_04.png", atk_frames[3], 14, 0),
        (f"{res_prefix}_protect_01.png", guard_frames[0], 0, 0),
        (f"{res_prefix}_beaten_01.png", beaten_frames[0], -8, 0),
        (f"{res_prefix}_beaten_02.png", beaten_frames[1], -16, 0),
        (f"{res_prefix}_feint_01.png", dodge_frame, -14, -6),
        (f"{res_prefix}_feint_02.png", dodge_frame, -22, -10),
        (f"{res_prefix}_die_01.png", die_frame, -6, 6),
    ]
    battle_map = {
        "idle1": [
            f"{res_prefix}_idle1_01.png", f"{res_prefix}_idle1_01.png",
            f"{res_prefix}_idle1_02.png", f"{res_prefix}_idle1_02.png",
            f"{res_prefix}_idle1_02.png", f"{res_prefix}_idle1_01.png",
            f"{res_prefix}_idle1_01.png", f"{res_prefix}_idle1_01.png",
        ],
        "attack1": [f"{res_prefix}_atk_01.png", f"{res_prefix}_atk_02.png", f"{res_prefix}_atk_04.png", f"{res_prefix}_idle1_01.png"],
        "attack2": [f"{res_prefix}_atk_01.png", f"{res_prefix}_atk_03.png", f"{res_prefix}_atk_02.png", f"{res_prefix}_idle1_01.png"],
        "attack3": [f"{res_prefix}_atk_02.png", f"{res_prefix}_atk_03.png", f"{res_prefix}_atk_04.png", f"{res_prefix}_idle1_01.png"],
        "protect": [f"{res_prefix}_protect_01.png"],
        "beaten": [
            f"{res_prefix}_beaten_01.png", f"{res_prefix}_beaten_02.png",
            f"{res_prefix}_beaten_02.png", f"{res_prefix}_beaten_01.png",
            f"{res_prefix}_idle1_01.png", f"{res_prefix}_idle1_01.png",
        ],
        "feint": [
            f"{res_prefix}_feint_01.png", f"{res_prefix}_feint_02.png",
            f"{res_prefix}_feint_02.png", f"{res_prefix}_feint_01.png",
            f"{res_prefix}_idle1_01.png", f"{res_prefix}_idle1_01.png",
            f"{res_prefix}_idle1_02.png", f"{res_prefix}_idle1_01.png",
        ],
        "die": [
            f"{res_prefix}_beaten_01.png", f"{res_prefix}_beaten_02.png",
            f"{res_prefix}_die_01.png", f"{res_prefix}_die_01.png",
        ],
    }
    bpa_battle = pack_atlas_and_bpa(battle_frames, battle_map, 1024, 1024)

    sf_names = []
    skill_meta = []
    for idx, sf in enumerate(skill_frames):
        nm = f"{res_prefix}_skill0_{idx+1:02d}.png"
        sf_names.append(nm)
        skill_meta.append((nm, sf, idx * 2 if idx >= len(skill_frames) - 2 else 0, 0))

    if len(sf_names) >= 7:
        timeline = [
            sf_names[0], sf_names[1], sf_names[2], sf_names[3], sf_names[3],
            sf_names[4], sf_names[5], sf_names[5], sf_names[6], sf_names[6],
        ]
    elif len(sf_names) == 6:
        timeline = [
            sf_names[0], sf_names[1], sf_names[2], sf_names[2], sf_names[3],
            sf_names[3], sf_names[4], sf_names[4], sf_names[5], sf_names[5],
        ]
    else:
        timeline = (sf_names * 3)[:10]

    bpa_skill0 = pack_atlas_and_bpa(skill_meta, {"skill0": timeline}, 1024, 1024)
    return bpa_normal, bpa_battle, bpa_skill0


def clone_emc_with_hero(sample_emc_path: str, char_id: int, res_name: str) -> bytes:
    """Reuse real multi-phase VFX timeline from a stock .emc and bind to hero."""
    raw = open(sample_emc_path, "rb").read()
    p = 2 + struct.unpack_from(">H", raw, 0)[0] + 1
    dec = zlib.decompress(raw[p:], -15)
    xlen = struct.unpack_from(">i", dec, 0)[0]
    xml_str = urllib.parse.unquote(dec[4 : 4 + xlen].decode("utf-8"))
    root = ET.fromstring(xml_str)
    root.set("charID", str(char_id))
    root.set("resName", res_name)
    new_xml = ET.tostring(root, encoding="unicode")
    xml_enc = urllib.parse.quote(new_xml, safe=hyc_tool.ENCODE_URI_SAFE).encode("utf-8")
    w = hyc_tool.BinWriter()
    w.utf("EMP format is a project for EffectMaker. please use EffectMaker Explorer to view.")
    w.buf += b"\x00"
    w.buf += hyc_tool.raw_deflate(struct.pack(">i", len(xml_enc)) + xml_enc)
    return bytes(w.buf)


def make_skill_icon(color_core, color_outer, symbol: str = "orb") -> bytes:
    img = Image.new("RGBA", (64, 64), (16, 16, 26, 255))
    draw = ImageDraw.Draw(img)
    for r in range(28, 2, -2):
        t = 1.0 - r / 28.0
        col = (
            int(color_outer[0] * (1 - t) + color_core[0] * t),
            int(color_outer[1] * (1 - t) + color_core[1] * t),
            int(color_outer[2] * (1 - t) + color_core[2] * t),
            255,
        )
        draw.ellipse((32 - r, 32 - r, 32 + r, 32 + r), fill=col)
    if symbol == "swirl":
        draw.arc((12, 12, 52, 52), 20, 220, fill=(220, 250, 255, 255), width=3)
        draw.arc((18, 18, 46, 46), 190, 350, fill=(255, 255, 255, 255), width=2)
    elif symbol == "cube":
        draw.rectangle((19, 19, 45, 45), outline=(255, 255, 255, 240), width=3)
        draw.ellipse((27, 27, 37, 37), fill=(255, 255, 255, 255))
    elif symbol == "bolt":
        draw.line([(36, 10), (22, 32), (34, 32), (24, 54)], fill=(255, 255, 220, 255), width=4)
    else:
        draw.ellipse((19, 19, 45, 45), outline=(255, 225, 240, 240), width=2)
        draw.ellipse((27, 27, 37, 37), fill=(255, 250, 255, 255))
    draw.rectangle((0, 0, 63, 63), outline=(60, 42, 24, 255), width=2)
    return to_png_bytes(img)


def make_skill_name_banner(title: str, fill_rgb, glow_rgb, large: bool = False) -> bytes:
    """Render a transparent RGBA skill-name cut-in banner matching skillname/*.wdp."""
    w, h = (440, 104) if large else (260, 64)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font_size = 30 if large else 18
    font = None
    for candidate in ("arialbd.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\impact.ttf"):
        try:
            font = ImageFont.truetype(candidate, font_size)
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), title, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = max(4, (w - tw) // 2)
    ty = max(4, (h - th) // 2 - 2)
    for ox, oy in ((-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, 2), (-2, 2), (2, -2)):
        draw.text((tx + ox, ty + oy), title, font=font, fill=(*glow_rgb, 150))
    draw.text((tx, ty), title, font=font, fill=(*fill_rgb, 255), stroke_width=3 if large else 2, stroke_fill=(12, 12, 18, 255))
    return to_png_bytes(img)


def slice_equip_icons_4x4(sheet_path: str) -> list:
    """Slice 4x4 grid of red/gold equipment icons into 16 clean 64x64 RGBA PNG byte blobs."""
    im = Image.open(sheet_path).convert("RGBA")
    w, h = im.size
    cw, ch = w / 4.0, h / 4.0
    icons = []
    for r in range(4):
        for c in range(4):
            # Inset 6% on each side to trim grid divider lines cleanly
            pad_x, pad_y = cw * 0.06, ch * 0.06
            tile = im.crop((int(c * cw + pad_x), int(r * ch + pad_y), int((c + 1) * cw - pad_x), int((r + 1) * ch - pad_y)))
            icon = tile.resize((64, 64), Image.Resampling.LANCZOS)
            # Crisp red rarity frame matching game equipment icons
            d = ImageDraw.Draw(icon)
            d.rectangle((0, 0, 63, 63), outline=(215, 38, 38, 255), width=2)
            icons.append(icon)
    return icons


def write_versioned(rel_dir: str, res_id: str, ext: str, data: bytes, entries: list):
    target_dir = os.path.join(OUT_WEB, rel_dir.replace("/", os.sep))
    os.makedirs(target_dir, exist_ok=True)
    h = hyc_tool.sha1_hex(data)
    with open(os.path.join(target_dir, f"{res_id}.{ext}"), "wb") as f:
        f.write(data)
    with open(os.path.join(target_dir, f"{res_id}_{h}.{ext}"), "wb") as f:
        f.write(data)
    entries.append({
        "id": res_id,
        "path": rel_dir if rel_dir.endswith("/") else rel_dir + "/",
        "size": str(len(data)),
        "version": f"_{h}",
        "extension": ext,
    })


def main():
    res_entries = []
    ui_entries = []

    # =========================================================================
    # A. HEROES 169..178
    # =========================================================================
    # 1. Boruto (169) & Momoshiki (170): keep multi-action sprites + official anime portraits!
    b_bust = make_official_bust(os.path.join(OFFICIAL_DIR, "boruto.png"), (0.18, 0.02, 0.82, 0.92))
    b_bust.save(os.path.join(PREVIEW_DIR, "official_boruto_256.png"))
    write_versioned("content/protrait/character", "hy_av_bust_boruto_101", "wdp", to_png_bytes(b_bust), res_entries)
    write_versioned("content/skillCloseUp/head", "hy_av_head_boruto1", "wdp", make_cutin_head(os.path.join(OFFICIAL_DIR, "boruto.png"), (0.28, 0.22, 0.72, 0.56)), res_entries)

    b_mg = slice_grid_sheet(os.path.join(ARTIFACT_DIR, "boruto_sheet_move_guard_1795805863241.jpg"), 2, target_h=150, expected_cols=(4, 4))
    b_cb = slice_grid_sheet(os.path.join(ARTIFACT_DIR, "boruto_sheet_combat_1795805850089.jpg"), 2, target_h=152, expected_cols=(4, 4))
    b_sk = slice_grid_sheet(os.path.join(ARTIFACT_DIR, "boruto_sheet_skill_1795805863937.jpg"), 2, target_h=155, expected_cols=(4, 3))
    b_norm, b_bat, b_sk0 = make_full_bpa_set("hy_cha_boruto1", b_mg[0][:4], b_mg[1][:2], b_mg[1][2:4], b_cb[0][:4], b_cb[1][:2], b_cb[1][2], scale_pose(b_cb[1][3], 112), b_sk[0] + b_sk[1])
    write_versioned("world/unit/character/normal", "hy_cha_normal_boruto1", "bpa", b_norm, res_entries)
    write_versioned("world/unit/character/battle", "hy_cha_battle_boruto1", "bpa", b_bat, res_entries)
    write_versioned("world/unit/character/skill", "hy_cha_skill0_boruto1", "bpa", b_sk0, res_entries)
    write_versioned("world/effect/skill/boruto_rasengan", "hy_ef_skill0_boruto1", "emc", clone_emc_with_hero(os.path.join(SCRATCH_DIR, "sample_mingren1.emc"), 169, "hy_cha_skill0_boruto1"), res_entries)

    m_bust = make_official_bust(os.path.join(OFFICIAL_DIR, "momoshiki.png"), (0.0, 0.0, 1.0, 0.54))
    m_bust.save(os.path.join(PREVIEW_DIR, "official_momoshiki_256.png"))
    write_versioned("content/protrait/character", "hy_av_bust_momoshiki_101", "wdp", to_png_bytes(m_bust), res_entries)
    write_versioned("content/skillCloseUp/head", "hy_av_head_momoshiki1", "wdp", make_cutin_head(os.path.join(OFFICIAL_DIR, "momoshiki.png"), (0.28, 0.06, 0.65, 0.25)), res_entries)

    m_mg = slice_grid_sheet(os.path.join(ARTIFACT_DIR, "momoshiki_sheet_move_guard_1795805852889.jpg"), 2, target_h=172, expected_cols=(4, 4))
    m_cb = slice_grid_sheet(os.path.join(ARTIFACT_DIR, "momoshiki_sheet_combat_1795805848673.jpg"), 2, target_h=172, expected_cols=(4, 4))
    m_sk = slice_grid_sheet(os.path.join(ARTIFACT_DIR, "momoshiki_sheet_skill_1795805863243.jpg"), 2, target_h=176, expected_cols=(4, 3))
    m_norm, m_bat, m_sk0 = make_full_bpa_set("hy_cha_momoshiki1", m_mg[0][:4], m_mg[1][:2], [m_mg[1][3], m_mg[1][2]], m_cb[0][:4], m_cb[1][:2], m_cb[1][2], scale_pose(m_cb[1][3], 130), [m_sk[0][0], m_sk[0][1], m_sk[0][2], m_sk[1][0], m_sk[1][1], m_sk[1][2]])
    write_versioned("world/unit/character/normal", "hy_cha_normal_momoshiki1", "bpa", m_norm, res_entries)
    write_versioned("world/unit/character/battle", "hy_cha_battle_momoshiki1", "bpa", m_bat, res_entries)
    write_versioned("world/unit/character/skill", "hy_cha_skill0_momoshiki1", "bpa", m_sk0, res_entries)
    write_versioned("world/effect/skill/momoshiki_orb", "hy_ef_skill0_momoshiki1", "emc", clone_emc_with_hero(os.path.join(SCRATCH_DIR, "sample_tiandao1.emc"), 170, "hy_cha_skill0_momoshiki1"), res_entries)

    # 2. Cut-in heads for stock heroes 171 Madara, 173 Hiruzen, 174 Raikage (+ Raikage EMC!)
    write_versioned("content/skillCloseUp/head", "hy_av_head_ban1", "wdp", make_cutin_head(os.path.join(OFFICIAL_DIR, "madara_card_crop.png"), (0.05, 0.15, 0.95, 0.72)), res_entries)
    write_versioned("content/skillCloseUp/head", "hy_av_head_rizhan2", "wdp", make_cutin_head(os.path.join(OFFICIAL_DIR, "hiruzen.png"), (0.20, 0.14, 0.80, 0.56)), res_entries)
    write_versioned("content/skillCloseUp/head", "hy_av_head_ai1", "wdp", make_cutin_head(os.path.join(OFFICIAL_DIR, "raikage.png"), (0.22, 0.12, 0.78, 0.58)), res_entries)
    write_versioned("world/effect/skill/chaomanli", "hy_ef_skill0_ai1", "emc", clone_emc_with_hero(os.path.join(SCRATCH_DIR, "hy_ef_skill0_leishen1.emc"), 2023, "hy_cha_skill0_ai1"), res_entries)

    # 3. Four new custom heroes (175 Obito, 176 Mei, 177 Onoki, 178 KCM Minato)
    custom_new_heroes = [
        {
            "id": 175, "resIndex": "obito1", "bust_id": "hy_av_bust_obito_101", "head_id": "hy_av_head_obito1",
            "portrait_src": os.path.join(OFFICIAL_DIR, "obito.png"), "portrait_crop": (0.14, 0.02, 0.86, 0.96), "eye_crop": (0.24, 0.30, 0.76, 0.64),
            "sheet": os.path.join(ARTIFACT_DIR, "obito_sheet_move_guard_1795832524346.jpg"),
            "target_h": 168, "glow": (255, 95, 35), "skill_style": "flame",
            "emc_dir": "world/effect/skill/obito_fire", "emc_id": "hy_ef_skill0_obito1", "emc_tpl": os.path.join(SCRATCH_DIR, "hy_ef_skill0_ban1.emc"),
        },
        {
            "id": 176, "resIndex": "mei1", "bust_id": "hy_av_bust_mei_101", "head_id": "hy_av_head_mei1",
            "portrait_src": os.path.join(OFFICIAL_DIR, "mei.png"), "portrait_crop": (0.10, 0.02, 0.90, 0.98), "eye_crop": (0.22, 0.24, 0.78, 0.58),
            "sheet": os.path.join(ARTIFACT_DIR, "mei_sheet_move_guard_1795832510004.jpg"),
            "target_h": 164, "glow": (255, 115, 25), "skill_style": "flame",
            "emc_dir": "world/effect/skill/mei_lava", "emc_id": "hy_ef_skill0_mei1", "emc_tpl": os.path.join(SCRATCH_DIR, "hy_ef_skill0_erwei.emc"),
        },
        {
            "id": 177, "resIndex": "onoki1", "bust_id": "hy_av_bust_onoki_101", "head_id": "hy_av_head_onoki1",
            "portrait_src": os.path.join(OFFICIAL_DIR, "onoki.png"), "portrait_crop": (0.12, 0.02, 0.88, 0.98), "eye_crop": (0.24, 0.22, 0.76, 0.58),
            "sheet": os.path.join(ARTIFACT_DIR, "onoki_sheet_move_guard_1795832507419.jpg"),
            "target_h": 136, "glow": (230, 245, 255), "skill_style": "cube",
            "emc_dir": "world/effect/skill/onoki_dust", "emc_id": "hy_ef_skill0_onoki1", "emc_tpl": os.path.join(SCRATCH_DIR, "sample_tiandao1.emc"),
        },
        {
            "id": 178, "resIndex": "minatokcm1", "bust_id": "hy_av_bust_minatokcm_101", "head_id": "hy_av_head_minatokcm1",
            "portrait_src": os.path.join(OFFICIAL_DIR, "kcm_minato_card_crop.png"), "portrait_crop": (0.07, 0.08, 0.93, 0.94), "eye_crop": (0.12, 0.24, 0.88, 0.60),
            "sheet": os.path.join(ARTIFACT_DIR, "kcm_minato_sheet_move_guard_1795832508498.jpg"),
            "target_h": 166, "glow": (255, 220, 45), "skill_style": "orb",
            "emc_dir": "world/effect/skill/minato_kcm", "emc_id": "hy_ef_skill0_minatokcm1", "emc_tpl": os.path.join(SCRATCH_DIR, "hy_ef_skill0_mingren5.emc"),
        },
    ]

    for ch in custom_new_heroes:
        bust_im = make_official_bust(ch["portrait_src"], ch["portrait_crop"])
        bust_im.save(os.path.join(PREVIEW_DIR, f"official_{ch['resIndex']}_256.png"))
        write_versioned("content/protrait/character", ch["bust_id"], "wdp", to_png_bytes(bust_im), res_entries)
        write_versioned("content/skillCloseUp/head", ch["head_id"], "wdp", make_cutin_head(ch["portrait_src"], ch["eye_crop"]), res_entries)

        mg = slice_grid_sheet(ch["sheet"], 2, target_h=ch["target_h"], expected_cols=(4, 4))
        atk, beaten, dodge, die, sk_frames = synthesize_combat_and_skill_poses(mg[0][:4], mg[1][:2], mg[1][2:4], ch["glow"], ch["skill_style"])
        b_norm, b_bat, b_sk0 = make_full_bpa_set(
            f"hy_cha_{ch['resIndex']}", mg[0][:4], mg[1][:2], mg[1][2:4], atk, beaten, dodge, die, sk_frames
        )
        write_versioned("world/unit/character/normal", f"hy_cha_normal_{ch['resIndex']}", "bpa", b_norm, res_entries)
        write_versioned("world/unit/character/battle", f"hy_cha_battle_{ch['resIndex']}", "bpa", b_bat, res_entries)
        write_versioned("world/unit/character/skill", f"hy_cha_skill0_{ch['resIndex']}", "bpa", b_sk0, res_entries)
        emc_bytes = clone_emc_with_hero(ch["emc_tpl"], ch["id"], f"hy_cha_skill0_{ch['resIndex']}")
        write_versioned(ch["emc_dir"], ch["emc_id"], "emc", emc_bytes, res_entries)
        print(f"Built custom hero {ch['id']} ({ch['resIndex']}): move_guard={[len(r) for r in mg]}")

    # Skill icons & cut-in name banners (1098..1107)
    skill_visuals = [
        (1098, "VANISHING RASENGAN", (180, 245, 255), (20, 120, 235), "swirl"),
        (1099, "TAKAMIMUSUBINOKAMI", (255, 110, 190), (130, 15, 160), "orb"),
        (1100, "HOA DON - HAO HOA DIET KHUOC", (255, 160, 80), (190, 25, 15), "orb"),
        (1101, "THUY DON - THUY LONG DAN", (150, 230, 255), (15, 95, 210), "swirl"),
        (1102, "NGU DON - DAI LIEN DAN", (255, 215, 110), (165, 55, 20), "orb"),
        (1103, "LOI NGOC THUY BINH", (215, 245, 255), (50, 145, 245), "bolt"),
        (1104, "HOA DON - BAO", (255, 120, 70), (150, 15, 35), "orb"),
        (1105, "DUNG DON - DUNG QUAI THUAT", (255, 170, 55), (175, 45, 10), "orb"),
        (1106, "TRAN DON - NGUYEN GIOI BAC LY", (245, 250, 255), (135, 185, 230), "cube"),
        (1107, "KIM THIEM - PHI LOI THAN", (255, 240, 120), (225, 145, 15), "bolt"),
    ]
    for sid, banner_txt, c_core, c_out, sym in skill_visuals:
        write_versioned("content/icon/skills", f"hy_icon_skill_com_{sid}", "wdp", make_skill_icon(c_core, c_out, sym), res_entries)
        write_versioned("content/skillname", f"hy_ui_skill_name_{sid}", "wdp", make_skill_name_banner(banner_txt, c_core, c_out, False), ui_entries)
        write_versioned("content/skillname", f"hy_ui_skill_name_{sid}_large", "wdp", make_skill_name_banner(banner_txt, c_core, c_out, True), ui_entries)

    # =========================================================================
    # B. TWO NEW RED EQUIPMENT SETS (LV110 Suit 1106 & LV120 Suit 1206)
    # =========================================================================
    eq_icons_16 = slice_equip_icons_4x4(os.path.join(ARTIFACT_DIR, "red_equip_icons_sheet_v2_1795832477916.jpg"))
    eq_icon_names = [
        "hy_icon_item_wapon_124", "hy_icon_item_wapon_224", "hy_icon_item_wapon_324", "hy_icon_item_armor_124",
        "hy_icon_item_armor_224", "hy_icon_item_armor_324", "hy_icon_item_armor_424", "hy_icon_item_armor_524",
        "hy_icon_item_wapon_125", "hy_icon_item_wapon_225", "hy_icon_item_wapon_325", "hy_icon_item_armor_125",
        "hy_icon_item_armor_225", "hy_icon_item_armor_325", "hy_icon_item_armor_425", "hy_icon_item_armor_525",
    ]
    for idx, (iname, im) in enumerate(zip(eq_icon_names, eq_icons_16)):
        im.save(os.path.join(PREVIEW_DIR, f"{iname}.png"))
        write_versioned("content/icon/items/equipment", iname, "wdp", to_png_bytes(im), res_entries)

    new_equipments = [
        # LV 110 Set (suitId=1106, quality=6)
        {"id": 1123, "name": "Huyết Ảnh-Phong Ma", "desc": "vũ khí", "levelLimit": 110, "equipType": 10, "majorLimit": 1, "suitId": 1106, "quality": 6, "sellSiller": 6500, "icon": "hy_icon_item_wapon_124", "attrs": [(10, 9200)]},
        {"id": 1223, "name": "Huyết Ảnh-Thập Quyền Kiếm", "desc": "vũ khí", "levelLimit": 110, "equipType": 11, "majorLimit": 2, "suitId": 1106, "quality": 6, "sellSiller": 6500, "icon": "hy_icon_item_wapon_224", "attrs": [(12, 9200)]},
        {"id": 1323, "name": "Huyết Ảnh-Lục Đạo Trượng", "desc": "vũ khí", "levelLimit": 110, "equipType": 12, "majorLimit": 3, "suitId": 1106, "quality": 6, "sellSiller": 6500, "icon": "hy_icon_item_wapon_324", "attrs": [(14, 9200)]},
        {"id": 1423, "name": "Huyết Ảnh-Băng Đô Lục Đạo", "desc": "phòng cụ", "levelLimit": 110, "equipType": 13, "majorLimit": 0, "suitId": 1106, "quality": 6, "sellSiller": 6500, "icon": "hy_icon_item_armor_124", "attrs": [(15, 6440)]},
        {"id": 1523, "name": "Huyết Ảnh-Chiến Giáp Lục Đạo", "desc": "phòng cụ", "levelLimit": 110, "equipType": 14, "majorLimit": 0, "suitId": 1106, "quality": 6, "sellSiller": 6500, "icon": "hy_icon_item_armor_224", "attrs": [(5, 37720)]},
        {"id": 1623, "name": "Huyết Ảnh-Hộ Thủ Lục Đạo", "desc": "phòng cụ", "levelLimit": 110, "equipType": 15, "majorLimit": 0, "suitId": 1106, "quality": 6, "sellSiller": 6500, "icon": "hy_icon_item_armor_324", "attrs": [(13, 6440)]},
        {"id": 1723, "name": "Huyết Ảnh-Hộ Thoái Lục Đạo", "desc": "phòng cụ", "levelLimit": 110, "equipType": 16, "majorLimit": 0, "suitId": 1106, "quality": 6, "sellSiller": 6500, "icon": "hy_icon_item_armor_424", "attrs": [(11, 6440)]},
        {"id": 1823, "name": "Huyết Ảnh-Chiến Ngoa Lục Đạo", "desc": "phòng cụ", "levelLimit": 110, "equipType": 17, "majorLimit": 0, "suitId": 1106, "quality": 6, "sellSiller": 6500, "icon": "hy_icon_item_armor_524", "attrs": [(9, 920)]},
        # LV 120 Set (suitId=1206, quality=6)
        {"id": 1124, "name": "Thần Khí-Thiên Chiếu Mâu", "desc": "vũ khí", "levelLimit": 120, "equipType": 10, "majorLimit": 1, "suitId": 1206, "quality": 6, "sellSiller": 8000, "icon": "hy_icon_item_wapon_125", "attrs": [(10, 10600)]},
        {"id": 1224, "name": "Thần Khí-Hồng Liên Đao", "desc": "vũ khí", "levelLimit": 120, "equipType": 11, "majorLimit": 2, "suitId": 1206, "quality": 6, "sellSiller": 8000, "icon": "hy_icon_item_wapon_225", "attrs": [(12, 10600)]},
        {"id": 1324, "name": "Thần Khí-Liên Hoa Trượng", "desc": "vũ khí", "levelLimit": 120, "equipType": 12, "majorLimit": 3, "suitId": 1206, "quality": 6, "sellSiller": 8000, "icon": "hy_icon_item_wapon_325", "attrs": [(14, 10600)]},
        {"id": 1424, "name": "Thần Khí-Vương Miện Cứu Cực", "desc": "phòng cụ", "levelLimit": 120, "equipType": 13, "majorLimit": 0, "suitId": 1206, "quality": 6, "sellSiller": 8000, "icon": "hy_icon_item_armor_125", "attrs": [(15, 7420)]},
        {"id": 1524, "name": "Thần Khí-Lục Đạo Bào", "desc": "phòng cụ", "levelLimit": 120, "equipType": 14, "majorLimit": 0, "suitId": 1206, "quality": 6, "sellSiller": 8000, "icon": "hy_icon_item_armor_225", "attrs": [(5, 43460)]},
        {"id": 1624, "name": "Thần Khí-Hộ Uyển Cứu Cực", "desc": "phòng cụ", "levelLimit": 120, "equipType": 15, "majorLimit": 0, "suitId": 1206, "quality": 6, "sellSiller": 8000, "icon": "hy_icon_item_armor_325", "attrs": [(13, 7420)]},
        {"id": 1724, "name": "Thần Khí-Sư Tử Giáp", "desc": "phòng cụ", "levelLimit": 120, "equipType": 16, "majorLimit": 0, "suitId": 1206, "quality": 6, "sellSiller": 8000, "icon": "hy_icon_item_armor_425", "attrs": [(11, 7420)]},
        {"id": 1824, "name": "Thần Khí-Phi Thiên Ngoa", "desc": "phòng cụ", "levelLimit": 120, "equipType": 17, "majorLimit": 0, "suitId": 1206, "quality": 6, "sellSiller": 8000, "icon": "hy_icon_item_armor_525", "attrs": [(9, 1060)]},
    ]
    for eq in new_equipments:
        eq.update({"type": 2, "canSell": 1, "stackCount": 1, "isExpendable": 0, "canShow": 1, "price": 0, "vipLimit": 0, "intensifyId": 6, "strengthenLevel": 0, "additiveGroup": 3, "additiveFieldId": 1006, "duration": 0})

    new_suits = [
        {
            "id": 1106, "name": "bộ đồ huyết ảnh lục đạo",
            "stocks": [
                {"count": 3, "effects": [{"type": 9, "value": 135, "isThousandth": 1}]},
                {"count": 5, "effects": [{"type": 5, "value": 135, "isThousandth": 1}, {"type": 27, "value": 27, "isThousandth": 0}]},
                {"count": 6, "effects": [{"type": 6, "value": 27, "isThousandth": 0}, {"type": 8, "value": 14, "isThousandth": 0}]},
            ],
        },
        {
            "id": 1206, "name": "bộ đồ thần khí cứu cực",
            "stocks": [
                {"count": 3, "effects": [{"type": 9, "value": 150, "isThousandth": 1}]},
                {"count": 5, "effects": [{"type": 5, "value": 150, "isThousandth": 1}, {"type": 27, "value": 30, "isThousandth": 0}]},
                {"count": 6, "effects": [{"type": 6, "value": 30, "isThousandth": 0}, {"type": 8, "value": 15, "isThousandth": 0}]},
            ],
        },
    ]

    new_forges = []
    for eq in new_equipments:
        is_weapon = eq["equipType"] in (10, 11, 12)
        mat_a = 5602 if is_weapon else 5605
        cnt_a = 140 if eq["levelLimit"] == 110 else 160
        cnt_b = 180 if eq["levelLimit"] == 110 else 200
        new_forges.append({
            "equipId": eq["id"],
            "equipName": eq["name"],
            "cost": 1000,
            "materials": [(mat_a, cnt_a), (5606, cnt_b)],
        })

    # =========================================================================
    # C. DATA DEFINITIONS (Characters, Skills, Roles, Buddy)
    # =========================================================================
    new_chars = [
        (169, [{"id": 169, "name": "Boruto Uzumaki", "type": 1, "titleMin": 0, "titleMax": 63, "regularAttack": "123", "criticalAttack": "123", "hitEffectId": "hy_ef_cha_hit_1001", "protrait": "hy_av_bust_boruto_101", "skillHeader": "hy_av_head_boruto1", "step": 1, "resIndex": "boruto1"}]),
        (170, [{"id": 170, "name": "Momoshiki Otsutsuki", "type": 1, "titleMin": 0, "titleMax": 63, "regularAttack": "123", "criticalAttack": "123", "hitEffectId": "hy_ef_cha_hit_1001", "protrait": "hy_av_bust_momoshiki_101", "skillHeader": "hy_av_head_momoshiki1", "step": 1, "resIndex": "momoshiki1"}]),
        (175, [{"id": 175, "name": "Uchiha Obito", "type": 1, "titleMin": 0, "titleMax": 63, "regularAttack": "123", "criticalAttack": "123", "hitEffectId": "hy_ef_cha_hit_1001", "protrait": "hy_av_bust_obito_101", "skillHeader": "hy_av_head_obito1", "step": 1, "resIndex": "obito1"}]),
        (176, [{"id": 176, "name": "Thủy Ảnh Đệ Ngũ", "type": 1, "titleMin": 0, "titleMax": 63, "regularAttack": "123", "criticalAttack": "123", "hitEffectId": "hy_ef_cha_hit_1001", "protrait": "hy_av_bust_mei_101", "skillHeader": "hy_av_head_mei1", "step": 1, "resIndex": "mei1"}]),
        (177, [{"id": 177, "name": "Thổ Ảnh Đệ Tam", "type": 1, "titleMin": 0, "titleMax": 63, "regularAttack": "123", "criticalAttack": "123", "hitEffectId": "hy_ef_cha_hit_1001", "protrait": "hy_av_bust_onoki_101", "skillHeader": "hy_av_head_onoki1", "step": 1, "resIndex": "onoki1"}]),
        (178, [{"id": 178, "name": "Minato Kim Thân", "type": 1, "titleMin": 0, "titleMax": 63, "regularAttack": "123", "criticalAttack": "123", "hitEffectId": "hy_ef_cha_hit_1001", "protrait": "hy_av_bust_minatokcm_101", "skillHeader": "hy_av_head_minatokcm1", "step": 1, "resIndex": "minatokcm1"}]),
    ]
    stock_char_patches = {
        2026: {"titleMax": 63, "skillHeader": "hy_av_head_ban1"},
        1610: {"titleMax": 63},
        2062: {"titleMax": 63, "skillHeader": "hy_av_head_rizhan2"},
        2023: {"titleMax": 63, "skillHeader": "hy_av_head_ai1"},
    }

    new_skills = [
        {"id": 1098, "name": "Vanishing Rasengan", "icon": "hy_icon_skill_com_1098", "attackType": 1, "actionIndex": 0, "damageType": 1, "targetType": 0, "targetScope": 0, "factor": 2350, "desc": "Tấn công đơn thể địch, hệ số sát thương 235%, xác suất giảm phản kích đối phương", "set": 1098, "buffs": [{"rate": 1000, "target": 0, "id": 1001}]},
        {"id": 1099, "name": "Takamimusubinokami", "icon": "hy_icon_skill_com_1099", "attackType": 1, "actionIndex": 0, "damageType": 1, "targetType": 0, "targetScope": 3, "factor": 2150, "desc": "Tấn công toàn thể địch bằng hắc cầu Rinnegan, hệ số sát thương 215%, tỷ lệ phong ấn hồi chakra", "set": 1099, "buffs": [{"rate": 1000, "target": 0, "id": 1070}]},
        {"id": 1100, "name": "Hỏa Độn·Hào Hỏa Diệt Khước", "icon": "hy_icon_skill_com_1100", "attackType": 1, "actionIndex": 0, "damageType": 1, "targetType": 0, "targetScope": 3, "factor": 1850, "desc": "Tấn công toàn thể địch, hệ số sát thương 185%, có tỷ lệ giảm 8% phòng ngự toàn địch", "set": 1100, "buffs": [{"rate": 1000, "target": 0, "id": 1070}]},
        {"id": 1101, "name": "Thủy Độn·Thủy Long Đạn", "icon": "hy_icon_skill_com_1101", "attackType": 1, "actionIndex": 0, "damageType": 1, "targetType": 0, "targetScope": 1, "factor": 1800, "desc": "Tấn công hàng ngang địch, hệ số sát thương 180%, có tỷ lệ giảm tốc độ địch", "set": 1101, "buffs": [{"rate": 1000, "target": 0, "id": 1001}]},
        {"id": 1102, "name": "Ngũ Độn·Đại Liên Đạn", "icon": "hy_icon_skill_com_1102", "attackType": 1, "actionIndex": 0, "damageType": 1, "targetType": 0, "targetScope": 3, "factor": 1750, "desc": "Tấn công toàn thể địch bằng ngũ hành nhẫn thuật, hệ số sát thương 175%", "set": 1102, "buffs": [{"rate": 1000, "target": 0, "id": 1070}]},
        {"id": 1103, "name": "Lôi Độn·Lôi Ngược Thủy Bình", "icon": "hy_icon_skill_com_1103", "attackType": 1, "actionIndex": 0, "damageType": 0, "targetType": 0, "targetScope": 0, "factor": 2300, "desc": "Tấn công đơn thể địch, hệ số sát thương 230%, có tỷ lệ gây choáng 1 lượt", "set": 1103, "buffs": [{"rate": 1000, "target": 0, "id": 1001}]},
        {"id": 1104, "name": "Hỏa Độn·Bạo", "icon": "hy_icon_skill_com_1104", "attackType": 1, "actionIndex": 0, "damageType": 1, "targetType": 0, "targetScope": 3, "factor": 1750, "desc": "Tấn công toàn thể địch, mức tăng hệ số 175%, tỷ lệ giảm 8% phòng ngự toàn thể địch", "set": 1104, "buffs": [{"rate": 1000, "target": 0, "id": 1070}]},
        {"id": 1105, "name": "Dung Độn·Dung Quái Thuật", "icon": "hy_icon_skill_com_1105", "attackType": 1, "actionIndex": 0, "damageType": 1, "targetType": 0, "targetScope": 3, "factor": 1700, "desc": "Phun dung nham nung chảy toàn thể địch, hệ số 170%, giảm mạnh phòng ngự địch", "set": 1105, "buffs": [{"rate": 1000, "target": 0, "id": 1070}]},
        {"id": 1106, "name": "Trần Độn·Nguyên Giới Bác Ly", "icon": "hy_icon_skill_com_1106", "attackType": 1, "actionIndex": 0, "damageType": 1, "targetType": 0, "targetScope": 3, "factor": 1800, "desc": "Phân rã nguyên tử toàn thể địch, hệ số sát thương 180%, xuyên phá giáp cao", "set": 1106, "buffs": [{"rate": 1000, "target": 0, "id": 1070}]},
        {"id": 1107, "name": "Kim Thiểm·Phi Lôi Thần", "icon": "hy_icon_skill_com_1107", "attackType": 1, "actionIndex": 0, "damageType": 1, "targetType": 0, "targetScope": 0, "factor": 2250, "desc": "Tấn công đơn thể với công kích 225% và có tỷ lệ phong ấn trạng thái hồi phục chakra 2 lượt", "set": 1107, "buffs": [{"rate": 1000, "target": 0, "id": 1070}]},
    ]

    def mk_role(rid, cid, name, major, atk_way, s, si, n, ni, m, mi, hp, hpi, spd, spdi, sid, talents, desc):
        return {
            "id": rid, "characterId": cid, "name": name, "type": 5, "major": major,
            "attackWay": atk_way, "initLevel": 1,
            "strength": s, "strengthIncrease": si,
            "ninjutsu": n, "ninjutsuIncrease": ni,
            "magic": m, "magicIncrease": mi,
            "currentHP": hp, "maxHP": hp, "hpIncrease": hpi,
            "currentChakra": 25, "maxChakra": 100, "chakraRecover": 25,
            "speed": spd, "speedIncrease": spdi,
            "hitRate": 1180, "dodgeRate": 120, "criticalRate": 210, "criticalDamage": 580,
            "toughness": 160, "puncture": 110, "blockRate": 70, "blockReduce": 500,
            "counterAttackRate": 150, "counterAttackDamage": 500,
            "interveneRate": 15, "interveneReduce": 500,
            "fireRate": 100, "buffBlockRate": 110,
            "skillId": sid, "maxTitleId": 63, "initTitleId": 46,
            "antiBuffs": 0, "antiCounterAttackRate": 60, "sex": 0 if rid == 176 else 1,
            "talentSkills": talents, "desc": desc,
        }

    new_roles = [
        mk_role(169, 169, "Boruto Uzumaki", 2, 1, 175, 17.5, 215, 21.5, 145, 14.5, 6500, 650.0, 960, 9.6, 1098, [5002, 5003, 5074], "Thiên tài thế hệ mới làng Lá, sở hữu Vanishing Rasengan và Tịnh Nhãn."),
        mk_role(170, 170, "Momoshiki Otsutsuki", 2, 1, 185, 18.5, 235, 23.5, 165, 16.5, 7400, 740.0, 990, 9.9, 1099, [5074, 3001, 3003], "Tộc nhân Otsutsuki tối cao, hấp thụ và khuếch đại nhẫn thuật bằng Rinnegan."),
        mk_role(171, 2026, "Uchiha Madara", 2, 1, 200, 20.0, 290, 29.0, 220, 22.0, 13800, 1100.0, 1040, 10.4, 1100, [5074, 3001, 3003], "Thủ lĩnh huyền thoại gia tộc Uchiha, bậc thầy Hỏa Độn và Rinnegan."),
        mk_role(172, 1610, "Hokage Đệ Nhị", 2, 1, 185, 18.5, 250, 25.0, 175, 17.5, 9800, 880.0, 1020, 10.2, 1101, [5002, 5003, 5074], "Senju Tobirama, đệ nhị Hokage bậc thầy Thủy Độn và Phi Lôi Thần."),
        mk_role(173, 2062, "Hokage Đệ Tam", 2, 1, 180, 18.0, 245, 24.5, 190, 19.0, 9600, 860.0, 980, 9.8, 1102, [5003, 3001, 5074], "Sarutobi Hiruzen, Nhẫn Giả Chi Thần thông thạo ngũ hệ nhẫn thuật."),
        mk_role(174, 2023, "Lôi Ảnh Đệ Tứ", 1, 0, 255, 25.5, 165, 16.5, 150, 15.0, 10200, 920.0, 1060, 10.6, 1103, [5001, 5002, 5074], "A - Lôi Ảnh Đệ Tứ làng Mây với tốc độ tia chớp và thể thuật Lôi Độn hủy diệt."),
        mk_role(175, 175, "Uchiha Obito", 2, 1, 195, 19.5, 275, 27.5, 205, 20.5, 11500, 980.0, 1030, 10.3, 1104, [5074, 3001, 3003], "Uchiha Obito mang song nhãn Sharingan và Rinnegan cùng sức mạnh Hỏa Độn·Bạo."),
        mk_role(176, 176, "Thủy Ảnh Đệ Ngũ", 2, 1, 175, 17.5, 255, 25.5, 195, 19.5, 9900, 890.0, 1000, 10.0, 1105, [5003, 3001, 5074], "Mei Terumi - Đệ Ngũ Thủy Ảnh làng Sương Mù sở hữu hai Huyết Kế Giới Hạn Dung Độn và Phí Độn."),
        mk_role(177, 177, "Thổ Ảnh Đệ Tam", 2, 1, 170, 17.0, 265, 26.5, 200, 20.0, 9700, 870.0, 970, 9.7, 1106, [5003, 5074, 3003], "Onoki - Đệ Tam Thổ Ảnh làng Đá nắm giữ Huyết Kế Đào Thải Trần Độn hủy diệt."),
        mk_role(178, 178, "Minato Kim Thân", 1, 0, 265, 26.5, 240, 24.0, 185, 18.5, 11800, 1020.0, 1120, 11.2, 1107, [5001, 5002, 5074], "Tia Chớp Vàng làng Lá kích hoạt trạng thái Cửu Vĩ Kim Thân siêu tốc."),
    ]

    new_recruits = [
        {"id": r["id"], "price": 10000, "needTitle": 1, "friendship": 1, "friendlyJustice": 0, "friendlyEvil": 0, "needVip": 0, "needTask": 0, "needInstance": 0}
        for r in new_roles
    ]

    # =========================================================================
    # D. WRITE resourcetable.cfg, systemsetting.hyc, uirestable.cfg
    # =========================================================================
    rt_root = ET.fromstring(hyc_tool.raw_inflate(open(os.path.join(SCRATCH_DIR, "resourcetable.cfg"), "rb").read()))
    res_new_ids = {e["id"] for e in res_entries}
    for el in list(rt_root.findall("Resource")):
        if el.get("id") in res_new_ids:
            rt_root.remove(el)
    for e in res_entries:
        ET.SubElement(rt_root, "Resource", e)
    rt_bytes = hyc_tool.raw_deflate(ET.tostring(rt_root, encoding="utf-8"))
    with open(os.path.join(OUT_WEB, "resourcetable.cfg"), "wb") as f:
        f.write(rt_bytes)

    ver, secs = hyc_tool.unpack_hyc(open(os.path.join(SCRATCH_DIR, "systemsetting_vm.hyc"), "rb").read())
    new_role_ids = {r["id"] for r in new_roles}
    new_char_ids = {cid for cid, _ in new_chars}
    new_skill_ids = {s["id"] for s in new_skills}
    new_suit_ids = {s["id"] for s in new_suits}
    new_forge_ids = {f["equipId"] for f in new_forges}

    for idx, (tag, sub) in enumerate(secs):
        sec_name = tag.split("::")[-1]
        if sec_name == "CharacterDataCollection":
            groups = hyc_tool.parse_characters(sub)
            out_groups = []
            for cid, items in groups:
                if cid in new_char_ids:
                    continue
                if cid in stock_char_patches:
                    for it in items:
                        it.update(stock_char_patches[cid])
                out_groups.append((cid, items))
            out_groups.extend(new_chars)
            secs[idx][1] = hyc_tool.encode_characters(out_groups)
        elif sec_name == "BattleSkillCollection":
            items = [s for s in hyc_tool.parse_skills(sub) if s["id"] not in new_skill_ids]
            items.extend(new_skills)
            secs[idx][1] = hyc_tool.encode_skills(items)
        elif sec_name == "RoleDataCollection":
            items = [r for r in hyc_tool.parse_roles(sub) if r["id"] not in new_role_ids]
            items.extend(new_roles)
            secs[idx][1] = hyc_tool.encode_roles(items)
        elif sec_name == "RecruitRuleCollection":
            items = [r for r in hyc_tool.parse_recruits(sub) if r["id"] not in new_role_ids]
            items.extend(new_recruits)
            secs[idx][1] = hyc_tool.encode_recruits(items)
        elif sec_name == "ForgeCollection":
            forges, lt = hyc_tool.parse_forges(sub)
            forges = [f for f in forges if f["equipId"] not in new_forge_ids]
            forges.extend(new_forges)
            secs[idx][1] = hyc_tool.encode_forges(forges, lt)
        elif sec_name == "EquipmentSuitCollection":
            suits, tl = hyc_tool.parse_suits_and_tail(sub)
            suits = [s for s in suits if s["id"] not in new_suit_ids]
            suits.extend(new_suits)
            secs[idx][1] = hyc_tool.encode_suits_and_tail(suits, tl)
        elif sec_name == "ItemCollection":
            secs[idx][1] = hyc_tool.append_equipments_to_item_collection(sub, new_equipments)

    hyc_out = hyc_tool.pack_hyc(ver, secs)
    hyc_sha = hyc_tool.sha1_hex(hyc_out)
    for nm in ("systemsetting.hyc", "systemsetting_a00b59c1b1b62fbeef93c9e3aafa6efd073bfc22.hyc", f"systemsetting_{hyc_sha}.hyc"):
        with open(os.path.join(OUT_WEB, nm), "wb") as f:
            f.write(hyc_out)

    ui_root = ET.fromstring(hyc_tool.raw_inflate(open(os.path.join(SCRATCH_DIR, "uirestable.cfg"), "rb").read()))
    ui_new_ids = {e["id"] for e in ui_entries}
    for el in list(ui_root.findall("Resource")):
        if el.get("id") == "systemsetting":
            el.set("size", str(len(hyc_out)))
            el.set("version", f"_{hyc_sha}")
        elif el.get("id") in ui_new_ids:
            ui_root.remove(el)
    for e in ui_entries:
        ET.SubElement(ui_root, "Resource", e)
    with open(os.path.join(OUT_WEB, "uirestable.cfg"), "wb") as f:
        f.write(hyc_tool.raw_deflate(ET.tostring(ui_root, encoding="utf-8")))

    # =========================================================================
    # E. UPDATE SERVER XMLs (both dataset_debug & dataset_vi_vi)
    # =========================================================================
    for ds_name, suffix in [("dataset_debug", "debug_vm"), ("dataset_vi_vi", "vi_vm")]:
        ds_out = os.path.join(OUT_SRV, ds_name)
        ds_item_out = os.path.join(ds_out, "item")
        os.makedirs(ds_item_out, exist_ok=True)

        # 1. Characters.xml
        ct = ET.parse(os.path.join(SCRATCH_DIR, f"Characters_{suffix}.xml"))
        cr = ct.getroot()
        for el in list(cr.findall("Character")):
            eid = int(el.get("id", "0"))
            if eid in new_char_ids:
                cr.remove(el)
            elif eid in stock_char_patches:
                for k, v in stock_char_patches[eid].items():
                    el.set(k, str(v))
        for _, grp in new_chars:
            it = grp[0]
            ET.SubElement(cr, "Character", {
                "id": str(it["id"]), "name": it["name"], "resIndex": it["resIndex"],
                "protrait": it["protrait"], "skillHeader": it["skillHeader"],
                "step": str(it["step"]), "type": str(it["type"]),
                "titleMin": str(it["titleMin"]), "titleMax": str(it["titleMax"]),
                "regularAttack": it["regularAttack"], "criticalAttack": it["criticalAttack"],
                "hitEffectId": it["hitEffectId"],
            })
        ct.write(os.path.join(ds_out, "Characters.xml"), encoding="utf-8", xml_declaration=True)

        # 2. Skills.xml
        st = ET.parse(os.path.join(SCRATCH_DIR, f"Skills_{suffix}.xml"))
        sr = st.getroot()
        for el in list(sr.findall("Skill")):
            if int(el.get("id", "0")) in new_skill_ids:
                sr.remove(el)
        for sk in new_skills:
            sel = ET.SubElement(sr, "Skill", {
                "actionIndex": str(sk["actionIndex"]), "attackType": str(sk["attackType"]),
                "copiable": "0", "damageType": str(sk["damageType"]),
                "desc": sk["desc"], "factor": str(sk["factor"]),
                "fireCondition": "0", "fireRate": "0", "icon": sk["icon"],
                "id": str(sk["id"]), "name": sk["name"], "set": str(sk["set"]),
                "stage": "1", "targetScope": str(sk["targetScope"]),
                "targetSelection": "0", "targetSelectionScope": "0",
                "targetType": str(sk["targetType"]), "type": "0",
            })
            for bf in sk["buffs"]:
                ET.SubElement(sel, "Buff", {"buffRate": str(bf["rate"]), "buffTarget": str(bf["target"]), "id": str(bf["id"])})
        st.write(os.path.join(ds_out, "Skills.xml"), encoding="utf-8", xml_declaration=True)

        # 3. Role.xml
        rt = ET.parse(os.path.join(SCRATCH_DIR, f"Role_{suffix}.xml"))
        rr = rt.getroot()
        for el in list(rr.findall("Role")):
            if int(el.get("id", "0")) in new_role_ids:
                rr.remove(el)
        for rl in new_roles:
            rel = ET.SubElement(rr, "Role", {
                "antiBuffs": str(rl["antiBuffs"]), "antiCounterAttackRate": str(rl["antiCounterAttackRate"]),
                "attackWay": str(rl["attackWay"]), "blockRate": str(rl["blockRate"]),
                "blockReduce": str(rl["blockReduce"]), "buffBlockRate": str(rl["buffBlockRate"]),
                "chakraRecover": str(rl["chakraRecover"]), "characterId": str(rl["characterId"]),
                "counterAttackDamage": str(rl["counterAttackDamage"]), "counterAttackRate": str(rl["counterAttackRate"]),
                "criticalDamage": str(rl["criticalDamage"]), "criticalRate": str(rl["criticalRate"]),
                "currentChakra": str(rl["currentChakra"]), "currentHP": str(rl["currentHP"]),
                "desc": rl["desc"], "dodgeRate": str(rl["dodgeRate"]),
                "fireRate": str(rl["fireRate"]), "hitRate": str(rl["hitRate"]),
                "hpIncrease": str(rl["hpIncrease"]), "id": str(rl["id"]),
                "initLevel": str(rl["initLevel"]), "initTitleId": str(rl["initTitleId"]),
                "interveneRate": str(rl["interveneRate"]), "interveneReduce": str(rl["interveneReduce"]),
                "magic": str(rl["magic"]), "magicIncrease": str(rl["magicIncrease"]),
                "major": str(rl["major"]), "maxChakra": str(rl["maxChakra"]),
                "maxHP": str(rl["maxHP"]), "maxTitleId": str(rl["maxTitleId"]),
                "name": rl["name"], "ninjutsu": str(rl["ninjutsu"]),
                "ninjutsuIncrease": str(rl["ninjutsuIncrease"]), "puncture": str(rl["puncture"]),
                "sex": str(rl["sex"]), "skillId": str(rl["skillId"]),
                "speed": str(rl["speed"]), "speedIncrease": str(rl["speedIncrease"]),
                "strength": str(rl["strength"]), "strengthIncrease": str(rl["strengthIncrease"]),
                "toughness": str(rl["toughness"]), "type": str(rl["type"]),
            })
            for ts in rl["talentSkills"]:
                ET.SubElement(rel, "TalentSkill", {"id": str(ts)})
        rt.write(os.path.join(ds_out, "Role.xml"), encoding="utf-8", xml_declaration=True)

        # 4. Buddy.xml
        bt = ET.parse(os.path.join(SCRATCH_DIR, f"Buddy_{suffix}.xml"))
        br = bt.getroot()
        for el in list(br.findall("Buddy")):
            if int(el.get("id", "0")) in new_role_ids:
                br.remove(el)
        for rc in new_recruits:
            ET.SubElement(br, "Buddy", {k: str(v) for k, v in rc.items()})
        bt.write(os.path.join(ds_out, "Buddy.xml"), encoding="utf-8", xml_declaration=True)

        # 5. item/Equipment.xml
        eq_tree = ET.parse(os.path.join(SCRATCH_DIR, f"Equipment_{suffix}.xml"))
        eq_root = eq_tree.getroot()
        new_eq_ids = {e["id"] for e in new_equipments}
        for el in list(eq_root.findall("Equipment")):
            if int(el.get("id", "0")) in new_eq_ids:
                eq_root.remove(el)
        for eq in new_equipments:
            eel = ET.SubElement(eq_root, "Equipment", {
                "additiveField": "1006", "additiveNum": "6", "canSell": "1", "canShow": "1",
                "desc": eq["desc"], "equipType": str(eq["equipType"]), "grooveNum": "3", "hasSkill": "0",
                "icon": eq["icon"], "id": str(eq["id"]), "isExpendable": "0",
                "levelLimit": str(eq["levelLimit"]), "majorLimit": str(eq["majorLimit"]),
                "name": eq["name"], "price": "0", "quality": str(eq["quality"]),
                "sellSiller": str(eq["sellSiller"]), "skillId": "0", "stackCount": "1",
                "suitId": str(eq["suitId"]), "type": "2",
            })
            for at, av in eq["attrs"]:
                ET.SubElement(eel, "Attribute", {"type": str(at), "value": str(av)})
        eq_tree.write(os.path.join(ds_item_out, "Equipment.xml"), encoding="utf-8", xml_declaration=True)

        # 6. EquipmentRule.xml
        er_tree = ET.parse(os.path.join(SCRATCH_DIR, f"EquipmentRule_{suffix}.xml"))
        er_root = er_tree.getroot()
        for el in list(er_root.findall("Suit")):
            if int(el.get("id", "0")) in new_suit_ids:
                er_root.remove(el)
        for s in new_suits:
            sel = ET.SubElement(er_root, "Suit", {"id": str(s["id"]), "name": s["name"]})
            for st in s["stocks"]:
                stel = ET.SubElement(sel, "Stock", {"count": str(st["count"])})
                for ef in st["effects"]:
                    ET.SubElement(stel, "Effect", {"isThousandth": str(ef["isThousandth"]), "type": str(ef["type"]), "value": str(ef["value"])})
        er_tree.write(os.path.join(ds_out, "EquipmentRule.xml"), encoding="utf-8", xml_declaration=True)

        # 7. Forge.xml
        fg_tree = ET.parse(os.path.join(SCRATCH_DIR, f"Forge_{suffix}.xml"))
        fg_root = fg_tree.getroot()
        for el in list(fg_root.findall("Forge")):
            if int(el.get("equipId", "0")) in new_forge_ids:
                fg_root.remove(el)
        for fg in new_forges:
            fel = ET.SubElement(fg_root, "Forge", {"cost": str(fg["cost"]), "equipId": str(fg["equipId"]), "equipName": fg["equipName"]})
            for mid, mcnt in fg["materials"]:
                ET.SubElement(fel, "Material", {"count": str(mcnt), "id": str(mid)})
        fg_tree.write(os.path.join(ds_out, "Forge.xml"), encoding="utf-8", xml_declaration=True)

    print(f"SUCCESS! Built {len(new_roles)} heroes (169..178), {len(new_equipments)} Red Equipments, {len(new_suits)} Suits, {len(new_forges)} Forges.")
    print(f"resourcetable.cfg={len(rt_bytes)}B (+{len(res_entries)}), systemsetting_{hyc_sha}.hyc={len(hyc_out)}B, uirestable.cfg (+{len(ui_entries)})")


if __name__ == "__main__":
    main()
