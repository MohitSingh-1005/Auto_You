import os
import math
import random
import hashlib

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1080
HEIGHT = 1920

FONT_PATH = (
    "/usr/share/fonts/truetype/dejavu/"
    "DejaVuSans-Bold.ttf"
)

THEMES = {
    "space": ((12, 20, 65), (85, 35, 160)),
    "science": ((8, 45, 75), (15, 140, 160)),
    "human": ((55, 12, 45), (175, 45, 85)),
    "ocean": ((5, 35, 85), (10, 155, 175)),
    "animal": ((15, 55, 35), (80, 150, 65)),
    "technology": ((15, 25, 65), (30, 100, 190)),
    "default": ((25, 20, 70), (110, 55, 160))
}


class VisualFallback:

    def get_theme(self, keyword):

        keyword = keyword.lower()

        groups = {
            "space": [
                "space", "planet", "sun", "moon",
                "earth", "galaxy", "venus", "mars"
            ],
            "human": [
                "human", "heart", "blood", "brain",
                "stomach", "body", "anatomy"
            ],
            "ocean": [
                "ocean", "sea", "fish", "water"
            ],
            "animal": [
                "animal", "wildlife", "bird", "lion"
            ],
            "technology": [
                "technology", "computer", "robot",
                "artificial intelligence"
            ],
            "science": [
                "science", "physics", "chemistry"
            ]
        }

        for theme, words in groups.items():
            if any(word in keyword for word in words):
                return theme

        return "default"

    def create_background(self, theme):

        first, second = THEMES[theme]

        image = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(image)

        for y in range(HEIGHT):

            ratio = y / (HEIGHT - 1)

            color = tuple(
                int(a + (b - a) * ratio)
                for a, b in zip(first, second)
            )

            draw.line(
                (0, y, WIDTH, y),
                fill=color
            )

        return image

    def draw_graphics(self, image, theme, rng):

        draw = ImageDraw.Draw(image)

        for _ in range(100):

            x = rng.randint(0, WIDTH)
            y = rng.randint(0, HEIGHT)
            radius = rng.randint(2, 8)

            draw.ellipse(
                (
                    x - radius,
                    y - radius,
                    x + radius,
                    y + radius
                ),
                fill=(170, 195, 230)
            )

        cx = WIDTH // 2
        cy = 750

        if theme == "space":

            for radius in range(310, 0, -1):

                ratio = radius / 310

                color = (
                    int(50 + 110 * ratio),
                    int(100 + 80 * ratio),
                    int(180 + 60 * ratio)
                )

                draw.ellipse(
                    (
                        cx - radius,
                        cy - radius,
                        cx + radius,
                        cy + radius
                    ),
                    fill=color
                )

            draw.ellipse(
                (90, 610, 990, 890),
                outline=(255, 210, 100),
                width=12
            )

        elif theme == "human":

            points = []

            for degree in range(360):

                t = math.radians(degree)

                x = 16 * math.sin(t) ** 3

                y = (
                    13 * math.cos(t)
                    - 5 * math.cos(2 * t)
                    - 2 * math.cos(3 * t)
                    - math.cos(4 * t)
                )

                points.append(
                    (cx + x * 18, cy - y * 18)
                )

            draw.polygon(
                points,
                fill=(235, 55, 85)
            )

        else:

            for radius in range(100, 350, 50):

                draw.ellipse(
                    (
                        cx - radius,
                        cy - radius,
                        cx + radius,
                        cy + radius
                    ),
                    outline=(100, 220, 245),
                    width=6
                )

            for angle in range(0, 360, 45):

                radians = math.radians(angle)

                x = cx + int(300 * math.cos(radians))
                y = cy + int(300 * math.sin(radians))

                draw.line(
                    (cx, cy, x, y),
                    fill=(120, 220, 245),
                    width=5
                )

                draw.ellipse(
                    (x - 22, y - 22, x + 22, y + 22),
                    fill=(255, 220, 70)
                )

        return image

    def create_visual(self, keyword, output_path):

        theme = self.get_theme(keyword)

        seed = int(
            hashlib.sha256(
                keyword.encode()
            ).hexdigest()[:8],
            16
        )

        rng = random.Random(seed)

        image = self.create_background(theme)

        image = self.draw_graphics(
            image,
            theme,
            rng
        )

        draw = ImageDraw.Draw(image)

        title = keyword.upper().strip()

        for size in range(65, 23, -3):

            font = ImageFont.truetype(
                FONT_PATH,
                size
            )

            if draw.textlength(title, font=font) <= 920:
                break

        draw.rounded_rectangle(
            (60, 180, 1020, 330),
            radius=35,
            fill=(15, 20, 40)
        )

        draw.text(
            (WIDTH // 2, 255),
            title,
            font=font,
            fill=(255, 220, 70),
            anchor="mm"
        )

        image.save(
            output_path,
            quality=95
        )

        print("Created local visual:", keyword)

        return output_path

    def generate(self, keywords, output_dir):

        os.makedirs(
            output_dir,
            exist_ok=True
        )

        keywords = [
            str(keyword).strip()
            for keyword in keywords
            if str(keyword).strip()
        ]

        keywords = list(dict.fromkeys(keywords))

        if not keywords:
            keywords = ["Amazing Facts"]

        paths = []

        for index, keyword in enumerate(keywords[:8]):

            path = os.path.join(
                output_dir,
                f"fallback_{index}.jpg"
            )

            paths.append(
                self.create_visual(keyword, path)
            )

        print(
            f"Generated {len(paths)} local visuals"
        )

        return paths
