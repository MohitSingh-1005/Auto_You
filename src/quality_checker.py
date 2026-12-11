import os
import json
import tempfile
from datetime import datetime, timezone

import numpy as np
from PIL import Image
from moviepy.editor import VideoFileClip

from google import genai
from google.genai import types


class QualityChecker:

    def __init__(self):

        self.minimum_score = 9.0
        self.memory_path = "learning_memory.json"

        self.model = (
            os.environ.get("QUALITY_MODEL")
            or "gemini-3.5-flash-lite"
        )

        api_key = os.environ.get("GEMINI_API_KEY")

        self.client = (
            genai.Client(api_key=api_key)
            if api_key else None
        )

    def load_memory(self):

        if os.path.isfile(self.memory_path):

            try:
                with open(
                    self.memory_path,
                    encoding="utf-8"
                ) as file:

                    memory = json.load(file)

                if isinstance(memory, list):
                    return memory

            except Exception as error:
                print("Memory error:", error)

        return []

    def save_memory(self, result):

        memory = self.load_memory()

        memory.append({
            "date": datetime.now(timezone.utc).isoformat(),
            "score": result["score"],
            "approved": result["approved"],
            "issues": result["issues"],
            "improvements": result["improvements"],
            "bad_sources": result.get("bad_sources", [])
        })

        memory = memory[-50:]

        with open(
            self.memory_path,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                memory,
                file,
                indent=2,
                ensure_ascii=False
            )

        print("Learning memory updated")

    def get_learning(self):

        memory = self.load_memory()

        lessons = []

        for item in memory[-10:]:

            lessons.extend(
                item.get("improvements", [])
            )

        return list(dict.fromkeys(lessons))[-20:]

    def check(self, video_path, scenes=None):

        print("=" * 50)
        print("AutoYou AI Quality Checker")
        print("=" * 50)

        issues = []
        improvements = []
        frames = []
        technical_pass = True
        ai_verified = False
        score = 0.0
        bad_scenes = []

        with VideoFileClip(video_path) as video:

            duration = float(video.duration)

            if duration < 15 or duration > 60:

                technical_pass = False
                issues.append("Unsuitable video duration")
                improvements.append(
                    "Keep videos between 15 and 60 seconds"
                )

            if tuple(video.size) != (1080, 1920):

                technical_pass = False
                issues.append("Incorrect video resolution")
                improvements.append(
                    "Use 1080x1920 portrait resolution"
                )

            if video.audio is None:

                technical_pass = False
                issues.append("Audio track missing")

            dark_frames = 0

            timestamps = np.linspace(
                0,
                max(0, duration - 0.15),
                12
            )

            for timestamp in timestamps:

                frame = video.get_frame(
                    float(timestamp)
                )

                sample = frame[::16, ::16]

                if np.percentile(sample, 95) < 22:
                    dark_frames += 1

                image = Image.fromarray(frame)

                image.thumbnail((540, 960))

                frames.append(
                    (float(timestamp), image)
                )

            if dark_frames > 1:

                technical_pass = False

                issues.append(
                    f"Detected {dark_frames} dark samples"
                )

                improvements.append(
                    "Replace dark or unusable visuals"
                )

            print("Duration:", duration)
            print("Resolution:", video.size)
            print("Dark samples:", dark_frames)

        scenes = scenes or []

        content_scenes = [
            scene for scene in scenes
            if scene.get("type") != "cta"
        ]

        fallback_count = sum(
            bool(scene.get("is_fallback"))
            for scene in content_scenes
        )

        if content_scenes:

            ratio = fallback_count / len(content_scenes)

            if ratio > 0.20:

                technical_pass = False

                issues.append(
                    "Too many fallback graphics"
                )

                improvements.append(
                    "Select topics with available real visuals"
                )

        if any(
            scene.get("review_required")
            for scene in scenes
        ):

            technical_pass = False

            issues.append(
                "Media requires manual license review"
            )

        if self.client:

            try:

                scene_data = [
                    {
                        "scene_id": index + 1,
                        "narration": scene.get("narration"),
                        "start": scene.get("start"),
                        "end": scene.get("end"),
                        "visual_keyword": scene.get(
                            "visual_keyword"
                        )
                    }
                    for index, scene in enumerate(scenes)
                ]

                prompt = f"""
You are a strict YouTube Shorts quality reviewer.

Review the supplied video frames and scene data.

SCENES:
{json.dumps(scene_data, ensure_ascii=False)}

PREVIOUS LESSONS:
{json.dumps(self.get_learning())}

Evaluate:
- Visual relevance to narration
- Caption readability
- Visual variety
- Professional appearance
- Cropped or inappropriate visuals
- Repetitive graphics
- Like, Subscribe and Follow ending

Do not claim to have heard the audio.
Only evaluate what the supplied frames
and scene data support.

Give a strict score from 0 to 10. Identify every scene with mismatched, cropped beyond recognition, or unusable visuals by its 1-based scene_id. Return bad_scenes even if score is high. Use an empty list only when no such defects exist.

Return only JSON:

{{
    "score": 0,
    "bad_scenes": [],
    "issues": [],
    "improvements": []
}}
"""

                parts = [prompt]

                with tempfile.TemporaryDirectory() as folder:

                    for index, (timestamp, image) in enumerate(frames):

                        path = os.path.join(
                            folder,
                            f"frame_{index}.jpg"
                        )

                        image.convert("RGB").save(
                            path,
                            quality=85
                        )

                        with open(path, "rb") as file:

                            parts.append(
                                f"Timestamp: {timestamp:.2f}s"
                            )

                            parts.append(
                                types.Part.from_bytes(
                                    data=file.read(),
                                    mime_type="image/jpeg"
                                )
                            )

                    response = self.client.models.generate_content(
                        model=self.model,
                        contents=parts,
                        config={
                            "response_mime_type": "application/json"
                        }
                    )

                review = json.loads(response.text)

                score = float(review["score"])

                if not 0 <= score <= 10:
                    raise ValueError("Invalid AI score")

                for key, target in (
                    ("issues", issues),
                    ("improvements", improvements)
                ):

                    values = review.get(key, [])

                    if isinstance(values, list):
                        target.extend(
                            str(value) for value in values
                        )

                bad_scenes = review["bad_scenes"]
                if not isinstance(bad_scenes, list) or any(type(i) is not int or not 1 <= i <= len(scenes) for i in bad_scenes):
                    raise ValueError("Invalid bad_scenes")
                ai_verified = True

            except Exception as error:

                issues.append(
                    f"AI review unavailable: {error}"
                )

        else:

            issues.append("Gemini API key missing")

        approved = (
            technical_pass
            and ai_verified
            and score >= self.minimum_score
            and not bad_scenes
        )

        result = {
            "score": score,
            "bad_scenes": bad_scenes,
            "bad_sources": [scenes[i-1].get("source") for i in bad_scenes if type(i) is int and 1 <= i <= len(scenes) and scenes[i-1].get("source")],
            "approved": approved,
            "technical_pass": technical_pass,
            "ai_verified": ai_verified,
            "issues": issues,
            "improvements": improvements
        }

        self.save_memory(result)

        print("=" * 50)
        print(f"Quality score: {score}/10")
        print("Approved:", approved)
        print("Issues:", issues)
        print("Improvements:", improvements)
        print("=" * 50)

        return result


# END OF QUALITY CHECKER FILE
