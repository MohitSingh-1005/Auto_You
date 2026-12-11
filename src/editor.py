import os
import math
import tempfile
import numpy as np

from PIL import Image, ImageDraw, ImageFont, ImageOps

from moviepy.editor import (
    VideoFileClip,
    AudioFileClip,
    VideoClip,
    CompositeAudioClip,
    concatenate_audioclips,
)

W = 1080
H = 1920
FPS = 30

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def get_font(size):
    return ImageFont.truetype(FONT, size)


def is_black(frame):
    arr = np.asarray(frame)[::16, ::16]
    return np.percentile(arr, 95) < 22


def portrait(frame, zoom=1.0):
    image = Image.fromarray(
        np.asarray(frame, dtype=np.uint8)
    ).convert("RGB")

    width = int(W * zoom)
    height = int(H * zoom)

    image = ImageOps.fit(
        image,
        (width, height),
        method=Image.Resampling.LANCZOS
    )

    x = (width - W) // 2
    y = (height - H) // 2

    return image.crop((x, y, x + W, y + H))


def caption(text):
    image = Image.new("RGBA", (960, 280))
    draw = ImageDraw.Draw(image)

    words = text.upper().split()

    for size in range(90, 19, -2):
        font = get_font(size)
        widths = [
            draw.textlength(word, font=font)
            for word in words
        ]

        total = sum(widths) + 18 * max(0, len(words) - 1)

        if total <= 880:
            break

    x = (960 - total) / 2

    draw.rounded_rectangle(
        (15, 35, 945, 240),
        radius=35,
        fill=(0, 0, 0, 185)
    )

    for i, word in enumerate(words):
        color = (
            "#FFDD00"
            if i == len(words) - 1
            else "white"
        )

        draw.text(
            (x, 85),
            word,
            font=font,
            fill=color,
            stroke_width=3,
            stroke_fill="black"
        )

        x += widths[i] + 18

    return image


def fallback_background(keyword):
    image = Image.new("RGB", (W, H))
    draw = ImageDraw.Draw(image)

    for y in range(H):
        ratio = y / H

        draw.line(
            (0, y, W, y),
            fill=(
                int(20 + 60 * ratio),
                int(35 + 50 * ratio),
                int(90 + 90 * ratio)
            )
        )

    for radius in range(100, 450, 60):
        draw.ellipse(
            (
                540 - radius,
                800 - radius,
                540 + radius,
                800 + radius
            ),
            outline="#67E8F9",
            width=5
        )

    text = keyword.upper()[:60]

    for size in range(65, 15, -2):
        font = get_font(size)

        if draw.textlength(text, font=font) < 950:
            break

    draw.text(
        (540, 300),
        text,
        font=font,
        fill="white",
        anchor="mm"
    )

    return image


def ending_screen():
    image = Image.new("RGBA", (920, 850))
    draw = ImageDraw.Draw(image)

    draw.rounded_rectangle(
        (5, 5, 915, 845),
        radius=55,
        fill=(12, 18, 40, 240),
        outline="#FFDD00",
        width=6
    )

    def center(text, y, size, color):
        draw.text(
            (460, y),
            text,
            font=get_font(size),
            fill=color,
            anchor="mm"
        )

    center("ENJOYED THE VIDEO?", 100, 52, "white")
    center("LIKE", 270, 105, "#FFDD00")

    draw.rounded_rectangle(
        (90, 390, 830, 560),
        radius=45,
        fill="#E62129"
    )

    center("SUBSCRIBE", 475, 76, "white")
    center("FOLLOW FOR MORE", 710, 58, "#FFDD00")

    return image


class VideoEditor:

    def __init__(self, workdir=None):
        self.workdir = workdir or tempfile.mkdtemp()

    def compose_scenes(
        self,
        scenes,
        audio_path,
        output_path,
        audio_duration,
        music_path=None
    ):

        if not scenes:
            raise RuntimeError("No scenes available")

        resources = []
        prepared = []

        try:
            for scene in scenes:

                keyword = scene.get(
                    "visual_keyword", ""
                ) or "Amazing Facts"

                background = fallback_background(keyword)
                video = None
                loaded = False

                candidates = []

                for key in (
                    "media_path",
                    "visual_path",
                    "path",
                    "image_path",
                    "video_path",
                    "fallback_path"
                ):
                    value = scene.get(key)

                    if isinstance(value, str):
                        candidates.append(value)

                for key in (
                    "video_paths",
                    "image_paths",
                    "media_paths"
                ):
                    value = scene.get(key)

                    if isinstance(value, list):
                        candidates.extend(value)

                for path in candidates:

                    if not isinstance(path, str):
                        continue

                    if not os.path.isfile(path):
                        continue

                    try:
                        if path.lower().endswith(
                            (".mp4", ".webm", ".mov", ".mkv")
                        ):

                            clip = VideoFileClip(
                                path,
                                audio=False
                            )

                            resources.append(clip)

                            if clip.duration <= 0:
                                continue

                            frame = portrait(
                                clip.get_frame(
                                    clip.duration / 2
                                )
                            )

                            if not is_black(frame):
                                video = clip
                                background = frame
                                loaded = True
                                break

                        else:
                            with Image.open(path) as img:
                                frame = ImageOps.fit(
                                    img.convert("RGB"),
                                    (W, H)
                                )

                            if not is_black(frame):
                                background = frame
                                loaded = True
                                break

                    except Exception as error:
                        print("Media skipped:", error)

                if not loaded and scene.get("type") != "cta":
                    scene["is_fallback"] = True
                    raise RuntimeError("Unusable content visual: " + keyword)

                words = scene["narration"].split()

                phrases = [
                    " ".join(words[i:i + 3])
                    for i in range(0, len(words), 3)
                ]

                captions = [
                    caption(text)
                    for text in phrases
                ]

                prepared.append({
                    "start": float(scene["start"]),
                    "end": float(scene["end"]),
                    "type": scene.get("type", "content"),
                    "background": background,
                    "video": video,
                    "captions": captions
                })

            ending = ending_screen()

            def make_frame(t):

                current = prepared[-1]

                for scene in prepared:
                    if scene["start"] <= t < scene["end"]:
                        current = scene
                        break

                duration = max(
                    0.1,
                    current["end"] - current["start"]
                )

                local = max(0, t - current["start"])

                progress = min(
                    1.0,
                    local / duration
                )

                background = current["background"]

                if current["video"] is not None:

                    try:
                        video = current["video"]

                        position = local % max(
                            0.01,
                            video.duration - 0.05
                        )

                        frame = portrait(
                            video.get_frame(position)
                        )

                        if not is_black(frame):
                            background = frame

                    except Exception:
                        pass

                else:
                    background = portrait(
                        background,
                        1 + 0.08 * progress
                    )

                canvas = background.convert("RGBA")

                captions = current["captions"]

                if captions:

                    index = min(
                        len(captions) - 1,
                        int(progress * len(captions))
                    )

                    overlay = captions[index]

                    canvas.alpha_composite(
                        overlay,
                        (60, 1250)
                    )

                if current["type"] == "cta":
                    canvas.alpha_composite(
                        ending,
                        (80, 300)
                    )

                return np.array(
                    canvas.convert("RGB")
                )

            voice = AudioFileClip(audio_path)
            resources.append(voice)

            tracks = [voice]

            if music_path and os.path.isfile(music_path):

                try:
                    music = AudioFileClip(music_path)
                    resources.append(music)

                    if music.duration > 0:

                        if music.duration < audio_duration:
                            count = math.ceil(
                                audio_duration / music.duration
                            )

                            music = concatenate_audioclips(
                                [music] * count
                            )

                        music = music.subclip(
                            0,
                            audio_duration
                        ).volumex(0.06)

                        tracks.append(music)

                except Exception as error:
                    print("Music skipped:", error)

            audio = CompositeAudioClip(
                tracks
            ).set_duration(audio_duration)

            resources.append(audio)

            final = VideoClip(
                make_frame=make_frame,
                duration=audio_duration
            ).set_audio(audio)

            resources.append(final)

            print("Rendering synchronized video...")

            final.write_videofile(
                output_path,
                fps=FPS,
                codec="libx264",
                audio_codec="aac",
                preset="ultrafast",
                bitrate="4000k",
                threads=2
            )

            if not os.path.isfile(output_path):
                raise RuntimeError("Output video missing")

            if os.path.getsize(output_path) < 10240:
                raise RuntimeError("Invalid output video")

            check = VideoFileClip(
                output_path,
                audio=False
            )

            resources.append(check)

            dark_frames = 0

            for t in np.linspace(
                0,
                max(0, check.duration - 0.1),
                12
            ):
                if is_black(check.get_frame(float(t))):
                    dark_frames += 1

            if dark_frames >= 6:
                raise RuntimeError("Black frame quality check failed")

            print("VIDEO GENERATED SUCCESSFULLY")

            return output_path

        finally:
            for resource in reversed(resources):
                try:
                    resource.close()
                except Exception:
                    pass


# END OF EDITOR FILE
