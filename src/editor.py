import os
import math
import tempfile
import subprocess
import numpy as np

from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    from moviepy.editor import VideoFileClip, AudioFileClip, VideoClip, CompositeAudioClip, concatenate_audioclips
except ImportError:
    from moviepy import VideoFileClip, AudioFileClip, VideoClip, CompositeAudioClip, concatenate_audioclips

from bisect import bisect_right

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
    array = np.asarray(frame)[::16, ::16]
    return np.percentile(array, 95) < 22


def make_caption(text):
    image = Image.new(
        "RGBA",
        (960, 280),
        (0, 0, 0, 0)
    )
