import os
import math
import tempfile
import numpy as np

from PIL import Image, ImageDraw, ImageFont

from moviepy.editor import (
    VideoFileClip,
    AudioFileClip,
    CompositeVideoClip,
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
        " ".join(words[i:i + 4])
        for i in range(0, len(words), 4)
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
        (TARGET_W, TARGET_H)
    )


def is_usable_video(clip):

    try:

        times = [
            clip.duration * 0.15,
            clip.duration * 0.45,
            clip.duration * 0.75
        ]

        brightness = []

        for t in times:

            frame = clip.get_frame(t)

            brightness.append(
                float(np.mean(frame))
            )

        return max(brightness) > 18

    except Exception:

        return False


def zoom_image(clip, duration):

    clip = clip.set_duration(duration)

    def transform(get_frame, t):

        frame = get_frame(t)

        image = Image.fromarray(frame)

        scale = 1 + 0.10 * (
            t / max(duration, 0.1)
        )

        new_w = int(TARGET_W * scale)
        new_h = int(TARGET_H * scale)

        image = image.resize(
            (new_w, new_h),
            Image.LANCZOS
        )

        left = (new_w - TARGET_W) // 2
        top = (new_h - TARGET_H) // 2

        image = image.crop(
            (
                left,
                top,
                left + TARGET_W,
                top + TARGET_H
            )
        )

        return np.array(image)

    return clip.fl(transform)


def make_caption(text, start, duration):

    width = 940
    height = 300

    image = Image.new(
        "RGBA",
        (width, height),
        (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(image)

    words = text.upper().split()

    font_size = 76

    while font_size >= 24:

        font = get_font(font_size)

        total_width = sum(
            draw.textlength(w, font=font)
            for w in words
        )

        total_width += max(
            0, len(words) - 1
        ) * 20

        if total_width <= width - 80:
            break

        font_size -= 4

    x = (width - total_width) / 2
    y = 105

    draw.rounded_rectangle(
        (
            max(0, x - 25),
            y - 25,
            min(width - 1, x + total_width + 25),
            y + font_size + 35
        ),
        radius=28,
        fill=(0, 0, 0, 180)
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

        x += (
            draw.textlength(word, font=font)
            + 20
        )

    caption = ImageClip(
        np.array(image),
        transparent=True
    ).set_duration(duration)

    def pop_scale(t):

        if t < 0.15:

            return (
                0.85 + 0.15 * (t / 0.15)
            )

        return 1.0

    caption = caption.resize(pop_scale)

    caption = caption.set_position(
        ("center", 1180)
    )

    return caption.set_start(start)


def make_ending_screen(start, duration):

    image = Image.new(
        "RGBA",
        (TARGET_W, TARGET_H),
        (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(image)

    draw.rounded_rectangle(
        (80, 320, 1000, 1120),
        radius=65,
        fill=(12, 16, 28, 225),
        outline=YELLOW,
        width=5
    )

    def center_text(text, y, size, color):

        font = get_font(size)

        box = draw.textbbox(
            (0, 0),
            text,
            font=font
        )

        text_width = box[2] - box[0]

        x = (
            TARGET_W - text_width
        ) / 2

        draw.text(
            (x, y),
            text,
            font=font,
            fill=color,
            stroke_width=2,
            stroke_fill="black"
        )

    center_text(
        "ENJOYED THE VIDEO?",
        390,
        58,
        WHITE
    )

    center_text(
        "LIKE",
        520,
        100,
        YELLOW
    )

    draw.rounded_rectangle(
        (180, 680, 900, 840),
        radius=45,
        fill=RED
    )

    center_text(
        "SUBSCRIBE",
        715,
        76,
        WHITE
    )

    center_text(
        "FOLLOW FOR MORE",
        930,
        55,
        YELLOW
    )

    return (
        ImageClip(
            np.array(image),
            transparent=True
        )
        .set_duration(duration)
        .set_start(start)
    )


class VideoEditor:

    def __init__(self, workdir=None):

        self.workdir = (
            workdir
            or tempfile.mkdtemp(
                prefix="shorts_edit_"
            )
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

        image_paths = image_paths or []
        resources = []
        video_clips = []
        image_clips = []

        try:

            print("Loading video clips...")

            for path in video_paths:

                try:

                    source = VideoFileClip(
                        path,
                        audio=False
                    )

                    resources.append(source)

                    if not is_usable_video(source):

                        print(
                            "Skipping dark or invalid clip:",
                            path
                        )

                        continue

                    duration = min(
                        source.duration,
                        SCENE_DURATION
                    )

                    clip = source.subclip(
                        0, duration
                    )

                    clip = crop_to_portrait(
                        clip
                    )

                    video_clips.append(clip)

                except Exception as e:

                    print(
                        f"Video loading error: {e}"
                    )

            print("Loading images...")

            for path in image_paths:

                try:

                    source = ImageClip(path)

                    resources.append(source)

                    if np.mean(
                        source.get_frame(0)
                    ) < 12:

                        continue

                    clip = crop_to_portrait(
                        source
                    )

                    clip = zoom_image(
                        clip,
                        SCENE_DURATION
                    )

                    image_clips.append(clip)

                except Exception as e:

                    print(
                        f"Image loading error: {e}"
                    )

            segments = []

            for i in range(
                max(
                    len(video_clips),
                    len(image_clips)
                )
            ):

                if i < len(image_clips):

                    segments.append(
                        image_clips[i]
                    )

                if i < len(video_clips):

                    segments.append(
                        video_clips[i]
                    )

            if not segments:

                raise RuntimeError(
                    "No usable visual media found"
                )

            total = sum(
                clip.duration
                for clip in segments
            )

            if total <= 0:

                raise RuntimeError(
                    "Invalid visual duration"
                )

            repeat = math.ceil(
                audio_duration / total
            )

            segments = segments * repeat

            selected = []
            remaining = audio_duration

            for clip in segments:

                if remaining <= 0:
                    break

                duration = min(
                    clip.duration,
                    remaining
                )

                selected.append(
                    clip.subclip(0, duration)
                )

                remaining -= duration

            print("Combining visual scenes...")

            final_video = concatenate_videoclips(
                selected,
                method="chain"
            )

            resources.append(final_video)

            print("Preparing voiceover...")

            voiceover = AudioFileClip(
                audio_path
            )

            resources.append(voiceover)

            audio_tracks = [voiceover]

            if music_path and os.path.isfile(
                music_path
            ):

                try:

                    music = AudioFileClip(
                        music_path
                    )

                    resources.append(music)

                    if music.duration < audio_duration:

                        repeat = math.ceil(
                            audio_duration
                            / music.duration
                        )

                        music = concatenate_audioclips(
                            [music] * repeat
                        )

                    music = music.subclip(
                        0, audio_duration
                    ).volumex(0.06)

                    audio_tracks.append(music)

                except Exception as e:

                    print(
                        f"Music error: {e}"
                    )

            for path, timestamp in sfx_tracks or []:

                try:

                    if not os.path.isfile(path):
                        continue

                    if timestamp >= audio_duration:
                        continue

                    effect = AudioFileClip(path)

                    resources.append(effect)

                    duration = min(
                        effect.duration,
                        3,
                        audio_duration - timestamp
                    )

                    if duration <= 0:
                        continue

                    effect = (
                        effect.subclip(0, duration)
                        .volumex(0.35)
                        .set_start(timestamp)
                    )

                    audio_tracks.append(effect)

                except Exception as e:

                    print(
                        f"Sound effect error: {e}"
                    )

            final_audio = CompositeAudioClip(
                audio_tracks
            ).set_duration(audio_duration)

            resources.append(final_audio)

            final_video = final_video.set_audio(
                final_audio
            )

            print("Creating animated captions...")

            phrases = split_phrases(script)

            timings = estimate_timings(
                phrases,
                audio_duration
            )

            captions = []
            current_time = 0

            for text, duration in timings:

                caption = make_caption(
                    text,
                    current_time,
                    duration
                )

                captions.append(caption)

                current_time += duration

            resources.extend(captions)

            print("Adding ending screen...")

            ending_duration = min(
                5.0,
                audio_duration
            )

            ending = make_ending_screen(
                audio_duration - ending_duration,
                ending_duration
            )

            resources.append(ending)

            print("Compositing final video...")

            final = CompositeVideoClip(
                [
                    final_video,
                    *captions,
                    ending
                ],
                size=(
                    TARGET_W,
                    TARGET_H
                )
            ).set_duration(audio_duration)

            resources.append(final)

            print("Rendering professional Short...")

            final.write_videofile(
                output_path,
                codec="libx264",
                audio_codec="aac",
                fps=FPS,
                preset="ultrafast",
                threads=2,
                bitrate="4000k",
                logger="bar"
            )

            print(
                "Professional video generated successfully!"
            )

            return output_path

        finally:

            for resource in reversed(resources):

                try:

                    resource.close()

                except Exception:

                    pass
