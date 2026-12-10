import re
import os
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
IMAGE_DURATION = 3.0
CAPTION_Y = TARGET_H - 600

FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _split_phrases(text):
    words = text.strip().split()

    return [
        " ".join(words[i:i + 6])
        for i in range(0, len(words), 6)
    ]


def _estimate_timings(phrases, total_duration):

    if not phrases:
        return []

    counts = [len(p.split()) for p in phrases]
    total_words = sum(counts)

    return [
        (p, wc / total_words * total_duration)
        for p, wc in zip(phrases, counts)
    ]


def _crop_to_portrait(clip):

    w, h = clip.size

    target_ratio = TARGET_W / TARGET_H
    current_ratio = w / h

    if current_ratio > target_ratio:

        new_w = int(h * target_ratio)

        clip = clip.crop(
            x_center=w / 2,
            width=new_w
        )

    elif current_ratio < target_ratio:

        new_h = int(w / target_ratio)

        clip = clip.crop(
            y_center=h / 2,
            height=new_h
        )

    return clip.resize((TARGET_W, TARGET_H))


def _interleave(video_clips, image_clips):

    result = []

    for i in range(max(len(video_clips), len(image_clips))):

        if i < len(video_clips):
            result.append(video_clips[i])

        if i < len(image_clips):
            result.append(image_clips[i])

    return result


def _make_caption(text, start, dur):

    width = TARGET_W - 120
    height = 350

    image = Image.new(
        "RGBA",
        (width, height),
        (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(image)

    font = ImageFont.truetype(
        FONT_PATH,
        65
    )

    words = text.split()
    lines = []
    current_line = ""

    for word in words:

        test_line = (
            current_line + " " + word
        ).strip()

        box = draw.textbbox(
            (0, 0),
            test_line,
            font=font
        )

        if box[2] - box[0] > width - 80:

            if current_line:
                lines.append(current_line)

            current_line = word

        else:
            current_line = test_line

    if current_line:
        lines.append(current_line)

    caption_text = "\n".join(lines)

    box = draw.multiline_textbbox(
        (0, 0),
        caption_text,
        font=font,
        spacing=12,
        align="center"
    )

    text_width = box[2] - box[0]
    text_height = box[3] - box[1]

    x = (width - text_width) / 2
    y = (height - text_height) / 2

    draw.rounded_rectangle(
        (
            max(0, x - 25),
            max(0, y - 20),
            min(width - 1, x + text_width + 25),
            min(height - 1, y + text_height + 30)
        ),
        radius=25,
        fill=(0, 0, 0, 190)
    )

    draw.multiline_text(
        (x - box[0], y - box[1]),
        caption_text,
        font=font,
        fill="white",
        stroke_width=2,
        stroke_fill="black",
        spacing=12,
        align="center"
    )

    return (
        ImageClip(np.array(image), transparent=True)
        .set_position(("center", CAPTION_Y))
        .set_start(start)
        .set_duration(dur)
    )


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

        image_paths = image_paths or []
        video_clips = []
        image_clips = []

        print("Loading video clips...")

        for path in video_paths:

            try:

                clip = VideoFileClip(
                    path,
                    audio=False
                )

                clip = _crop_to_portrait(clip)

                clip = clip.subclip(
                    0,
                    min(clip.duration, 10)
                )

                video_clips.append(clip)

            except Exception as e:

                print(f"Video load failed: {e}")

        print("Loading images...")

        for path in image_paths:

            try:

                clip = ImageClip(path)
                clip = _crop_to_portrait(clip)
                clip = clip.set_duration(IMAGE_DURATION)

                image_clips.append(clip)

            except Exception as e:

                print(f"Image load failed: {e}")

        segments = _interleave(
            video_clips,
            image_clips
        )

        if not segments:

            raise RuntimeError(
                "No usable visual clips found"
            )

        total_raw = sum(
            c.duration for c in segments
        )

        if total_raw < audio_duration:

            factor = int(
                audio_duration / total_raw
            ) + 1

            segments = segments * factor

        trimmed = []
        accumulated = 0.0

        for clip in segments:

            needed = audio_duration - accumulated

            if needed <= 0:
                break

            if clip.duration > needed:

                trimmed.append(
                    clip.subclip(0, needed)
                )

                accumulated += needed

            else:

                trimmed.append(clip)
                accumulated += clip.duration

        print("Concatenating video...")

        final_video = concatenate_videoclips(
            trimmed,
            method="chain"
        )

        print("Mixing audio...")

        voiceover = AudioFileClip(audio_path)

        audio_tracks = [voiceover]

        if music_path and os.path.isfile(music_path):

            try:

                music = AudioFileClip(music_path)

                if music.duration < audio_duration:

                    count = int(
                        audio_duration / music.duration
                    ) + 1

                    music = concatenate_audioclips(
                        [music] * count
                    )

                music = music.subclip(
                    0,
                    audio_duration
                ).volumex(0.08)

                audio_tracks.append(music)

            except Exception as e:

                print(f"Music error: {e}")

        for path, timestamp in sfx_tracks or []:

            try:

                if os.path.isfile(path):

                    effect = AudioFileClip(path)

                    duration = min(
                        effect.duration,
                        5,
                        audio_duration - timestamp
                    )

                    if duration > 0:

                        effect = (
                            effect.subclip(0, duration)
                            .volumex(0.8)
                            .set_start(timestamp)
                        )

                        audio_tracks.append(effect)

            except Exception as e:

                print(f"SFX error: {e}")

        final_audio = CompositeAudioClip(
            audio_tracks
        ).set_duration(audio_duration)

        final_video = final_video.set_audio(
            final_audio
        )

        print("Generating Pillow captions...")

        phrases = _split_phrases(script)

        timings = _estimate_timings(
            phrases,
            audio_duration
        )

        captions = []
        current_time = 0.0

        for text, duration in timings:

            caption = _make_caption(
                text,
                current_time,
                duration
            )

            captions.append(caption)
            current_time += duration

        print("Compositing final video...")

        final = CompositeVideoClip(
            [final_video, *captions],
            size=(TARGET_W, TARGET_H)
        ).set_duration(audio_duration)

        print("Rendering final video...")

        final.write_videofile(
            output_path,
            codec="libx264",
            audio_codec="aac",
            fps=30,
            preset="ultrafast",
            threads=2,
            bitrate="3000k",
            logger="bar"
        )

        final.close()
        final_video.close()

        for clip in video_clips + image_clips + captions:

            try:
                clip.close()
            except Exception:
                pass

        for track in audio_tracks:

            try:
                track.close()
            except Exception:
                pass

        final_audio.close()

        print("Video generated successfully!")

        return output_path
