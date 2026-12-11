import os
import sys
import re
import shutil
import tempfile
import traceback

from src.reader import ScriptReader
from src.audio import AudioGenerator
from src.downloader import VideoDownloader
from src.editor import VideoEditor
from src.sound_designer import SoundDesigner


CTA = (
    "Like this video, subscribe to our channel, "
    "and follow for more amazing facts!"
)


def cleanup(paths):
    for p in paths:
        try:
            if os.path.isfile(p):
                os.remove(p)
            elif os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)
        except Exception:
            pass


def main():

    workdir = tempfile.mkdtemp(prefix="yt_shorts_")
    temp_files = [workdir]

    try:

        print("=" * 50)
        print("AutoYou 2.0 - Professional Shorts Generator")
        print("=" * 50)

        print("\n[1/6] Generating AI video script...")

        try:
            from src.script_generator import ScriptGenerator

            generator = ScriptGenerator()
            content = generator.generate()

            if not content.get("voiceover_script", "").strip():
                raise RuntimeError("AI generated an empty script")

            if not content.get("visual_keywords"):
                raise RuntimeError("AI generated no visual keywords")

        except Exception as e:

            print(f"AI script generation failed: {e}")
            print("Using saved script as fallback...")

            reader = ScriptReader()
            content = reader.get_next()

        print(f"Title: {content['title']}")
        print(f"Keywords: {', '.join(content['visual_keywords'])}")

        raw_script = content["voiceover_script"].strip()

        if not raw_script:
            raise RuntimeError("Voiceover script is empty")

        if not raw_script.endswith(CTA):
            raw_script += " " + CTA

        clean_script = raw_script
        sfx_cues = []

        while True:

            match = re.search(
                r'\[sfx:\s*([^\]]+)\]',
                clean_script
            )

            if not match:
                break

            query = match.group(1).strip()
            start_idx = match.start()

            clean_script = (
                clean_script[:start_idx]
                + clean_script[match.end():]
            )

            ratio = min(
                1.0,
                start_idx / max(1, len(clean_script))
            )

            sfx_cues.append((query, ratio))

        clean_script = re.sub(
            r'\s+', ' ', clean_script
        ).strip()

        print("\n[2/6] Generating AI voiceover...")

        audio_path = os.path.join(
            workdir, "voiceover.mp3"
        )

        audio_gen = AudioGenerator()

        audio_duration = audio_gen.generate(
            text=clean_script,
            output_path=audio_path,
            title=content.get("title", ""),
            audio_profile=content.get(
                "audio_profile",
                "An energetic and engaging narrator"
            ),
            directors_note=content.get(
                "directors_note",
                "Speak naturally with excitement and clarity."
            )
        )

        print(f"Audio duration: {audio_duration:.1f}s")

        temp_files.append(audio_path)

        print("\n[3/6] Downloading relevant visuals...")

        downloader = VideoDownloader()

        video_paths, image_paths = downloader.download_all(
            content["visual_keywords"],
            workdir
        )

        temp_files.extend(video_paths + image_paths)

        print(f"Downloaded {len(video_paths)} videos")
        print(f"Downloaded {len(image_paths)} images")

        if not video_paths and not image_paths:
            raise RuntimeError("No usable visuals downloaded")

        print("\n[4/6] Preparing background music...")

        sound_designer = SoundDesigner()

        music_path = sound_designer.download_bgm(
            content["visual_keywords"],
            workdir
        )

        if music_path:
            temp_files.append(music_path)

        sfx_tracks = []

        for query, ratio in sfx_cues:

            sfx_path = sound_designer.download_sfx(
                query,
                workdir
            )

            if sfx_path:

                temp_files.append(sfx_path)

                sfx_tracks.append(
                    (sfx_path, ratio * audio_duration)
                )

        print("\n[5/6] Creating professional video...")

        output_path = os.path.join(
            workdir,
            "final_short.mp4"
        )

        editor = VideoEditor(workdir)

        editor.compose(
            video_paths=video_paths,
            audio_path=audio_path,
            script=clean_script,
            output_path=output_path,
            audio_duration=audio_duration,
            image_paths=image_paths,
            music_path=music_path,
            sfx_tracks=sfx_tracks
        )

        print("\n[6/6] Saving generated video...")

        os.makedirs("output", exist_ok=True)

        shutil.copy2(
            output_path,
            "output/final_short.mp4"
        )

        print("=" * 50)
        print("SUCCESS! Video generated successfully.")
        print("YouTube upload skipped - Test mode")
        print("=" * 50)

    except Exception as e:

        print(f"\nError: {e}", file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)

    finally:

        print("\nCleaning temporary files...")
        cleanup(temp_files)


if __name__ == "__main__":
    main()
