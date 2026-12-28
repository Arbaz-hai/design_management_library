"""Seed original, searchable drawings for the public catalogue."""
import io
from PIL import Image, ImageDraw
from .catalog import add, connection, save_blob


def seed():
    rooms = [
        ("Kitchen", "Island kitchen", "island", (170, 135, 325, 210)),
        ("Bedroom", "Bedroom with reading nook", "bed", (120, 85, 265, 225)),
        ("Living room", "Living room with window seat", "window seat", (80, 62, 400, 110)),
        ("Office", "Open study with central desk", "desk", (190, 130, 315, 195)),
    ]
    with connection() as db:
        for category, title, label, furniture in rooms:
            image = Image.new("RGB", (520, 360), "#f4f1e8")
            pen = ImageDraw.Draw(image)
            pen.rectangle((46, 46, 474, 290), outline="#30473f", width=7)
            pen.rectangle(furniture, fill="#b7cbb8", outline="#30473f", width=2)
            pen.text((furniture[0]+8, furniture[1]+8), label, fill="#24392f")
            pen.line((375, 289, 435, 289), fill="#f4f1e8", width=8)
            pen.arc((315, 230, 435, 350), 270, 360, fill="#30473f", width=2)
            pen.text((46, 315), title, fill="#24392f")
            data = io.BytesIO()
            image.save(data, "PNG")
            add(db, original=save_blob(data.getvalue(), "originals", ".png"),
                name=title+".png", view="Plan", title=title, category=category,
                description=f"{category} floor plan. {title}.", origin="Portfolio drawing",
                fmt="PNG", image=image)
