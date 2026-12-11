import os
import json
import random
from google import genai


class ScriptGenerator:

    def __init__(self):
        api_key = os.environ.get("GEMINI_API_KEY")

        if not api_key:
            raise RuntimeError("Gemini API key is missing")

        self.client = genai.Client(api_key=api_key)

        self.model = (
            os.environ.get("SCRIPT_MODEL")
            or "gemini-2.5-flash"
        )

    def generate(self):

        topics = [
            "Amazing Space Facts",
            "Interesting Science Facts",
            "Human Body Facts",
            "Amazing Animal Facts",
            "Ocean Mysteries",
            "Technology Facts",
            "Psychology Facts",
            "Interesting History Facts",
            "Earth Mysteries",
            "Artificial Intelligence Facts"
        ]

        topic = random.choice(topics)

        prompt = f"""
You are a professional YouTube Shorts script writer.

Create an engaging YouTube Short about {topic}.

Requirements:

1. Start with a powerful attention-grabbing hook.
2. Keep the script between 65 and 85 words.
3. Use simple and engaging English.
4. Include accurate and interesting facts.
5. Avoid fake or misleading information.
6. Target a video duration of 30 to 45 seconds.
7. Generate a catchy YouTube title.
8. Generate a description with relevant hashtags.
9. Generate 5 to 8 relevant search keywords.
10. End the voiceover with this exact sentence:

Like this video, subscribe to our channel,
and follow for more amazing facts!

Return only valid JSON using this structure:

{{
    "id": 1,
    "title": "",
    "description": "",
    "tags": [],
    "voiceover_script": "",
    "visual_keywords": [],
    "used": false
}}
"""

        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config={
                "response_mime_type": "application/json"
            }
        )

        content = json.loads(response.text)

        cta = (
            "Like this video, subscribe to our channel, "
            "and follow for more amazing facts!"
        )

        script = content["voiceover_script"].strip()

        if not script.endswith(cta):
            script += " " + cta

        content["voiceover_script"] = script
        content["used"] = False

        print("AI script generated successfully!")
        print("Topic:", topic)
        print("Title:", content["title"])

        return content
