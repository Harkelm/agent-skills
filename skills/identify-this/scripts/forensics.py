"""Forensic intake, inspection plates, cropping, measurement, comparison, and case logging."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from PIL import ExifTags, Image, ImageDraw, ImageFilter, ImageFont, ImageOps

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".gif", ".heic", ".heif", ".avif"}
BOILERPLATE_EXIF = {"Orientation", "XResolution", "YResolution", "ResolutionUnit", "ExifOffset", "ExifImageWidth", "ExifImageHeight"}


def _default_cases_dir() -> Path:
    cwd_cases = Path.cwd() / "cases"
    if cwd_cases.is_dir():
        return cwd_cases
    repo_cases = Path(__file__).resolve().parent.parent / "cases"
    if repo_cases.is_dir():
        return repo_cases
    return Path("/tmp/identify-this")


def _sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def _run_cmd(cmd: list[str], timeout: int = 30) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return -1, "", str(exc)


def _load_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
        "/usr/share/fonts/noto/NotoSansMono-Bold.ttf",
        "/usr/share/fonts/liberation/LiberationMono-Bold.ttf",
    ]
    for font_path in candidates:
        if Path(font_path).is_file():
            try:
                return ImageFont.truetype(font_path, size=size)
            except OSError:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _trailing_bytes(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    size = len(data)
    if data.startswith(b"\xff\xd8"):
        pos = 2
        while pos + 4 <= size and data[pos] == 0xFF:
            while pos < size and data[pos] == 0xFF:
                pos += 1
            if pos >= size:
                break
            marker = data[pos]
            pos += 1
            if marker == 0xD9:
                return {"format": "jpeg", "eoi_offset": pos - 2, "trailing_bytes": size - pos}
            if marker in (0x01,) or 0xD0 <= marker <= 0xD8:
                continue
            if pos + 2 > size:
                break
            seg_len = int.from_bytes(data[pos : pos + 2], "big")
            if marker == 0xDA:
                scan_pos = pos + seg_len
                while scan_pos + 1 < size:
                    idx = data.find(b"\xff", scan_pos)
                    if idx == -1 or idx + 1 >= size:
                        break
                    nxt = data[idx + 1]
                    if nxt == 0xD9:
                        return {
                            "format": "jpeg",
                            "eoi_offset": idx,
                            "trailing_bytes": size - (idx + 2),
                        }
                    if nxt == 0x00 or 0xD0 <= nxt <= 0xD7 or nxt == 0x01 or nxt == 0xFF:
                        scan_pos = idx + 2
                    elif idx + 4 <= size:
                        seg_l = int.from_bytes(data[idx + 2 : idx + 4], "big")
                        scan_pos = idx + 2 + seg_l
                    else:
                        break
                return {"format": "jpeg", "eoi_offset": None, "trailing_bytes": None}
            pos += seg_len
        return {"format": "jpeg", "eoi_offset": None, "trailing_bytes": None}
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        marker = b"\x00\x00\x00\x00IEND\xaeB`\x82"
        idx = data.find(marker)
        if idx != -1:
            end = idx + len(marker)
            return {"format": "png", "iend_offset": idx, "trailing_bytes": size - end}
        return {"format": "png", "iend_offset": None, "trailing_bytes": None}
    return {"format": path.suffix.lower().lstrip(".") or "unknown", "trailing_bytes": None}


def _json_safe(value: Any) -> Any:
    if isinstance(value, bytes):
        return f"<bytes len={len(value)}>"
    if isinstance(value, (int, float, str, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    try:
        return float(value)
    except (TypeError, ValueError):
        return str(value)


def _pillow_metadata(image: Image.Image) -> dict[str, Any]:
    exif = image.getexif()
    ifd0 = {ExifTags.TAGS.get(k, str(k)): _json_safe(v) for k, v in exif.items()}
    exif_ifd = {}
    gps_ifd = {}
    with contextlib.suppress(KeyError, ValueError, TypeError, OSError):
        raw_exif = exif.get_ifd(ExifTags.IFD.Exif)
        exif_ifd = {ExifTags.TAGS.get(k, str(k)): _json_safe(v) for k, v in raw_exif.items()}
    with contextlib.suppress(KeyError, ValueError, TypeError, OSError):
        raw_gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
        gps_ifd = {ExifTags.GPSTAGS.get(k, str(k)): _json_safe(v) for k, v in raw_gps.items()}
    text_chunks = {}
    if hasattr(image, "text") and isinstance(image.text, dict):
        text_chunks = {str(k): str(v)[:500] for k, v in image.text.items()}
    applist = [[tag, len(payload)] for tag, payload in getattr(image, "applist", [])]
    return {
        "format": image.format,
        "mode": image.mode,
        "raw_size": list(image.size),
        "orientation_tag": exif.get(274),
        "ifd0": ifd0,
        "exif": exif_ifd,
        "gps": gps_ifd,
        "has_icc_profile": "icc_profile" in image.info,
        "jpeg_segments": applist,
        "png_text": text_chunks,
    }


def _external_metadata(path: Path) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if shutil.which("exiv2"):
        rc, stdout, _ = _run_cmd(["exiv2", "-pa", str(path)])
        if rc == 0 and stdout.strip():
            lines = [line.strip() for line in stdout.splitlines() if line.strip()]
            out["exiv2_tags"] = lines[:120]
        rc_s, stdout_s, _ = _run_cmd(["exiv2", "-pS", str(path)])
        if rc_s == 0 and stdout_s.strip():
            out["exiv2_structure"] = [line.rstrip() for line in stdout_s.splitlines() if line.strip()][:60]
    if shutil.which("ffprobe") and path.suffix.lower() in {".heic", ".heif", ".avif", ".webp"}:
        rc, stdout, _ = _run_cmd(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)]
        )
        if rc == 0 and stdout.strip():
            try:
                out["ffprobe"] = json.loads(stdout)
            except json.JSONDecodeError:
                pass
    return out


def _scan_barcodes(paths: list[Path]) -> list[dict[str, str]]:
    if not shutil.which("zbarimg"):
        return []
    found: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for target in paths:
        rc, stdout, _ = _run_cmd(["zbarimg", "--quiet", str(target)], timeout=15)
        if rc == 0 and stdout.strip():
            for line in stdout.splitlines():
                if ":" in line:
                    sym, payload = line.split(":", 1)
                else:
                    sym, payload = "UNKNOWN", line
                key = (sym.strip(), payload.strip())
                if key not in seen:
                    seen.add(key)
                    found.append({"symbology": key[0], "data": key[1], "source": target.name})
    return found


def _open_as_rgb(source: Path, fallback_png: Path) -> tuple[Image.Image, dict[str, Any], bool]:
    try:
        with Image.open(source) as img:
            meta = _pillow_metadata(img)
            oriented = ImageOps.exif_transpose(img)
            rgb = oriented.convert("RGB")
            return rgb, meta, False
    except OSError:
        if not shutil.which("magick"):
            raise
        rc, _, stderr = _run_cmd(["magick", str(source), "-auto-orient", str(fallback_png)], timeout=45)
        if rc != 0 or not fallback_png.is_file():
            raise RuntimeError(f"magick failed to convert {source}: {stderr.strip()}") from None
        with Image.open(fallback_png) as img:
            meta = _pillow_metadata(img)
            rgb = img.convert("RGB")
            return rgb, meta, True


def _shadow_lift(rgb: Image.Image) -> Image.Image:
    arr = np.asarray(rgb, dtype=np.float32) / 255.0
    lum = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
    blur_radius = max(12, min(rgb.size) // 28)
    lum_img = Image.fromarray(np.clip(lum * 255.0, 0, 255).astype(np.uint8), mode="L")
    local = np.asarray(lum_img.filter(ImageFilter.GaussianBlur(radius=blur_radius)), dtype=np.float32) / 255.0
    gamma_lifted = np.power(np.clip(lum, 0.0, 1.0), 0.55)
    local_boost = np.clip(lum / (local + 0.18), 0.0, 1.6)
    local_boost = local_boost / max(float(np.percentile(local_boost, 99.2)), 1e-4)
    target_lum = np.clip(0.55 * gamma_lifted + 0.45 * np.clip(local_boost, 0.0, 1.0), 0.0, 1.0)
    lo, hi = float(np.percentile(target_lum, 1.0)), float(np.percentile(target_lum, 99.5))
    if hi - lo > 0.05:
        target_lum = np.clip((target_lum - lo) / (hi - lo), 0.0, 1.0)
    gain = target_lum / np.maximum(lum, 0.015)
    gain = np.clip(gain, 0.25, 4.5)
    out = np.clip(arr * gain[:, :, None], 0.0, 1.0)
    return Image.fromarray((out * 255.0).astype(np.uint8), mode="RGB")


def _detail_boost(rgb: Image.Image) -> Image.Image:
    contrasted = ImageOps.autocontrast(rgb, cutoff=1)
    return contrasted.filter(ImageFilter.UnsharpMask(radius=2.0, percent=220, threshold=2))


def _choose_grid_step(width: int, height: int) -> int:
    longest = max(width, height)
    for step in (25, 50, 100, 200, 250, 500, 1000):
        if longest / step <= 14:
            return step
    return 1000


def _make_grid_plate(rgb: Image.Image) -> tuple[Image.Image, int]:
    w, h = rgb.size
    step = _choose_grid_step(w, h)
    base = rgb.convert("RGBA")
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    line_w = max(1, min(w, h) // 1000)
    font_size = max(13, min(28, min(w, h) // 45))
    font = _load_font(font_size)

    for x in range(step, w, step):
        draw.line([(x, 0), (x, h)], fill=(15, 18, 22, 145), width=line_w + 2)
        draw.line([(x, 0), (x, h)], fill=(245, 194, 66, 175), width=line_w)
    for y in range(step, h, step):
        draw.line([(0, y), (w, y)], fill=(15, 18, 22, 145), width=line_w + 2)
        draw.line([(0, y), (w, y)], fill=(245, 194, 66, 175), width=line_w)

    def _pill(tx: int, ty: int, text: str) -> None:
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad = 3
        rx = max(2, min(w - tw - pad * 2 - 2, tx))
        ry = max(2, min(h - th - pad * 2 - 2, ty))
        draw.rectangle([rx, ry, rx + tw + pad * 2, ry + th + pad * 2], fill=(16, 18, 22, 215))
        draw.text((rx + pad - bbox[0], ry + pad - bbox[1]), text, fill=(248, 232, 176, 255), font=font)

    for x in range(step, w, step):
        _pill(x + 3, 4, str(x))
        _pill(x + 3, h - font_size - 10, str(x))
    for y in range(step, h, step):
        label = str(y)
        bbox = draw.textbbox((0, 0), label, font=font)
        tw = bbox[2] - bbox[0]
        _pill(4, y + 3, label)
        _pill(w - tw - 10, y + 3, label)
    _pill(4, 4, "0,0")
    _pill(4, font_size + 16, f"{w}x{h} step={step}")

    merged = Image.alpha_composite(base, overlay).convert("RGB")
    return merged, step


def _generate_tiles(rgb: Image.Image, tile_dir: Path) -> list[dict[str, Any]]:
    w, h = rgb.size
    longest = max(w, h)
    if longest < 1200:
        return []
    grid_n = 3 if longest >= 2800 else 2
    overlap = 0.15
    tile_dir.mkdir(parents=True, exist_ok=True)
    tile_w = math.ceil(w / (grid_n - (grid_n - 1) * overlap))
    tile_h = math.ceil(h / (grid_n - (grid_n - 1) * overlap))
    step_x = round((w - tile_w) / max(grid_n - 1, 1)) if grid_n > 1 else 0
    step_y = round((h - tile_h) / max(grid_n - 1, 1)) if grid_n > 1 else 0

    records: list[dict[str, Any]] = []
    for row in range(grid_n):
        for col in range(grid_n):
            x0 = min(col * step_x, max(0, w - tile_w))
            y0 = min(row * step_y, max(0, h - tile_h))
            x1 = min(w, x0 + tile_w)
            y1 = min(h, y0 + tile_h)
            crop = rgb.crop((x0, y0, x1, y1))
            out_path = tile_dir / f"tile_r{row}_c{col}.png"
            crop.save(out_path)
            records.append(
                {
                    "row": row,
                    "col": col,
                    "box": [x0, y0, x1 - x0, y1 - y0],
                    "path": str(out_path),
                }
            )
    return records


def _label_panel(img: Image.Image, label: str, header_h: int = 34) -> Image.Image:
    w, h = img.size
    canvas = Image.new("RGB", (w, h + header_h), (24, 26, 30))
    canvas.paste(img, (0, header_h))
    draw = ImageDraw.Draw(canvas)
    font = _load_font(max(13, min(20, header_h - 12)))
    draw.text((10, 7), label, fill=(240, 198, 92), font=font)
    return canvas


def _hstack_panels(panels: list[tuple[str, Image.Image]], target_h: int | None = None, gap: int = 8) -> Image.Image:
    resized: list[Image.Image] = []
    if target_h is None:
        target_h = max(img.height for _, img in panels)
    for label, img in panels:
        if img.height != target_h:
            new_w = max(1, round(img.width * (target_h / img.height)))
            img = img.resize((new_w, target_h), Image.Resampling.LANCZOS)
        resized.append(_label_panel(img.convert("RGB"), label))
    total_w = sum(p.width for p in resized) + gap * (len(resized) - 1)
    total_h = resized[0].height
    out = Image.new("RGB", (total_w, total_h), (14, 15, 18))
    x = 0
    for p in resized:
        out.paste(p, (x, 0))
        x += p.width + gap
    return out


def _parse_image_spec(raw: str) -> tuple[str | None, Path]:
    if "=" in raw:
        alias, path_str = raw.split("=", 1)
        if alias and "/" not in alias and "\\" not in alias:
            return alias.strip(), Path(path_str.strip())
    return None, Path(raw)


def _summarize_exif(pillow_meta: dict[str, Any]) -> dict[str, Any]:
    non_boiler: dict[str, Any] = {}
    for section in ("ifd0", "exif"):
        for k, v in pillow_meta.get(section, {}).items():
            if k not in BOILERPLATE_EXIF:
                non_boiler[k] = v
    return {
        "has_gps": bool(pillow_meta.get("gps")),
        "has_icc": bool(pillow_meta.get("has_icc_profile")),
        "identifying_tags": non_boiler,
        "png_text_keys": sorted(pillow_meta.get("png_text", {}).keys()),
    }


def _compact_intake(record: dict[str, Any], intake_path: Path) -> dict[str, Any]:
    return {
        "case_id": record["case_id"],
        "case_dir": record["case_dir"],
        "intake_json": str(intake_path),
        "image_count": record["image_count"],
        "images": [
            {
                "filename": Path(im["evidence_path"]).name,
                "evidence_path": im["evidence_path"],
                "sha256": im["sha256"],
                "bytes": im["bytes"],
                "oriented_size": im["oriented_size"],
                "trailing_bytes": im["trailing"].get("trailing_bytes"),
                "exif_summary": _summarize_exif(im["pillow_metadata"]),
                "barcodes": im["barcodes"],
                "plates": {
                    "clean": im["plates"]["clean"],
                    "grid": im["plates"]["grid"],
                    "shadow_lift": im["plates"]["shadow_lift"],
                    "detail_boost": im["plates"]["detail_boost"],
                    "tile_count": len(im["plates"]["tiles"]),
                },
            }
            for im in record["images"]
        ],
    }


def cmd_intake(args: argparse.Namespace) -> dict[str, Any]:
    case_dir = (args.cases_dir / args.case_id).resolve()
    evidence_dir = case_dir / "evidence"
    plates_dir = case_dir / "output" / "plates"
    crops_dir = case_dir / "output" / "crops"
    reports_dir = case_dir / "output" / "reports"
    refs_dir = case_dir / "output" / "refs"
    for directory in (evidence_dir, plates_dir, crops_dir, reports_dir, refs_dir):
        directory.mkdir(parents=True, exist_ok=True)

    images_out: list[dict[str, Any]] = []
    used_names: set[str] = set()
    for idx, raw_spec in enumerate(args.images, start=1):
        alias, src_raw = _parse_image_spec(raw_spec)
        src_path = src_raw.resolve()
        if not src_path.is_file():
            raise FileNotFoundError(f"Image not found: {src_path}")
        if alias:
            alias_path = Path(alias)
            dest_name = alias if alias_path.suffix else f"{alias}{src_path.suffix}"
        else:
            dest_name = src_path.name
        if dest_name in used_names:
            stem_p = Path(dest_name)
            dest_name = f"{stem_p.stem}_{idx}{stem_p.suffix}"
        used_names.add(dest_name)
        evidence_path = evidence_dir / dest_name
        if src_path != evidence_path:
            shutil.copy2(src_path, evidence_path)

        stem = evidence_path.stem
        converted_path = plates_dir / f"{stem}_converted.png"
        rgb, pillow_meta, used_magick = _open_as_rgb(evidence_path, converted_path)
        if converted_path.is_file() and not used_magick:
            converted_path.unlink()

        clean_path = plates_dir / f"{stem}_clean.png"
        grid_path = plates_dir / f"{stem}_grid.png"
        shadow_path = plates_dir / f"{stem}_shadow_lift.png"
        detail_path = plates_dir / f"{stem}_detail_boost.png"

        rgb.save(clean_path)
        grid_img, grid_step = _make_grid_plate(rgb)
        grid_img.save(grid_path)
        _shadow_lift(rgb).save(shadow_path)
        _detail_boost(rgb).save(detail_path)
        tiles = [] if args.no_tiles else _generate_tiles(rgb, plates_dir / f"{stem}_tiles")

        barcodes = _scan_barcodes([clean_path, detail_path])
        images_out.append(
            {
                "index": idx,
                "original_source": str(src_path),
                "evidence_path": str(evidence_path),
                "sha256": _sha256(evidence_path),
                "bytes": evidence_path.stat().st_size,
                "oriented_size": list(rgb.size),
                "converted_via_magick": used_magick,
                "trailing": _trailing_bytes(evidence_path),
                "pillow_metadata": pillow_meta,
                "external_metadata": _external_metadata(evidence_path),
                "barcodes": barcodes,
                "plates": {
                    "clean": str(clean_path),
                    "grid": str(grid_path),
                    "grid_step_px": grid_step,
                    "shadow_lift": str(shadow_path),
                    "detail_boost": str(detail_path),
                    "tiles": tiles,
                },
            }
        )

    intake_record = {
        "case_id": args.case_id,
        "created_utc": datetime.now(UTC).isoformat(),
        "case_dir": str(case_dir),
        "image_count": len(images_out),
        "images": images_out,
    }
    intake_path = case_dir / "output" / "intake.json"
    intake_path.write_text(json.dumps(intake_record, indent=2) + "\n")

    case_meta_path = case_dir / "case.json"
    if not case_meta_path.exists():
        case_meta = {
            "case_id": args.case_id,
            "created_utc": intake_record["created_utc"],
            "status": "in_progress",
            "images": [
                {
                    "filename": Path(im["evidence_path"]).name,
                    "sha256": im["sha256"],
                    "bytes": im["bytes"],
                    "size": im["oriented_size"],
                }
                for im in images_out
            ],
        }
        case_meta_path.write_text(json.dumps(case_meta, indent=2) + "\n")

    timeline_path = case_dir / "timeline.jsonl"
    if not timeline_path.exists():
        timeline_path.touch()

    return intake_record if args.full_json else _compact_intake(intake_record, intake_path)


def _parse_box(raw: str) -> tuple[int, int, int, int]:
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4:
        raise ValueError("--box must be X,Y,W,H")
    x, y, w, h = (round(float(p)) for p in parts)
    if w <= 0 or h <= 0:
        raise ValueError("Crop width and height must be positive")
    return x, y, w, h


def cmd_crop(args: argparse.Namespace) -> dict[str, Any]:
    src = args.image.resolve()
    with Image.open(src) as img:
        rgb = ImageOps.exif_transpose(img).convert("RGB")
    img_w, img_h = rgb.size
    x, y, w, h = _parse_box(args.box)
    x0 = max(0, min(img_w - 1, x))
    y0 = max(0, min(img_h - 1, y))
    x1 = max(x0 + 1, min(img_w, x + w))
    y1 = max(y0 + 1, min(img_h, y + h))
    roi = rgb.crop((x0, y0, x1, y1))

    if args.rotate:
        roi = roi.rotate(-args.rotate, expand=True, resample=Image.Resampling.BICUBIC)

    raw_w, raw_h = roi.size
    scale = args.scale
    if scale is None:
        longest = max(raw_w, raw_h)
        scale = max(1.0, min(6.0, 480.0 / longest)) if longest < 320 else 1.0

    if args.resample == "nearest":
        resample = Image.Resampling.NEAREST
    elif args.resample == "lanczos":
        resample = Image.Resampling.LANCZOS
    else:
        resample = Image.Resampling.NEAREST if max(raw_w, raw_h) <= 96 else Image.Resampling.LANCZOS

    if abs(scale - 1.0) > 1e-3:
        roi = roi.resize(
            (max(1, round(raw_w * scale)), max(1, round(raw_h * scale))),
            resample,
        )

    out_prefix = args.out_prefix.resolve()
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    raw_out = out_prefix.with_name(f"{out_prefix.name}.png")
    roi.save(raw_out)

    outputs: dict[str, str] = {"crop": str(raw_out)}
    if not args.no_strip:
        contrasted = ImageOps.autocontrast(roi, cutoff=1)
        sharpened = contrasted.filter(ImageFilter.UnsharpMask(radius=2.0, percent=240, threshold=1))
        inv_gray = ImageOps.invert(ImageOps.autocontrast(roi.convert("L"), cutoff=1)).convert("RGB")
        strip = _hstack_panels(
            [
                ("RAW", roi),
                ("CONTRAST", contrasted),
                ("SHARPEN", sharpened),
                ("INV_GRAY", inv_gray),
            ],
            target_h=max(240, min(640, roi.height)),
        )
        strip_out = out_prefix.with_name(f"{out_prefix.name}_strip.png")
        strip.save(strip_out)
        outputs["strip"] = str(strip_out)

    if args.channels:
        r, g, b = roi.split()
        hsv = roi.convert("HSV")
        _, sat, _ = hsv.split()
        ch_strip = _hstack_panels(
            [
                ("RED", ImageOps.autocontrast(r, cutoff=1).convert("RGB")),
                ("GREEN", ImageOps.autocontrast(g, cutoff=1).convert("RGB")),
                ("BLUE", ImageOps.autocontrast(b, cutoff=1).convert("RGB")),
                ("SATURATION", ImageOps.autocontrast(sat, cutoff=1).convert("RGB")),
            ],
            target_h=max(240, min(640, roi.height)),
        )
        ch_out = out_prefix.with_name(f"{out_prefix.name}_channels.png")
        ch_strip.save(ch_out)
        outputs["channels"] = str(ch_out)

    return {
        "source": str(src),
        "source_size": [img_w, img_h],
        "clamped_box": [x0, y0, x1 - x0, y1 - y0],
        "rotate_cw_deg": args.rotate,
        "scale": round(scale, 3),
        "output_size": list(roi.size),
        "outputs": outputs,
    }


def _parse_segment(raw: str) -> tuple[str, float, float, float, float]:
    if ":" not in raw:
        raise ValueError(f"Segment must be 'name:x1,y1,x2,y2', got {raw!r}")
    name, coords = raw.split(":", 1)
    parts = [float(p.strip()) for p in coords.split(",")]
    if len(parts) != 4:
        raise ValueError(f"Segment coordinates must have 4 numbers, got {raw!r}")
    return name.strip(), parts[0], parts[1], parts[2], parts[3]


def cmd_measure(args: argparse.Namespace) -> dict[str, Any]:
    src = args.image.resolve()
    with Image.open(src) as img:
        rgb = ImageOps.exif_transpose(img).convert("RGB")

    segments: list[dict[str, Any]] = []
    for raw in args.segment:
        name, x1, y1, x2, y2 = _parse_segment(raw)
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        angle_cw = math.degrees(math.atan2(dy, dx))
        segments.append(
            {
                "name": name,
                "p1": [round(x1, 2), round(y1, 2)],
                "p2": [round(x2, 2), round(y2, 2)],
                "dx": round(dx, 2),
                "dy": round(dy, 2),
                "length_px": round(length, 3),
                "angle_cw_deg": round(angle_cw, 2),
            }
        )

    ratios: dict[str, float] = {}
    for i, seg_a in enumerate(segments):
        for j, seg_b in enumerate(segments):
            if i == j or seg_b["length_px"] <= 0:
                continue
            ratios[f"{seg_a['name']}/{seg_b['name']}"] = round(seg_a["length_px"] / seg_b["length_px"], 4)

    out_path = None
    if args.out:
        annotated = rgb.copy()
        draw = ImageDraw.Draw(annotated)
        palette = [
            (245, 194, 66),
            (94, 214, 245),
            (245, 110, 110),
            (130, 232, 145),
            (214, 152, 245),
        ]
        line_w = max(2, min(rgb.size) // 450)
        font = _load_font(max(14, min(26, min(rgb.size) // 45)))
        for idx, seg in enumerate(segments):
            color = palette[idx % len(palette)]
            x1, y1 = seg["p1"]
            x2, y2 = seg["p2"]
            draw.line([(x1, y1), (x2, y2)], fill=(12, 14, 18), width=line_w + 3)
            draw.line([(x1, y1), (x2, y2)], fill=color, width=line_w)
            r = max(4, line_w * 2)
            for px, py in ((x1, y1), (x2, y2)):
                draw.ellipse([px - r, py - r, px + r, py + r], fill=color, outline=(12, 14, 18), width=2)
            mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            label = f"{seg['name']}: {seg['length_px']:.1f}px"
            bbox = draw.textbbox((0, 0), label, font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.rectangle([mx + 4, my - th - 8, mx + tw + 12, my], fill=(16, 18, 22))
            draw.text((mx + 8 - bbox[0], my - th - 4 - bbox[1]), label, fill=color, font=font)
        out_path = args.out.resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        annotated.save(out_path)

    return {
        "source": str(src),
        "size": list(rgb.size),
        "segments": segments,
        "ratios": ratios,
        "annotated_image": str(out_path) if out_path else None,
    }


def cmd_compare(args: argparse.Namespace) -> dict[str, Any]:
    panels: list[tuple[str, Image.Image]] = []
    sources: list[str] = []
    for spec in args.panel:
        if "=" in spec:
            label, raw_path = spec.split("=", 1)
        else:
            raw_path = spec
            label = Path(raw_path).stem
        path = Path(raw_path).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Panel image not found: {path}")
        with Image.open(path) as img:
            panels.append((label.strip(), ImageOps.exif_transpose(img).convert("RGB")))
        sources.append(str(path))
    if len(panels) < 2:
        raise ValueError("compare requires at least 2 --panel arguments")

    sheet = _hstack_panels(panels, target_h=args.height)
    if args.max_width and sheet.width > args.max_width:
        scale = args.max_width / sheet.width
        sheet = sheet.resize(
            (args.max_width, max(1, round(sheet.height * scale))),
            Image.Resampling.LANCZOS,
        )
    out_path = args.out.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    return {
        "output": str(out_path),
        "size": list(sheet.size),
        "panels": [{"label": lbl, "source": src} for (lbl, _), src in zip(panels, sources, strict=True)],
    }


def cmd_log(args: argparse.Namespace) -> dict[str, Any]:
    case_dir = (args.cases_dir / args.case_id).resolve()
    case_dir.mkdir(parents=True, exist_ok=True)
    timeline_path = case_dir / "timeline.jsonl"
    confidence = json.loads(args.confidence_json) if args.confidence_json else None
    entry: dict[str, Any] = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "phase": args.phase,
        "summary": args.summary,
    }
    if args.hypothesis:
        entry["hypothesis"] = args.hypothesis
    if confidence is not None:
        entry["confidence"] = confidence
    if args.pivot:
        entry["pivot"] = True
    if args.evidence:
        entry["evidence"] = args.evidence
    with timeline_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    return {"timeline": str(timeline_path), "entry": entry}


def cmd_finalize(args: argparse.Namespace) -> dict[str, Any]:
    case_dir = (args.cases_dir / args.case_id).resolve()
    intake_path = case_dir / "output" / "intake.json"
    if not intake_path.is_file():
        raise FileNotFoundError(f"Missing intake.json: {intake_path}")
    intake = json.loads(intake_path.read_text(encoding="utf-8"))
    case_path = case_dir / "case.json"
    case = json.loads(case_path.read_text(encoding="utf-8")) if case_path.is_file() else {"case_id": args.case_id}

    verdict = json.loads(args.verdict_json)
    confidence = json.loads(args.confidence_json)
    now = datetime.now(UTC).isoformat()

    verified_images = [
        {
            "filename": Path(im["evidence_path"]).name,
            "sha256": im["sha256"],
            "bytes": im["bytes"],
            "size": im["oriented_size"],
            "trailing_bytes": im["trailing"].get("trailing_bytes"),
            "barcodes": len(im.get("barcodes", [])),
        }
        for im in intake["images"]
    ]

    case["status"] = args.status
    case["updated_utc"] = now
    case["verdict"] = verdict
    case["confidence"] = confidence
    case["images"] = verified_images
    case_path.write_text(json.dumps(case, indent=2) + "\n", encoding="utf-8")

    hypothesis = args.hypothesis
    if not hypothesis and isinstance(verdict, dict):
        parts = [str(verdict[k]) for k in ("make", "model", "sku") if verdict.get(k)]
        hypothesis = " ".join(parts) if parts else None

    timeline_path = case_dir / "timeline.jsonl"
    entry: dict[str, Any] = {
        "timestamp_utc": now,
        "phase": "final",
        "summary": args.summary,
        "confidence": confidence,
    }
    if hypothesis:
        entry["hypothesis"] = hypothesis
    with timeline_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")

    md_lines = [
        f"- `{im['filename']}`: `{im['size'][0]}x{im['size'][1]}`, `{im['bytes']:,}` bytes, "
        f"SHA-256 `{im['sha256']}`, trailing bytes `{im['trailing_bytes']}`, barcodes `{im['barcodes']}`."
        for im in verified_images
    ]
    return {
        "case_json": str(case_path),
        "timeline": str(timeline_path),
        "status": args.status,
        "images": verified_images,
        "evidence_markdown": "\n".join(md_lines),
    }


def build_parser() -> argparse.ArgumentParser:
    default_cases = _default_cases_dir()
    parser = argparse.ArgumentParser(description="Identify-this forensic image toolkit.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_intake = sub.add_parser("intake", help="Hash evidence, extract metadata/barcodes, and render plates.")
    p_intake.add_argument("case_id", help="Case directory name under cases/.")
    p_intake.add_argument(
        "images",
        nargs="+",
        help="Input image path(s) or 'CleanName.jpg=/path/to/uuid.jpg' pairs.",
    )
    p_intake.add_argument("--cases-dir", type=Path, default=default_cases, help="Override cases directory.")
    p_intake.add_argument("--no-tiles", action="store_true", help="Skip native-resolution tile generation.")
    p_intake.add_argument("--full-json", action="store_true", help="Print full intake JSON instead of compact summary.")
    p_intake.set_defaults(func=cmd_intake)

    p_crop = sub.add_parser("crop", help="Extract and enhance a pixel region of interest.")
    p_crop.add_argument("image", type=Path, help="Source image (prefer *_clean.png).")
    p_crop.add_argument("out_prefix", type=Path, help="Output file path prefix (without .png).")
    p_crop.add_argument("--box", required=True, help="Pixel box X,Y,W,H.")
    p_crop.add_argument("--rotate", type=float, default=0.0, help="Clockwise rotation in degrees.")
    p_crop.add_argument("--scale", type=float, default=None, help="Upscale factor (default auto).")
    p_crop.add_argument("--resample", choices=("auto", "nearest", "lanczos"), default="auto")
    p_crop.add_argument("--no-strip", action="store_true", help="Do not generate 4-panel forensic strip.")
    p_crop.add_argument("--channels", action="store_true", help="Generate R/G/B/Saturation strip.")
    p_crop.set_defaults(func=cmd_crop)

    p_measure = sub.add_parser("measure", help="Compute pixel distances, angles, and dimensionless ratios.")
    p_measure.add_argument("image", type=Path, help="Source image.")
    p_measure.add_argument(
        "--segment",
        action="append",
        required=True,
        help="Repeatable landmark segment formatted as 'name:x1,y1,x2,y2'.",
    )
    p_measure.add_argument("--out", type=Path, default=None, help="Optional annotated verification PNG.")
    p_measure.set_defaults(func=cmd_measure)

    p_compare = sub.add_parser("compare", help="Stitch evidence and candidate reference panels side by side.")
    p_compare.add_argument(
        "--panel",
        action="append",
        required=True,
        help="Repeatable 'Label=/path/to/image' panel specification.",
    )
    p_compare.add_argument("--out", type=Path, required=True, help="Output PNG path.")
    p_compare.add_argument("--height", type=int, default=720, help="Normalized panel height in pixels.")
    p_compare.add_argument("--max-width", type=int, default=2400, help="Cap total sheet width (0 disables).")
    p_compare.set_defaults(func=cmd_compare)

    p_log = sub.add_parser("log", help="Append a structured hypothesis/confidence update to timeline.jsonl.")
    p_log.add_argument("case_id", help="Case directory name under cases/.")
    p_log.add_argument("--cases-dir", type=Path, default=default_cases, help="Override cases directory.")
    p_log.add_argument("--phase", required=True, help="Workflow phase (e.g. first_impression, round1, pivot, final).")
    p_log.add_argument("--summary", required=True, help="Concise update summary.")
    p_log.add_argument("--hypothesis", default=None, help="Current leading make/model/variant.")
    p_log.add_argument("--confidence-json", default=None, help="JSON object of confidence scores.")
    p_log.add_argument("--pivot", action="store_true", help="Mark this entry as a change of mind / pivot.")
    p_log.add_argument("--evidence", action="append", default=None, help="Repeatable evidence reference.")
    p_log.set_defaults(func=cmd_log)

    p_fin = sub.add_parser("finalize", help="Update case.json from intake.json and append final timeline entry.")
    p_fin.add_argument("case_id", help="Case directory name under cases/.")
    p_fin.add_argument("--cases-dir", type=Path, default=default_cases, help="Override cases directory.")
    p_fin.add_argument("--status", choices=("resolved", "partial", "unresolved"), required=True)
    p_fin.add_argument("--verdict-json", required=True, help="JSON verdict object.")
    p_fin.add_argument("--confidence-json", required=True, help="JSON confidence object.")
    p_fin.add_argument("--summary", required=True, help="Final summary for timeline.jsonl.")
    p_fin.add_argument("--hypothesis", default=None, help="Optional headline hypothesis for timeline.jsonl.")
    p_fin.set_defaults(func=cmd_finalize)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    result = args.func(args)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
