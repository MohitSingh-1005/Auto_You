import os
import asyncio
import edge_tts

from moviepy.editor import AudioFileClip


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

        print("Generating professional AI voiceover...")
        print(f"Voice: {EDGE_VOICE}")

        if os.path.exists(output_path):
            os.remove(output_path)

        asyncio.run(
            self.generate_voice(text, output_path)
        )

        if not os.path.isfile(output_path):
            raise RuntimeError("Audio file was not created")

        if os.path.getsize(output_path) == 0:
            raise RuntimeError("Audio file is empty")

        with AudioFileClip(output_path) as clip:
            duration = clip.duration

        if not duration or duration <= 0:
            raise RuntimeError("Invalid audio duration")

        print(f"Voiceover duration: {duration:.2f}s")
        print("Voiceover generated successfully!")

        return duration

    async def generate_voice(self, text, output_path):

        communicate = edge_tts.Communicate(
            text=text,
            voice=EDGE_VOICE,
            rate="+5%",
            volume="+0%",
            pitch="+0Hz"
        )

        await communicate.save(output_path)
