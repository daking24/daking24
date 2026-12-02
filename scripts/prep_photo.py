"""
Prep the source portrait for the ASCII-art generator.

Steps: remove the background (rembg), composite the cut-out onto pure
white, boost local contrast (CLAHE) so the ASCII ramp has something to
bite into, then save as grayscale.

Usage:
    python scripts/prep_photo.py <source.jpg> [output.png]

The source photo is never committed (see .gitignore) -- this script
is meant to be run locally, once, whenever you want to regenerate the
ASCII art from a new photo.
"""
import io
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from rembg import new_session, remove

DEFAULT_OUTPUT = "source-prepped.png"

# u2net is rembg's standard general-purpose model (~176MB) -- noticeably
# better cutout quality than u2netp, and far smaller/faster to fetch than
# the multi-hundred-MB "bria-rmbg" model rembg defaults to otherwise.
_SESSION = new_session("u2net")


def prep(source_path: str, output_path: str) -> None:
    source_bytes = Path(source_path).read_bytes()

    # 1. Remove background -> RGBA with a real alpha channel.
    cutout_bytes = remove(source_bytes, session=_SESSION)
    cutout = Image.open(io.BytesIO(cutout_bytes)).convert("RGBA")

    # 2. Composite onto pure white using the alpha mask.
    white_bg = Image.new("RGBA", cutout.size, (255, 255, 255, 255))
    composited = Image.alpha_composite(white_bg, cutout).convert("RGB")

    # 3. Boost local contrast with CLAHE (operates on the L channel in LAB).
    bgr = cv2.cvtColor(np.array(composited), cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    l_channel = clahe.apply(l_channel)
    lab = cv2.merge((l_channel, a_channel, b_channel))
    contrast_boosted = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

    # 4. Grayscale for the ASCII-art mapping step.
    gray = cv2.cvtColor(contrast_boosted, cv2.COLOR_BGR2GRAY)

    cv2.imwrite(output_path, gray)
    print(f"Wrote {output_path} ({gray.shape[1]}x{gray.shape[0]}, grayscale)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/prep_photo.py <source.jpg> [output.png]")
        sys.exit(1)
    src = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_OUTPUT
    prep(src, out)
