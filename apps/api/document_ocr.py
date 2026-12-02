"""Extrae texto provisional de una imagen para revisión humana."""

import subprocess


def extract_image_text(image: bytes, *, language: str = "spa") -> str:
    if not image or len(image) > 5 * 1024 * 1024:
        raise ValueError("La imagen debe ocupar entre 1 byte y 5 MiB")
    if not image.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        raise ValueError("Solo se admiten imágenes PNG o JPEG")
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", language, "--psm", "6"],
            input=image,
            capture_output=True,
            timeout=15,
            check=True,
        )
    except (OSError, subprocess.TimeoutExpired, subprocess.CalledProcessError):
        raise RuntimeError("No se pudo completar la extracción provisional") from None
    return result.stdout.decode("utf-8").strip()
