import os
import asyncio
import edge_tts

from moviepy.editor import (
    AudioFileClip,
    concatenate_audioclips,
)


EDGE_VOICE = (
    os.environ.get("EDGE_TTS_VOICE")
    or "en-US-AndrewNeural"
)


class AudioGenerator:

    def generate(
        self,
        text,
        output_path,
        title="",
        audio_profile="",
        directors_note=""
    ):

        if not text.strip():
            raise RuntimeError("Voiceover script is empty")

        print("Generating AI voiceover...")
        print(f"Voice: {EDGE_VOICE}")

        os.makedirs(
            os.path.dirname(os.path.abspath(output_path)),
            exist_ok=True
        )

        if os.path.exists(output_path):
            os.remove(output_path)

        asyncio.run(
            self.generate_voice(text, output_path)
        )

        duration = self.get_duration(output_path)

        print(f"Voiceover duration: {duration:.2f}s")

        return duration

    async def generate_voice(self, text, output_path):

        last_error = None

        for attempt in range(3):

            try:

                if os.path.exists(output_path):
                    os.remove(output_path)

                communicate = edge_tts.Communicate(
                    text=text,
                    voice=EDGE_VOICE,
                    rate="+5%",
                    volume="+0%",
                    pitch="+0Hz"
                )

                await communicate.save(output_path)

                if (
                    os.path.isfile(output_path)
                    and os.path.getsize(output_path) > 0
                ):
                    return

                raise RuntimeError("Empty audio file")

            except Exception as error:

                last_error = error

                print(
                    f"Voice attempt {attempt + 1} failed: {error}"
                )

                if attempt < 2:
                    await asyncio.sleep(3 * (attempt + 1))

        raise RuntimeError(
            f"Voice generation failed: {last_error}"
        )

    def get_duration(self, path):

        if not os.path.isfile(path):
            raise RuntimeError("Audio file missing")

        if os.path.getsize(path) == 0:
            raise RuntimeError("Audio file is empty")

        with AudioFileClip(path) as clip:
            duration = clip.duration

        if not duration or duration <= 0:
            raise RuntimeError("Invalid audio duration")

        return float(duration)

    def generate_scenes(
        self,
        scenes,
        output_dir,
        output_path=None
    ):

        if not scenes:
            raise RuntimeError("No scenes available")

        os.makedirs(output_dir, exist_ok=True)

        if output_path is None:
            output_path = os.path.join(
                output_dir,
                "voiceover.mp3"
            )

        print("=" * 50)
        print("AutoYou 4.0 Scene Voice Generator")
        print("=" * 50)

        scene_results = []
        audio_clips = []
        combined = None
        current_time = 0.0

        try:

            for index, scene in enumerate(scenes):

                narration = str(
                    scene.get("narration", "")
                ).strip()

                if not narration:
                    raise RuntimeError(
                        f"Scene {index + 1} narration is empty"
                    )

                scene_path = os.path.join(
                    output_dir,
                    f"scene_audio_{index + 1:02d}.mp3"
                )

                print(f"\nGenerating scene {index + 1}")
                print("Narration:", narration)

                duration = self.generate(
                    text=narration,
                    output_path=scene_path
                )

                result = dict(scene)

                result.update({
                    "scene_id": index + 1,
                    "audio_path": scene_path,
                    "start": current_time,
                    "end": current_time + duration,
                    "duration": duration
                })

                scene_results.append(result)

                audio_clips.append(
                    AudioFileClip(scene_path)
                )

                current_time += duration

                print(
                    f"Scene {index + 1}: "
                    f"{result['start']:.2f}s - "
                    f"{result['end']:.2f}s"
                )

            if not audio_clips:
                raise RuntimeError(
                    "No scene audio generated"
                )

            print("\nCombining all scene voiceovers...")

            combined = concatenate_audioclips(
                audio_clips
            )

            combined.write_audiofile(
                output_path,
                fps=44100,
                codec="libmp3lame",
                bitrate="192k",
                logger=None
            )

        finally:

            if combined is not None:
                combined.close()

            for clip in audio_clips:
                clip.close()

        total_duration = self.get_duration(
            output_path
        )

        print("=" * 50)
        print("All scene voiceovers generated")
        print("Total scenes:", len(scene_results))
        print(f"Total duration: {total_duration:.2f}s")
        print("=" * 50)

        return {
            "audio_path": output_path,
            "audio_duration": total_duration,
            "scenes": scene_results
        }
