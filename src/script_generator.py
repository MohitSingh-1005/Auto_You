import os
import json
import random

from google import genai


CTA = (
    "Like this video, subscribe to our channel, "
    "and follow for more amazing facts!"
)


class ScriptGenerator:

    def __init__(self):

        api_key = os.environ.get("GEMINI_API_KEY")

        if not api_key:
            raise RuntimeError("Gemini API key is missing")

        self.client = genai.Client(api_key=api_key)

        self.model = (
            os.environ.get("SCRIPT_MODEL")
            or "gemini-3.5-flash-lite"
        )

    def generate(self):

        topics = [
            "Amazing Space Facts",
            "Ocean Mysteries",
            "Amazing Animal Facts",
            "Human Body Facts",
            "Interesting Science Facts",
            "Technology Facts",
            "Earth Mysteries",
            "Interesting History Facts"
        ]

        topic = random.choice(topics)

        prompt = f"""
Create an engaging YouTube Short about {topic}.

Requirements:
- Start with a powerful hook.
- Use simple English.
- Include accurate and interesting facts.
- Write 65 to 85 words.
- Avoid misleading claims.
- Generate specific visual search keywords.
- Avoid generic keywords such as NASA.
- End with this exact sentence:

{CTA}

Return only valid JSON:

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

        print(f"Using AI model: {self.model}")

        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt
        )

        raw = (response.text or "").strip()

        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1]
            raw = raw.rsplit("```", 1)[0].strip()

        content = json.loads(raw)

        required_fields = [
            "title",
            "description",
            "tags",
            "voiceover_script",
            "visual_keywords"
        ]

        for field in required_fields:
            if not content.get(field):
                raise RuntimeError(
                    f"Missing AI field: {field}"
                )

        script = content["voiceover_script"].strip()

        if not script.endswith(CTA):
            script += " " + CTA

        content["voiceover_script"] = script
        content["used"] = False

        print("AI script generated successfully")
        print("Topic:", topic)
        print("Title:", content["title"])

        return content
