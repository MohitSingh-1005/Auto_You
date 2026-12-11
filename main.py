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

CTA = (
    "Like this video, subscribe to our channel, "
    "and follow for more amazing facts!"
)


def main():

    workdir = tempfile.mkdtemp(prefix="autoyou_")

    try:

        print("=" * 50)
        print("AutoYou 4.0 - Professional Shorts Automation")
        print("=" * 50)

        print("\n[1/6] Generating AI script...")

        from src.script_generator import ScriptGenerator

        generator = ScriptGenerator()
        content = generator.generate()

        title = content["title"]
        scenes = content.get("scenes", [])

        if not scenes:
            raise RuntimeError("No scenes generated")

        if scenes[-1].get("type") != "cta":
            scenes.append({
                "narration": CTA,
                "visual_keyword": "",
                "type": "cta"
            })

        print("Title:", title)
        print("Total scenes:", len(scenes))

        print("\n[2/6] Generating scene voiceovers...")

        audio_generator = AudioGenerator()

        audio_result = audio_generator.generate_scenes(
            scenes=scenes,
            output_dir=workdir
        )

        audio_path = audio_result["audio_path"]
        audio_duration = audio_result["audio_duration"]
        timed_scenes = audio_result["scenes"]

        print(f"Audio duration: {audio_duration:.2f}s")

        print("\n[3/6] Downloading scene-specific visuals...")

        downloader = VideoDownloader()

        manifest = downloader.download_scenes(
            scenes=timed_scenes,
            output_dir=workdir
        )

        if len(manifest) != len(timed_scenes):
            raise RuntimeError("Scene count mismatch")

        final_scenes = []

        for index, scene in enumerate(timed_scenes):

            merged = dict(scene)
            merged.update(manifest[index])

            final_scenes.append(merged)

            print(
                f"Scene {index + 1}: "
                f"{merged['duration']:.2f}s | "
                f"{merged.get('visual_keyword', '')}"
            )

        print("\n[4/6] Preparing background music...")

        music_path = None

        keywords = [
            scene["visual_keyword"]
            for scene in final_scenes
            if scene.get("visual_keyword")
        ]

        try:

            sound_designer = SoundDesigner()

            music_path = sound_designer.download_bgm(
                keywords,
                workdir
            )

        except Exception as error:

            print(f"Music unavailable: {error}")
            print("Continuing without background music")

        print("\n[5/6] Rendering synchronized video...")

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
            raise RuntimeError("Video file missing")

        if os.path.getsize(output_path) < 10240:
            raise RuntimeError("Invalid video file")

        print("\n[6/6] Saving final output...")

        os.makedirs("output", exist_ok=True)

        shutil.copy2(
            output_path,
            "output/final_short.mp4"
        )

        metadata = {
            "title": title,
            "description": content.get("description", ""),
            "tags": content.get("tags", []),
            "duration": audio_duration,
            "scenes": [
                {
                    "narration": scene["narration"],
                    "visual_keyword": scene.get(
                        "visual_keyword", ""
                    ),
                    "start": scene["start"],
                    "end": scene["end"],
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
        print("AutoYou 4.0")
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
