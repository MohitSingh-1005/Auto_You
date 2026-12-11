import os
import math
import subprocess
import tempfile
import numpy as np

from PIL import Image, ImageDraw, ImageFont

from moviepy.editor import (
    VideoFileClip,
    AudioFileClip,
    VideoClip,
    concatenate_videoclips,
    CompositeAudioClip,
    ImageClip,
    concatenate_audioclips,
)

if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.LANCZOS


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

    return ImageFont.truetype(
        FONT_PATH,
        size
    )


def split_phrases(text):

    words = text.strip().split()

    return [
        " ".join(words[i:i + 3])
        for i in range(0, len(words), 3)
    ]


def estimate_timings(phrases, duration):

    if not phrases:
        return []

    counts = [
        len(p.split())
        for p in phrases
    ]

    total = sum(counts)

    return [
        (phrase, count / total * duration)
        for phrase, count in zip(
            phrases, counts
        )
    ]


def crop_to_portrait(clip):

    w, h = clip.size

    ratio = TARGET_W / TARGET_H

    if w / h > ratio:

        clip = clip.crop(
            x_center=w / 2,
            width=int(h * ratio)
        )

    else:

        clip = clip.crop(
            y_center=h / 2,
            height=int(w / ratio)
        )

    return clip.resize(
