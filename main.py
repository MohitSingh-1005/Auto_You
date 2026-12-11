import os
import sys
import json
import shutil
import tempfile
import traceback

from src.audio import AudioGenerator
from src.downloader import VideoDownloader
from src.editor import VideoEditor
from src.sound_designer import SoundDesigner
from src.script_generator import ScriptGenerator
from src.quality_checker import QualityChecker


MAX_ATTEMPTS = 3
MINIMUM_SCORE = 9.0
OUTPUT_DIR = "output"


def save_json(path, data):

    with open(path, "w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            indent=2,
            ensure_ascii=False
        )


def generate_video(workdir, checker, attempt):

    print("=" * 50)
    print(f"AutoYou - Attempt {attempt}/{MAX_ATTEMPTS}")
    print("=" * 50)

    generator = ScriptGenerator()
    downloader = VideoDownloader()
    downloader.blocked_sources = {source for entry in checker.load_memory() for source in entry.get("bad_sources", []) if source}

    lessons = checker.get_learning()

    print("Previous lessons:", lessons)

    print("\n[1/7] Finding real visual media...")

    available_media = []
    selected_topic = None

    for topic, keywords in generator.get_topic_groups():

        print("Searching topic:", topic)

        topic_media = []

        for keyword in keywords:

            media = downloader.find_media(
                keyword,
                workdir
            )

            if not media:
                continue

            if media.get("is_fallback"):
                continue

            if media.get("review_required"):
                continue

            path = media.get("media_path")

            if not path or not os.path.isfile(path):
                continue

            media["visual_keyword"] = keyword

            topic_media.append(media)

            print("Accepted visual:", keyword)

            if len(topic_media) >= 6:
                break

        if len(topic_media) >= 3:

            available_media = topic_media
            selected_topic = topic
            break

    if len(available_media) < 3:
        raise RuntimeError(
            "Not enough real visuals available"
        )

    print("Selected topic:", selected_topic)

    print("\n[2/7] Generating AI script...")

    topic_instruction = selected_topic

    if lessons:

        feedback = "; ".join(
            str(lesson)[:300]
            for lesson in lessons[-5:]
        )

        topic_instruction += (
            "\nImprove this video using previous "
            "quality feedback: " + feedback
        )

    content = generator.generate(
        available_media=available_media,
        topic=topic_instruction
    )

    title = content["title"]
    scenes = content["scenes"]

    print("Title:", title)
    print("Scenes:", len(scenes))

    print("\n[3/7] Generating scene voiceovers...")

    audio_generator = AudioGenerator()

    audio_result = audio_generator.generate_scenes(
        scenes=scenes,
        output_dir=workdir
    )

    audio_path = audio_result["audio_path"]
    audio_duration = audio_result["audio_duration"]
    final_scenes = audio_result["scenes"]

    for scene in final_scenes:

        if scene.get("type") == "cta":
            continue

        path = scene.get("media_path")

        if not path or not os.path.isfile(path):
            raise RuntimeError("Scene media missing")

    print("\n[4/7] Preparing background music...")

    music_path = None

    try:

        sound_designer = SoundDesigner()

        music_path = sound_designer.download_bgm(
            content.get("visual_keywords", []),
            workdir
        )

    except Exception as error:

        print("Music unavailable:", error)

    print("\n[5/7] Rendering video...")

    output_path = os.path.join(
        workdir,
        "final_short.mp4"
    )

    editor = VideoEditor(workdir)

    editor.compose_scenes(
        scenes=final_scenes,
        audio_path=audio_path,
        output_path=output_path,
        audio_duration=audio_duration,
        music_path=music_path
    )

    if not os.path.isfile(output_path):
        raise RuntimeError("Video missing")

    if os.path.getsize(output_path) < 10240:
        raise RuntimeError("Invalid video file")

    print("\n[6/7] AI quality review...")

    quality = checker.check(
        video_path=output_path,
        scenes=final_scenes
    )

    # Repair only flagged content visuals; keep the original narration and timing.
    for repair in range(2):
        if quality["approved"] or not quality.get("ai_verified"):
            break
        changed = False
        downloader.blocked_sources.update(quality.get("bad_sources", []))
        for index in quality.get("bad_scenes", []):
            scene = final_scenes[index - 1]
            if scene.get("type") == "cta":
                continue
            replacement = downloader.find_media(scene["visual_keyword"], workdir)
            if replacement and not replacement.get("review_required") and not replacement.get("is_fallback"):
                scene.update(replacement)
                changed = True
                print("Replaced visual in scene", index)
        if not changed:
            break
        editor.compose_scenes(scenes=final_scenes, audio_path=audio_path,
                              output_path=output_path, audio_duration=audio_duration,
                              music_path=music_path)
        quality = checker.check(output_path, final_scenes)

    metadata = {
        "title": title,
        "description": content.get("description", ""),
        "tags": content.get("tags", []),
        "topic": selected_topic,
        "duration": audio_duration,
        "attempt": attempt,
        "quality": quality,
        "scenes": [
            {
                "narration": scene["narration"],
                "visual_keyword": scene.get(
                    "visual_keyword", ""
                ),
                "start": scene["start"],
                "end": scene["end"],
                "provider": scene.get("provider"),
                "source": scene.get("source"),
                "license": scene.get("license"),
                "is_fallback": scene.get(
                    "is_fallback", False
                ),
                "review_required": scene.get(
                    "review_required", False
                )
            }
            for scene in final_scenes
        ]
    }

    print("\n[7/7] Saving quality result...")

    attempt_dir = os.path.join(
        OUTPUT_DIR,
        f"attempt_{attempt}"
    )

    os.makedirs(attempt_dir, exist_ok=True)

    saved_video = os.path.join(
        attempt_dir,
        "final_short.mp4"
    )

    shutil.copy2(output_path, saved_video)

    save_json(
        os.path.join(attempt_dir, "metadata.json"),
        metadata
    )

    return {
        "video_path": saved_video,
        "metadata": metadata,
        "quality": quality
    }


def main():

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    for filename in ("final_short.mp4", "metadata.json"):
        path = os.path.join(OUTPUT_DIR, filename)
        if os.path.isfile(path):
            os.remove(path)

    checker = QualityChecker()
    checker.minimum_score = MINIMUM_SCORE

    approved_result = None
    best_result = None

    for attempt in range(1, MAX_ATTEMPTS + 1):

        workdir = tempfile.mkdtemp(
            prefix=f"autoyou_attempt_{attempt}_"
        )

        try:

            result = generate_video(
                workdir,
                checker,
                attempt
            )

            quality = result["quality"]
            score = quality["score"]

            if (
                best_result is None
                or score > best_result["quality"]["score"]
            ):
                best_result = result

            print(f"Quality score: {score}/10")

            if quality["approved"]:

                approved_result = result

                print("VIDEO APPROVED!")
                break

            print("Quality check failed")
            print("Issues:", quality["issues"])
            print("Improvements:", quality["improvements"])

            if not quality.get("ai_verified"):
                print("AI review unavailable; stopping retries")
                break

            if attempt < MAX_ATTEMPTS:
                print("Trying another improved video...")

        except Exception as error:

            print(f"Attempt {attempt} failed:", error)

            traceback.print_exc()

            checker.save_memory({
                "score": 0,
                "approved": False,
                "issues": [
                    str(error)[:500]
                ],
                "improvements": [
                    "Check the failed pipeline stage "
                    "before repeating generation"
                ]
            })

        finally:

            shutil.rmtree(
                workdir,
                ignore_errors=True
            )

    if os.path.isfile(checker.memory_path):

        shutil.copy2(
            checker.memory_path,
            os.path.join(
                OUTPUT_DIR,
                "learning_memory.json"
            )
        )

    if approved_result is not None:

        shutil.copy2(
            approved_result["video_path"],
            os.path.join(
                OUTPUT_DIR,
                "final_short.mp4"
            )
        )

        save_json(
            os.path.join(
                OUTPUT_DIR,
                "metadata.json"
            ),
            approved_result["metadata"]
        )

        print("=" * 50)
        print("VIDEO GENERATED SUCCESSFULLY")
        print("AI QUALITY CHECK PASSED")
        print("YouTube upload disabled - Test mode")
        print("=" * 50)

        return

    if best_result is not None:

        shutil.copy2(
            best_result["video_path"],
            os.path.join(
                OUTPUT_DIR,
                "best_unapproved.mp4"
            )
        )

        save_json(
            os.path.join(
                OUTPUT_DIR,
                "best_unapproved_metadata.json"
            ),
            best_result["metadata"]
        )

    print("No video passed the quality threshold")
    print("Automatic upload blocked")

    sys.exit(1)


if __name__ == "__main__":
    main()


# END OF MAIN FILE
