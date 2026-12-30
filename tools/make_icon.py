"""The window's icon: the page's gold diamond. Writes builder/web/static/icon.ico (run once; the file is committed)."""

from pathlib import Path

from PIL import Image, ImageDraw

SIZE, SIZES = 1024, (16, 20, 24, 32, 40, 48, 64, 128, 256)


def diamond() -> Image.Image:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    middle, edge = SIZE // 2, 40
    top, right, bottom, left = (middle, edge), (SIZE - edge, middle), (middle, SIZE - edge), (edge, middle)
    for points, colour in (((top, right, (middle, middle)), "#e2a552"), ((right, bottom, (middle, middle)), "#a86c2a"),
                           ((bottom, left, (middle, middle)), "#8a5520"), ((left, top, (middle, middle)), "#f0c987")):
        draw.polygon(points, fill=colour)
    draw.line([top, right, bottom, left, top], fill="#3a2410", width=26, joint="curve")
    return image


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "builder" / "web" / "static" / "icon.ico"
    diamond().save(path, sizes=[(n, n) for n in SIZES])
    print(path, path.stat().st_size, "bytes")
