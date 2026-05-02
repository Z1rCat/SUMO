from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
OUT_PATH = ROOT / "目标函数对比_无箭头文字版.png"


def get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        Path(r"C:\Windows\Fonts\msyhbd.ttc") if bold else Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
        Path(r"C:\Windows\Fonts\simsun.ttc"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> tuple[int, int]:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0], box[3] - box[1]


def centered_text(
    draw: ImageDraw.ImageDraw,
    center_x: float,
    y: float,
    text: str,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int] = (0, 0, 0),
) -> None:
    w, _ = text_size(draw, text, font)
    draw.text((center_x - w / 2, y), text, fill=fill, font=font)


def draw_rotated_text(
    image: Image.Image,
    xy: tuple[int, int],
    text: str,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int] = (0, 0, 0),
) -> None:
    tmp = Image.new("RGBA", (360, 90), (255, 255, 255, 0))
    tmp_draw = ImageDraw.Draw(tmp)
    tmp_draw.text((0, 0), text, fill=fill + (255,), font=font)
    rotated = tmp.rotate(90, expand=True)
    image.alpha_composite(rotated, xy)


def main() -> None:
    labels = ["调度前", "初始可行解", "历史最佳可行解"]
    values = [15.8583, 0.8333, 0.1667]

    width, height = 2048, 1228
    margin_left = 135
    margin_right = 70
    margin_top = 105
    margin_bottom = 145
    plot_left = margin_left
    plot_right = width - margin_right
    plot_top = margin_top
    plot_bottom = height - margin_bottom
    plot_width = plot_right - plot_left
    plot_height = plot_bottom - plot_top

    y_max = 17.2
    y_ticks = list(range(0, 18, 2))

    image = Image.new("RGBA", (width, height), (255, 255, 255, 255))
    draw = ImageDraw.Draw(image)

    title_font = get_font(48)
    axis_font = get_font(34)
    tick_font = get_font(30)
    value_font = get_font(34)

    title = "优化前、初始解与历史最佳可行解目标函数对比"
    centered_text(draw, width / 2, 18, title, title_font)

    grid_color = (210, 210, 210)
    axis_color = (0, 0, 0)
    bar_color = (31, 119, 180)

    def y_to_px(value: float) -> float:
        return plot_bottom - value / y_max * plot_height

    # Horizontal dashed gridlines and y-axis ticks.
    for tick in y_ticks:
        y = y_to_px(tick)
        dash = 12
        gap = 8
        x = plot_left
        while x < plot_right:
            draw.line((x, y, min(x + dash, plot_right), y), fill=grid_color, width=2)
            x += dash + gap
        tw, th = text_size(draw, str(tick), tick_font)
        draw.text((plot_left - tw - 24, y - th / 2), str(tick), fill=axis_color, font=tick_font)

    # Axes.
    draw.line((plot_left, plot_top, plot_left, plot_bottom), fill=axis_color, width=4)
    draw.line((plot_left, plot_bottom, plot_right, plot_bottom), fill=axis_color, width=4)

    group_centers = [
        plot_left + plot_width * 0.14,
        plot_left + plot_width * 0.50,
        plot_left + plot_width * 0.86,
    ]
    bar_width = 360

    for center, label, value in zip(group_centers, labels, values):
        x1 = center - bar_width / 2
        x2 = center + bar_width / 2
        y1 = y_to_px(value)
        draw.rectangle((x1, y1, x2, plot_bottom), fill=bar_color)

        value_text = f"{value:.4f}"
        centered_text(draw, center, y1 - 54, value_text, value_font)
        centered_text(draw, center, plot_bottom + 22, label, axis_font)

    # Axis label.
    draw_rotated_text(image, (18, int((plot_top + plot_bottom) / 2 - 190)), "目标函数值 obj", axis_font)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(OUT_PATH, quality=95)
    print(OUT_PATH)


if __name__ == "__main__":
    main()
