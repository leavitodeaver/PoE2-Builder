"""The window's icon: the page's gold diamond. Writes icon.ico (Windows, the page) and icon.png (Linux) into builder/web/static
(run once; the files are committed)."""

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
    static = Path(__file__).resolve().parents[1] / "builder" / "web" / "static"
    diamond().save(static / "icon.ico", sizes=[(n, n) for n in SIZES])
    diamond().resize((256, 256), Image.Resampling.LANCZOS).save(static / "icon.png", optimize=True)
    for path in (static / "icon.ico", static / "icon.png"):
        print(path, path.stat().st_size, "bytes")
