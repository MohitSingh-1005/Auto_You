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


def main():

    workdir = tempfile.mkdtemp(prefix="autoyou_")

    try:

        print("=" * 50)
        print("AutoYou 6.0 - Media First Automation")
        print("=" * 50)

        print("\n[1/6] Finding real visual media...")

        generator = ScriptGenerator()
        downloader = VideoDownloader()

        available_media = []
        selected_topic = None

        for topic, keywords in generator.get_topic_groups():

            print(f"Searching topic: {topic}")

            topic_media = []

            for keyword in keywords:

                print(f"Searching visual: {keyword}")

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

            print("Insufficient visuals. Trying another topic.")

        if len(available_media) < 3:

            raise RuntimeError(
                "Not enough real visuals available. "
                "Video generation stopped to protect quality."
            )

        print("Selected topic:", selected_topic)
        print("Available visuals:", len(available_media))

        print("\n[2/6] Generating media-based AI script...")

        content = generator.generate(
            available_media=available_media,
            topic=selected_topic
        )

        title = content["title"]
        scenes = content["scenes"]

        print("Title:", title)
        print("Total scenes:", len(scenes))

        print("\n[3/6] Generating synchronized voiceover...")

        audio_generator = AudioGenerator()

        audio_result = audio_generator.generate_scenes(
            scenes=scenes,
            output_dir=workdir
        )

        audio_path = audio_result["audio_path"]
        audio_duration = audio_result["audio_duration"]
        final_scenes = audio_result["scenes"]

        print(f"Audio duration: {audio_duration:.2f}s")

        for scene in final_scenes:

            if scene.get("type") == "cta":
                continue

            path = scene.get("media_path")

            if not path or not os.path.isfile(path):

                raise RuntimeError(
                    "Required scene media is missing"
                )

        print("\n[4/6] Preparing background music...")

        music_path = None

        keywords = content.get(
            "visual_keywords", []
        )

        try:

            sound_designer = SoundDesigner()

            music_path = sound_designer.download_bgm(
                keywords,
                workdir
            )

        except Exception as error:

            print("Background music unavailable:", error)
            print("Continuing with voiceover only")

        print("\n[5/6] Rendering final video...")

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

            raise RuntimeError(
                "Final video was not created"
            )

        if os.path.getsize(output_path) < 10240:

            raise RuntimeError(
                "Invalid final video"
            )

        print("\n[6/6] Saving video and metadata...")

        os.makedirs("output", exist_ok=True)

        shutil.copy2(
            output_path,
            "output/final_short.mp4"
        )

        metadata = {
            "title": title,
            "description": content.get("description", ""),
            "tags": content.get("tags", []),
            "topic": selected_topic,
            "duration": audio_duration,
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
                    "license": scene.get("license")
                }
                for scene in final_scenes
            ]
        }

        with open(
            "output/metadata.json",
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                metadata,
                file,
                indent=2,
                ensure_ascii=False
            )

        print("=" * 50)
        print("VIDEO GENERATED SUCCESSFULLY!")
        print("AutoYou 6.0")
        print("YouTube upload disabled - Test mode")
        print("=" * 50)

    except Exception as error:

        print(f"Error: {error}", file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)

    finally:

        shutil.rmtree(
            workdir,
            ignore_errors=True
        )


if __name__ == "__main__":
    main()


# END OF MAIN FILE
