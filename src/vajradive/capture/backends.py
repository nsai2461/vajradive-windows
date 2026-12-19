"""Windows screen grab backends. Returns a PIL RGB image scaled to target max_edge."""

from __future__ import annotations

from PIL import Image

from .._win32 import ensure_dpi_aware
from ..types import DisplayGeometry
from .gate import downscale


class CaptureError(RuntimeError):
    pass


class MSSBackend:
    """Fast Windows desktop screen capture via mss (DXGI/GDI)."""

    name = "mss"

    def __init__(self) -> None:
        import mss

        ensure_dpi_aware()
        self._mss = mss.MSS

    def grab(self, display: DisplayGeometry, max_edge: int) -> Image.Image:
        region = {
            "left": int(display.x),
            "top": int(display.y),
            "width": int(display.width_pt),
            "height": int(display.height_pt),
        }
        with self._mss() as sct:
            shot = sct.grab(region)
        pixels = getattr(shot, "raw", None)
        if pixels is None:
            pixels = shot.bgra
        img = Image.frombytes("RGB", shot.size, pixels, "raw", "BGRX")
        return downscale(img, max_edge)


def make_backend(prefer: str = "auto", exclude_bundle_ids: list[str] | None = None):
    if prefer in ("auto", "mss", "win32", "wgc"):
        try:
            return MSSBackend()
        except Exception as exc:
            raise CaptureError(f"Windows screen capture failed: {exc}") from exc
    raise CaptureError(f"unknown Windows capture backend {prefer}")
