"""Genera assets/icono.ico (solo hace falta correrlo si se cambia el diseño).

uv run --with pillow assets/generar_icono.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

ESCALA = 4  # se dibuja grande y se reduce para bordes suaves
LADO = 256 * ESCALA


def degradado(lado: int, arriba: tuple, abajo: tuple) -> Image.Image:
    img = Image.new("RGBA", (lado, lado))
    d = ImageDraw.Draw(img)
    for y in range(lado):
        t = y / (lado - 1)
        color = tuple(round(a + (b - a) * t) for a, b in zip(arriba, abajo))
        d.line([(0, y), (lado, y)], fill=color + (255,))
    return img


def dibujar() -> Image.Image:
    s = LADO / 256
    fondo = degradado(LADO, (255, 72, 66), (190, 18, 30))
    mascara = Image.new("L", (LADO, LADO), 0)
    ImageDraw.Draw(mascara).rounded_rectangle(
        [8 * s, 8 * s, 248 * s, 248 * s], radius=56 * s, fill=255
    )
    icono = Image.new("RGBA", (LADO, LADO), (0, 0, 0, 0))
    icono.paste(fondo, (0, 0), mascara)

    d = ImageDraw.Draw(icono)
    blanco = (255, 255, 255, 255)
    # Flecha hacia abajo
    d.rounded_rectangle([112 * s, 52 * s, 144 * s, 150 * s], radius=14 * s, fill=blanco)
    d.polygon([(70 * s, 120 * s), (186 * s, 120 * s), (128 * s, 178 * s)], fill=blanco)
    # Bandeja
    d.rounded_rectangle([60 * s, 192 * s, 196 * s, 214 * s], radius=11 * s, fill=blanco)
    return icono


if __name__ == "__main__":
    destino = Path(__file__).with_name("icono.ico")
    grande = dibujar().resize((256, 256), Image.LANCZOS)
    grande.save(destino, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    grande.save(destino.with_suffix(".png"))
    print(destino)
