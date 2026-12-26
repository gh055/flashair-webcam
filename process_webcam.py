#!/usr/bin/env python3
"""
flashair.py

CLI utility for postprocessing webcam images with masked areas and timestamp.
"""

from __future__ import annotations

import argparse
import warnings
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def load_font(font_path: str | None, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:

    candidates = [
        font_path,
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
        "/System/Library/Fonts/Menlo.ttc",
        "C:\\Windows\\Fonts\\consolab.ttf",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def apply_masked_blur(
    image: Image.Image,
    mask: Image.Image,
    blur_radius: float = 18.0,
    feather_radius: float = 4.0,
    invert_mask: bool = False,
) -> Image.Image:

    rgb = image.convert("RGB")
    mask_l = mask.convert("L")

    if mask_l.size != rgb.size:
        mask_l = mask_l.resize(rgb.size, Image.Resampling.BILINEAR)

    if invert_mask:
        mask_l = Image.eval(mask_l, lambda px: 255 - px)

    if feather_radius > 0:
        mask_l = mask_l.filter(ImageFilter.GaussianBlur(radius=feather_radius))

    blurred = rgb.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    return Image.composite(blurred, rgb, mask_l)


def draw_high_contrast_text(
    image: Image.Image,
    lines: list[str],
    font_path: str | None = None,
    font_size: int = 28,
    margin: int = 24,
    line_spacing: int = 12,
    anchor_bottom: bool = True,
) -> Image.Image:

    out = image.copy()
    draw = ImageDraw.Draw(out)
    font = load_font(font_path, font_size)

    # Measure each line using bounding boxes
    metrics: list[tuple[str, int, int, int, int]] = []
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        left, top, right, bottom = bbox
        metrics.append((line, left, top, right - left, bottom - top))

    total_height = sum(h for _, _, _, _, h in metrics) + line_spacing * max(0, len(metrics) - 1)

    if anchor_bottom:
        y = out.height - margin - total_height
    else:
        y = margin

    stroke_width = max(2, round(font_size * 0.08))

    for line, left, top, _, h in metrics:
        x = margin
        # Subtle offset shadow for extra separation against busy clouds/noise
        shadow_offset = max(1, stroke_width // 2)
        draw.text(
            (x - left + shadow_offset, y - top + shadow_offset),
            line,
            font=font,
            fill=(0, 0, 0, 180),
            stroke_width=stroke_width,
            stroke_fill=(0, 0, 0, 220),
        )
        # Crisp white foreground text with dark outline
        draw.text(
            (x - left, y - top),
            line,
            font=font,
            fill=(255, 255, 255, 255),
            stroke_width=stroke_width,
            stroke_fill=(0, 0, 0, 96),
        )
        y += h + line_spacing

    return out


def resize_to_width(image: Image.Image, target_width: int) -> Image.Image:

    if target_width <= 0 or image.width == target_width:
        return image
    scale = target_width / image.width
    target_height = max(1, round(image.height * scale))
    resample = (
        Image.Resampling.LANCZOS
        if target_width < image.width
        else Image.Resampling.BICUBIC
    )
    return image.resize((target_width, target_height), resample=resample)


def parse_crop_box(value: str) -> tuple[int, int, int, int]:

    parts = [p.strip() for p in value.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("Crop must be in 'x1,y1,x2,y2' format.")
    try:
        x1, y1, x2, y2 = (int(p) for p in parts)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Crop coordinates must be integers.") from exc

    if x1 < 0 or y1 < 0:
        raise argparse.ArgumentTypeError("Crop coordinates must be non-negative.")
    if x2 <= x1 or y2 <= y1:
        raise argparse.ArgumentTypeError("Crop box must satisfy x2 > x1 and y2 > y1.")

    return (x1, y1, x2, y2)


def crop_image(image: Image.Image, box: tuple[int, int, int, int]) -> Image.Image:

    x1, y1, x2, y2 = box
    clamped = (
        min(x1, image.width),
        min(y1, image.height),
        min(x2, image.width),
        min(y2, image.height),
    )
    if clamped[2] <= clamped[0] or clamped[3] <= clamped[1]:
        raise ValueError(
            f"Crop box {box} is outside image dimensions ({image.width}x{image.height})."
        )

    return image.crop(clamped)


def get_file_creation_datetime(path: Path) -> datetime:

    stat = path.stat()
    ts = getattr(stat, "st_birthtime", None)
    if ts is None:
        ts = stat.st_mtime
    return datetime.fromtimestamp(ts).astimezone()


def main() -> None:

    parser = argparse.ArgumentParser(description="Blur masked webcam regions and add text overlay.")
    parser.add_argument("input_jpg", type=Path)
    parser.add_argument("output_jpg", type=Path)
    parser.add_argument("--width", type=int, default=1280, help="Downsize input image to this width while preserving aspect ratio (default: 1280)")
    parser.add_argument("--crop", type=parse_crop_box, default=None, help="Optional crop box 'x1,y1,x2,y2' (origin: upper-left) applied before downsizing")
    parser.add_argument("--mask", type=Path, default=None, help="Optional B/W or alpha mask matching image dimensions; omit to skip blurring")
    parser.add_argument("--label", default="WEBCAM", help="Static/dynamic station text")
    parser.add_argument("--timestamp", default=None, help="ISO or custom timestamp; defaults to now UTC")
    parser.add_argument("--blur-radius", type=float, default=32.0)
    parser.add_argument("--feather-radius", type=float, default=4.0)
    parser.add_argument("--invert-mask", action="store_true", help="Blur dark areas instead of white")
    parser.add_argument("--font", default=None, help="Path to .ttf/.otf monospace font")
    parser.add_argument("--font-size", type=int, default=28)
    parser.add_argument("--quality", type=int, default=80)
    args = parser.parse_args()

    # Establish default timestamp
    if args.timestamp:
        ts = args.timestamp
    else:
        file_dt = get_file_creation_datetime(args.input_jpg)
        ts = file_dt.strftime("%d.%m.%Y %H:%M %Z").strip()

    # Compose annotation of label and timestamp
    lines = [args.label, ts]

    # Create overlay
    with warnings.catch_warnings():

        warnings.filterwarnings(
            "ignore",
            message=r".*malformed MPO file.*",
            category=UserWarning,
        )
            
        with Image.open(args.input_jpg) as img:

            # Load the image
            img.load()

            # 1. Optional crop (origin = upper-left) before downsizing
            working = crop_image(img, args.crop) if args.crop is not None else img

            # 2. Downsize input (preserving aspect ratio)
            processed = resize_to_width(working, args.width)

            # 2. Optional masked foreground blur
            if args.mask is not None:
                with Image.open(args.mask) as mask:
                    mask_channel = mask.getchannel("A") if mask.mode == "RGBA" else mask
                    processed = apply_masked_blur(
                        image=processed,
                        mask=mask_channel,
                        blur_radius=args.blur_radius,
                        feather_radius=args.feather_radius,
                        invert_mask=args.invert_mask,
                    )

            # 3. Draw character-only overlay
            processed = draw_high_contrast_text(
                image=processed,
                lines=lines,
                font_path=args.font,
                font_size=args.font_size,
            )

            args.output_jpg.parent.mkdir(parents=True, exist_ok=True)
            processed.save(args.output_jpg, format="JPEG", quality=args.quality, subsampling=0)

if __name__ == "__main__":
    main()