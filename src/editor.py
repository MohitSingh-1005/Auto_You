import os
import math
import tempfile
import subprocess
import numpy as np

from PIL import Image, ImageDraw, ImageFont, ImageOps

from moviepy.editor import (
    VideoFileClip,
    AudioFileClip,
    VideoClip,
    CompositeAudioClip,
    concatenate_audioclips,
)

TARGET_W = 1080
TARGET_H = 1920
FPS = 30
SCENE_DURATION = 3.0

FONT_PATH = (
    "/usr/share/fonts/truetype/dejavu/"
    "DejaVuSans-Bold.ttf"
)

WHITE = (255, 255, 255, 255)
YELLOW = (255, 220, 0, 255)
RED = (235, 35, 45, 255)


def get_font(size):
    return ImageFont.truetype(FONT_PATH, size)


def split_phrases(text):
    words = text.strip().split()
    return [
        " ".join(words[i:i + 3])
        for i in range(0, len(words), 3)
    ]


def estimate_timings(phrases, duration):
    total = sum(len(p.split()) for p in phrases)

    if not total:
        return []

    result = []
    start = 0.0

    for phrase in phrases:
        length = len(phrase.split()) / total * duration
        result.append((start, start + length, phrase))
        start += length

    return result


def portrait_frame(frame, zoom=1.0):
    image = Image.fromarray(
        np.asarray(frame, dtype=np.uint8)
    ).convert("RGB")

    width = int(TARGET_W * zoom)
    height = int(TARGET_H * zoom)

    image = ImageOps.fit(
        image,
        (width, height),
        method=Image.Resampling.LANCZOS
    )

    left = (width - TARGET_W) // 2
    top = (height - TARGET_H) // 2

    return image.crop((
        left,
        top,
        left + TARGET_W,
        top + TARGET_H
    ))


def is_black(frame):
    array = np.asarray(frame)
    return np.percentile(array, 95) < 22


def make_caption(text):
    image = Image.new(
        "RGBA",
        (960, 280),
        (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(image)
    words = text.upper().split()

    for size in range(90, 23, -3):
        font = get_font(size)

        widths = [
            draw.textlength(word, font=font)
            for word in words
        ]

        total_width = sum(widths)
        total_width += 20 * max(0, len(words) - 1)

        if total_width <= 880:
            break

    x = (960 - total_width) / 2
    y = 85

    draw.rounded_rectangle(
        (20, 45, 940, 235),
        radius=35,
        fill=(0, 0, 0, 190)
    )

    for index, word in enumerate(words):
        color = (
            YELLOW
            if index == len(words) - 1
            else WHITE
        )

        draw.text(
            (x, y),
            word,
            font=font,
            fill=color,
            stroke_width=3,
            stroke_fill="black"
        )

        x += widths[index] + 20

    return image


def make_ending():
    image = Image.new(
        "RGBA",
        (920, 750),
        (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(image)

    draw.rounded_rectangle(
        (5, 5, 915, 745),
        radius=50,
        fill=(12, 16, 28, 235),
        outline=YELLOW,
        width=5
    )

    def center(text, y, size, color):
        font = get_font(size)

        width = draw.textlength(
            text,
            font=font
        )

        draw.text(
            ((920 - width) / 2, y),
            text,
            font=font,
            fill=color
        )

    center("ENJOYED THE VIDEO?", 65, 54, WHITE)
    center("LIKE", 180, 100, YELLOW)

    draw.rounded_rectangle(
        (100, 330, 820, 490),
        radius=35,
        fill=RED
    )

    center("SUBSCRIBE", 365, 75, WHITE)
    center("FOLLOW FOR MORE", 580, 58, YELLOW)

    return image


class VideoEditor:

    def __init__(self, workdir=None):
        self.workdir = workdir or tempfile.mkdtemp(
            prefix="shorts_edit_"
        )

    def compose(
        self,
        video_paths,
        audio_path,
        script,
        output_path,
        audio_duration,
        image_paths=None,
        music_path=None,
        sfx_tracks=None
    ):

        resources = []
        visuals = []

        try:
            print("Loading and checking visuals...")

            for path in image_paths or []:
                try:
                    with Image.open(path) as source:
                        image = source.convert("RGB")
                        image = ImageOps.fit(
                            image,
                            (TARGET_W, TARGET_H)
                        )

                    if not is_black(image):
                        visuals.append({
                            "type": "image",
                            "source": image
                        })

                except Exception as e:
                    print(f"Image skipped: {e}")

            for path in video_paths:
                try:
                    clip = VideoFileClip(
                        path,
                        audio=False
                    )

                    resources.append(clip)

                    if clip.duration < 0.5:
                        continue

                    frame = clip.get_frame(
                        clip.duration / 2
                    )

                    if is_black(frame):
                        continue

                    visuals.append({
                        "type": "video",
                        "source": clip
                    })

                except Exception as e:
                    print(f"Video skipped: {e}")

            if not visuals:
                raise RuntimeError(
                    "No usable visual media found"
                )

            print(f"Usable visuals: {len(visuals)}")

            phrases = split_phrases(script)

            timings = estimate_timings(
                phrases,
                audio_duration
            )

            captions = [
                (start, end, make_caption(text))
                for start, end, text in timings
            ]

            ending = make_ending()

            ending_start = max(
                0,
                audio_duration - 5
            )

            fallback = None

            for item in visuals:
                if item["type"] == "image":
                    fallback = item["source"]
                    break

            if fallback is None:
                for item in visuals:
                    if item["type"] == "video":
                        clip = item["source"]

                        frame = clip.get_frame(
                            clip.duration / 2
                        )

                        candidate = portrait_frame(frame)

                        if not is_black(candidate):
                            fallback = candidate
                            break

            if fallback is None:
                raise RuntimeError(
                    "No usable fallback frame"
                )

            def make_frame(t):
                scene_index = int(
                    t / SCENE_DURATION
                ) % len(visuals)

                local_time = t % SCENE_DURATION
                item = visuals[scene_index]

                try:
                    if item["type"] == "image":
                        frame = np.array(
                            item["source"]
                        )

                        zoom = 1.0 + (
                            0.10 * local_time
                            / SCENE_DURATION
                        )

                        background = portrait_frame(
                            frame,
                            zoom
                        )

                    else:
                        clip = item["source"]

                        start = max(
                            0,
                            (clip.duration - 3) / 2
                        )

                        position = min(
                            start + local_time,
                            clip.duration - 0.05
                        )

                        frame = clip.get_frame(
                            max(0, position)
                        )

                        background = portrait_frame(
                            frame
                        )

                    if is_black(background):
                        background = fallback.copy()

                except Exception:
                    background = fallback.copy()

                canvas = background.convert("RGBA")

                for start, end, caption in captions:
                    if start <= t < end:

                        elapsed = t - start

                        scale = min(
                            1.0,
                            0.88 + elapsed * 0.8
                        )

                        width = int(
                            caption.width * scale
                        )

                        height = int(
                            caption.height * scale
                        )

                        overlay = caption.resize(
                            (width, height),
                            Image.Resampling.LANCZOS
                        )

                        x = (TARGET_W - width) // 2

                        canvas.alpha_composite(
                            overlay,
                            (x, 1180)
                        )

                        break

                if t >= ending_start:
                    canvas.alpha_composite(
                        ending,
                        (80, 320)
                    )

                return np.array(
                    canvas.convert("RGB")
                )

            print("Preparing audio...")

            voiceover = AudioFileClip(audio_path)
            resources.append(voiceover)

            tracks = [voiceover]

            if music_path and os.path.isfile(
                music_path
            ):
                try:
                    music = AudioFileClip(music_path)
                    resources.append(music)

                    if music.duration > 0:

                        if music.duration < audio_duration:
                            count = math.ceil(
                                audio_duration
                                / music.duration
                            )

                            music = concatenate_audioclips(
                                [music] * count
                            )

                        music = music.subclip(
                            0,
                            audio_duration
                        ).volumex(0.06)

                        tracks.append(music)

                except Exception as e:
                    print(f"Music skipped: {e}")

            for path, timestamp in sfx_tracks or []:
                try:
                    if not os.path.isfile(path):
                        continue

                    if timestamp >= audio_duration:
                        continue

                    effect = AudioFileClip(path)
                    resources.append(effect)

                    length = min(
                        effect.duration,
                        3,
                        audio_duration - timestamp
                    )

                    if length > 0:
                        tracks.append(
                            effect.subclip(0, length)
                            .volumex(0.35)
                            .set_start(timestamp)
                        )

                except Exception as e:
                    print(f"SFX skipped: {e}")

            audio = CompositeAudioClip(
                tracks
            ).set_duration(audio_duration)

            resources.append(audio)

            print("Rendering final video...")

            final = VideoClip(
                make_frame=make_frame,
                duration=audio_duration
            ).set_audio(audio)

            resources.append(final)

            final.write_videofile(
                output_path,
                fps=FPS,
                codec="libx264",
                audio_codec="aac",
                preset="ultrafast",
                bitrate="4000k",
                threads=2,
                logger="bar"
            )

            if not os.path.isfile(output_path):
                raise RuntimeError(
                    "Final video missing"
                )

            if os.path.getsize(output_path) < 10240:
                raise RuntimeError(
                    "Final video is too small"
                )

            print("Checking rendered video...")

            check = VideoFileClip(
                output_path,
                audio=False
            )

            try:
                samples = np.linspace(
                    0,
                    max(0, check.duration - 0.1),
                    12
                )

                dark_frames = 0

                for t in samples:
                    frame = check.get_frame(float(t))

                    if is_black(frame[:1000]):
                        dark_frames += 1

                if dark_frames >= 6:
                    raise RuntimeError(
                        "Too many dark frames detected"
                    )

            finally:
                check.close()

            print("Video quality check completed")
            print("VIDEO GENERATED SUCCESSFULLY")

            return output_path

        finally:
            for resource in reversed(resources):
                try:
                    resource.close()
                except Exception:
                    pass
