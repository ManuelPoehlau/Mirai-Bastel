"""Shows ready-made RGB pictures in the window (the playblast, AD-046 §17): one streaming texture, drawn by the backdrop's
quad program (AD-042 §7.5), fitted into the window with its aspect kept."""

from __future__ import annotations

import ctypes

import numpy as np

from .backdrop import Backdrop
from .backdrop_pass import BackdropPass


def fit_corners(picture: tuple[int, int], window: tuple[int, int]) -> tuple[tuple[float, float], ...]:
    """The picture's NDC corners (top-left, top-right, bottom-right, bottom-left): as large as fits, centred."""
    ratio = (picture[0] * window[1]) / max(1, picture[1] * window[0])
    # a picture stored smaller loses up to factor - 1 pixels per side: that is no aspect change, no border for it
    x, y = (1.0, 1.0) if abs(ratio - 1.0) < 0.01 else (min(1.0, ratio), min(1.0, 1.0 / ratio))
    return ((-x, y), (x, y), (x, -y), (-x, -y))


class PictureViewer:
    def __init__(self) -> None:
        self._pass = BackdropPass()
        self._texture = 0
        self._size: tuple[int, int] | None = None
        self._serial = None
        self.uploads = 0

    def draw(self, picture: np.ndarray, serial, width: int, height: int) -> None:
        """`picture`: `(h, w, 3)` uint8, bottom row first; a `serial` already on the GPU is not uploaded again."""
        size = (picture.shape[1], picture.shape[0])
        if serial != self._serial or size != self._size:
            self._upload(picture, size)
            self._serial = serial
        self._pass.draw_image(Backdrop(gate=(1.0, 1.0), corners=fit_corners(size, (width, height)),
                                       texture=self._texture, texture_size=size))

    def _upload(self, picture: np.ndarray, size: tuple[int, int]) -> None:
        from pyglet import gl

        bound, align = gl.GLint(), gl.GLint()
        gl.glGetIntegerv(gl.GL_TEXTURE_BINDING_2D, ctypes.byref(bound))
        gl.glGetIntegerv(gl.GL_UNPACK_ALIGNMENT, ctypes.byref(align))
        gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, 1)
        pixels = picture.ctypes.data_as(ctypes.POINTER(ctypes.c_ubyte))
        if size != self._size:
            self._drop_texture()
            tex = gl.GLuint()
            gl.glGenTextures(1, ctypes.byref(tex))
            self._texture = tex.value
            gl.glBindTexture(gl.GL_TEXTURE_2D, self._texture)
            for name, value in ((gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR), (gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR),
                                (gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE), (gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)):
                gl.glTexParameteri(gl.GL_TEXTURE_2D, name, value)
            gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGB8, size[0], size[1], 0, gl.GL_RGB, gl.GL_UNSIGNED_BYTE, pixels)
            self._size = size
        else:
            gl.glBindTexture(gl.GL_TEXTURE_2D, self._texture)
            gl.glTexSubImage2D(gl.GL_TEXTURE_2D, 0, 0, 0, size[0], size[1], gl.GL_RGB, gl.GL_UNSIGNED_BYTE, pixels)
        gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, align.value)
        gl.glBindTexture(gl.GL_TEXTURE_2D, bound.value)
        self.uploads += 1

    def _drop_texture(self) -> None:
        if self._texture:
            from pyglet import gl

            gl.glDeleteTextures(1, ctypes.byref(gl.GLuint(self._texture)))
        self._texture, self._size, self._serial = 0, None, None

    def release(self) -> None:
        """Frees the texture and the program (GL current when anything was drawn)."""
        self._drop_texture()
        self._pass.release()
