import os
import asyncio
import subprocess
import wave
import edge_tts

from moviepy.editor import AudioFileClip

try:
    from google import genai
    from google.genai import types
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
VOICE_NAME = os.environ.get("TTS_VOICE") or "Aoede"
MODEL_NAME = os.environ.get("TTS_MODEL") or "gemini-3.1-flash-tts-preview"
EDGE_VOICE = os.environ.get("EDGE_TTS_VOICE") or "en-US-AndrewNeural"


class AudioGenerator:

    def generate(
        self,
        text,
        output_path,
        title="",
        audio_profile="A natural narrator",
        directors_note="Speak clearly and naturally."
    ):

        if not text.strip():
            raise RuntimeError("Voiceover script is empty")

        if GEMINI_API_KEY and HAS_GENAI:
            try:
                print("Generating Gemini voiceover...")

                self._generate_gemini(
                    text,
                    output_path,
                    title,
                    audio_profile,
                    directors_note
                )

                return self.get_duration(output_path)

            except Exception as e:
                print(f"Gemini TTS failed: {e}")

        print("Trying Edge TTS fallback...")

        if os.path.exists(output_path):
            os.remove(output_path)

        asyncio.run(
            self._generate_edge_async(text, output_path)
        )

        return self.get_duration(output_path)

    def get_duration(self, output_path):

        if not os.path.exists(output_path):
            raise RuntimeError("Audio file was not created")

        if os.path.getsize(output_path) == 0:
            raise RuntimeError("Generated audio file is empty")

        with AudioFileClip(output_path) as clip:
            duration = clip.duration

        if not duration or duration <= 0:
            raise RuntimeError("Invalid audio duration")

        print(f"Audio duration: {duration:.2f} seconds")

        return duration

    def _generate_gemini(
        self,
        text,
        output_path,
        title,
        audio_profile,
        directors_note
    ):

        client = genai.Client(api_key=GEMINI_API_KEY)

        prompt = f"""
Read the following transcript naturally.

Audio profile: {audio_profile}
Direction: {directors_note}
Title: {title}

Transcript:
{text}
"""

        config = types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=VOICE_NAME
                    )
                )
            )
        )

        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config=config
        )

        audio_data = b""
        mime_type = ""

        for candidate in response.candidates or []:
            if not candidate.content:
                continue

            for part in candidate.content.parts or []:
                if part.inline_data and part.inline_data.data:
                    audio_data += part.inline_data.data
                    mime_type = part.inline_data.mime_type or ""

        if not audio_data:
            raise RuntimeError("Gemini returned no audio")

        mime = mime_type.lower()
        temp_path = output_path + ".source"

        if not mime or mime.startswith(("audio/l16", "audio/pcm")):

            sample_rate = 24000

            for item in mime.split(";"):
                if item.strip().startswith("rate="):
                    sample_rate = int(item.split("=")[1])

            with wave.open(temp_path, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(sample_rate)
                wav.writeframes(audio_data)

        else:
            with open(temp_path, "wb") as file:
                file.write(audio_data)

        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i", temp_path,
                    "-c:a", "libmp3lame",
                    "-b:a", "192k",
                    output_path
                ],
                check=True
            )

        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

        print("Gemini voiceover generated successfully")

    async def _generate_edge_async(
        self,
        text,
        output_path
    ):

        communicate = edge_tts.Communicate(
            text,
            EDGE_VOICE
        )

        await communicate.save(output_path)

        print("Edge TTS voiceover generated")
