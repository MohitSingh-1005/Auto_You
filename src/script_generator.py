import os
import json
import random

from google import genai


CTA = (
    "Like this video, subscribe to our channel, "
    "and follow for more amazing facts!"
)

TOPICS = [
    "Amazing Space Facts",
    "Ocean Mysteries",
    "Amazing Animal Facts",
    "Human Body Facts",
    "Interesting Science Facts",
    "Technology Facts",
    "Earth Mysteries",
    "Interesting History Facts",
    "Nature Facts",
    "Incredible Discoveries"
]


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

        topic = random.choice(TOPICS)

        prompt = f"""
You are a professional YouTube Shorts creator.

Create an engaging short video about {topic}.

CONTENT REQUIREMENTS:

- Start with a powerful hook.
- Use simple and natural English.
- Include interesting and accurate facts.
- Avoid fake facts and misleading claims.
- Keep the narration around 65 to 85 words.
- Target 25 to 40 seconds.
- Create 5 to 7 short scenes.
- Each scene must have its own narration.
- Each scene must have a specific visual keyword.
- Each visual must directly match its narration.
- Use short searchable visual keywords.
- Avoid generic keywords like NASA, background,
  cinematic footage, animation and stock video.
- Do not include the call to action in the scenes.
  It will be added automatically.

TITLE REQUIREMENTS:

- Catchy and interesting.
- Maximum 90 characters.
- Include #shorts.

DESCRIPTION REQUIREMENTS:

- Short and engaging.
- Include relevant hashtags.

Return ONLY valid JSON in this structure:

{{
    "title": "Video title",
    "description": "Video description",
    "tags": ["tag1", "tag2"],
    "scenes": [
        {{
            "narration": "An interesting opening hook.",
            "visual_keyword": "specific subject"
        }},
        {{
            "narration": "First interesting fact.",
            "visual_keyword": "matching subject"
        }},
        {{
            "narration": "Second interesting fact.",
            "visual_keyword": "matching subject"
        }}
    ]
}}
"""

        print("=" * 50)
        print("AutoYou 4.0 Script Generator")
        print("=" * 50)

        print("Topic:", topic)
        print("AI model:", self.model)

        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt
        )

        raw = (response.text or "").strip()

        if not raw:
            raise RuntimeError("AI returned an empty response")

        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1]
            raw = raw.rsplit("```", 1)[0].strip()

        content = json.loads(raw)

        if not isinstance(content, dict):
            raise RuntimeError("Invalid AI response format")

        title = str(
            content.get("title", "")
        ).strip()

        description = str(
            content.get("description", "")
        ).strip()

        tags = content.get("tags", [])

        if not isinstance(tags, list):
            tags = []

        tags = [
            str(tag).strip()
            for tag in tags
            if str(tag).strip()
        ]

        if not title:
            raise RuntimeError("AI title is missing")

        if not description:
            raise RuntimeError("AI description is missing")

        scenes = content.get("scenes", [])

        if not isinstance(scenes, list):
            raise RuntimeError("Invalid scenes format")

        valid_scenes = []

        for scene in scenes:

            if not isinstance(scene, dict):
                continue

            narration = str(
                scene.get("narration", "")
            ).strip()

            keyword = str(
                scene.get("visual_keyword", "")
            ).strip()

            if not narration or not keyword:
                continue

            valid_scenes.append({
                "narration": narration,
                "visual_keyword": keyword,
                "type": "content"
            })

        if len(valid_scenes) < 3:
            raise RuntimeError(
                "AI generated insufficient valid scenes"
            )

        valid_scenes = valid_scenes[:7]

        visual_keywords = list(dict.fromkeys(
            scene["visual_keyword"]
            for scene in valid_scenes
        ))

        valid_scenes.append({
            "narration": CTA,
            "visual_keyword": "",
            "type": "cta"
        })

        voiceover_script = " ".join(
            scene["narration"]
            for scene in valid_scenes
        )

        result = {
            "id": 1,
            "title": title,
            "description": description,
            "tags": tags,
            "voiceover_script": voiceover_script,
            "visual_keywords": visual_keywords,
            "scenes": valid_scenes,
            "used": False
        }

        print("AI script generated successfully")
        print("Title:", title)
        print("Total scenes:", len(valid_scenes))

        for index, scene in enumerate(valid_scenes, 1):

            print(f"\nScene {index}:")
            print("Narration:", scene["narration"])
            print("Visual:", scene["visual_keyword"])
            print("Type:", scene["type"])

        return result
