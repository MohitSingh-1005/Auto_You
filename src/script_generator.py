import os
import json
import random

from google import genai


CTA = (
    "Like this video, subscribe to our channel, "
    "and follow for more amazing facts!"
)

TOPIC_GROUPS = {
    "Space": [
        "planet Earth",
        "planet Mars",
        "planet Jupiter",
        "Moon",
        "Saturn rings",
        "Sun",
        "Orion nebula"
    ],
    "Animals": [
        "African elephant",
        "Bengal tiger",
        "African lion",
        "giraffe",
        "zebra",
        "cheetah"
    ],
    "Ocean": [
        "jellyfish",
        "octopus",
        "sea turtle",
        "coral reef",
        "blue whale",
        "shark"
    ],
    "Nature": [
        "waterfall",
        "volcano",
        "rainforest",
        "glacier",
        "desert",
        "mountain"
    ],
    "Science": [
        "human heart",
        "human brain",
        "red blood cells",
        "DNA",
        "microscope",
        "human skeleton"
    ]
}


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

    def get_topic_groups(self):

        groups = list(TOPIC_GROUPS.items())

        random.shuffle(groups)

        return groups

    def generate(self, available_media=None, topic=None):

        if not available_media:
            raise RuntimeError(
                "Media-first mode requires available visuals"
            )

        media_map = {}

        for item in available_media:

            if not isinstance(item, dict):
                continue

            if item.get("is_fallback"):
                continue

            if item.get("review_required"):
                continue

            path = item.get("media_path")

            if not path or not os.path.isfile(path):
                continue

            media_id = str(len(media_map) + 1)

            media_map[media_id] = item

        if len(media_map) < 3:
            raise RuntimeError(
                "At least 3 usable real visuals are required"
            )

        visual_catalog = []

        for media_id, item in media_map.items():

            visual_catalog.append({
                "media_id": media_id,
                "subject": item.get(
                    "visual_keyword", ""
                ),
                "title": item.get("title", ""),
                "media_type": item.get(
                    "media_type", "image"
                )
            })

        catalog_json = json.dumps(
            visual_catalog,
            indent=2,
            ensure_ascii=False
        )

        topic = topic or "Amazing Facts"

        prompt = f"""
You are a professional educational YouTube Shorts writer.

Create an engaging short video about {topic}.

AVAILABLE VISUALS:

{catalog_json}

STRICT REQUIREMENTS:

- Use only subjects from the available visuals.
- Every scene must reference a valid media_id.
- Narration must directly match the selected visual.
- Never invent a new visual or media_id.
- Start with an engaging hook.
- Use simple natural English.
- Include only well-established facts.
- Avoid uncertain statistics and exaggerated claims.
- Do not invent facts, studies or references.
- Write approximately 55 to 75 words.
- Create 4 to 6 content scenes.
- Keep the narration energetic and concise.
- Do not include a call to action.
- The call to action will be added automatically.

Return ONLY valid JSON:

{{
    "title": "Catchy title #shorts",
    "description": "Short description with hashtags",
    "tags": ["facts", "shorts"],
    "scenes": [
        {{
            "media_id": "1",
            "narration": "Opening hook"
        }},
        {{
            "media_id": "2",
            "narration": "Interesting fact"
        }}
    ]
}}
"""

        print("=" * 50)
        print("AutoYou 6.0 Media First Script Generator")
        print("=" * 50)

        print("Topic:", topic)
        print("Available visuals:", len(media_map))
        print("AI model:", self.model)

        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config={
                "response_mime_type": "application/json"
            }
        )

        raw = (response.text or "").strip()

        if not raw:
            raise RuntimeError("Empty AI response")

        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1]
            raw = raw.rsplit("```", 1)[0].strip()

        content = json.loads(raw)

        if not isinstance(content, dict):
            raise RuntimeError("Invalid AI response")

        title = str(
            content.get("title", "")
        ).strip()

        description = str(
            content.get("description", "")
        ).strip()

        if not title or not description:
            raise RuntimeError(
                "Missing title or description"
            )

        tags = content.get("tags", [])

        if not isinstance(tags, list):
            tags = []

        scenes = content.get("scenes", [])

        if not isinstance(scenes, list):
            raise RuntimeError("Invalid scene list")

        final_scenes = []
        used_media = set()

        for scene in scenes[:6]:

            if not isinstance(scene, dict):
                continue

            media_id = str(
                scene.get("media_id", "")
            )

            narration = str(
                scene.get("narration", "")
            ).strip()

            if media_id not in media_map:
                continue

            if not narration:
                continue

            media = dict(media_map[media_id])

            media.update({
                "narration": narration,
                "type": "content",
                "media_id": media_id,
                "is_fallback": False
            })

            final_scenes.append(media)
            used_media.add(media_id)

        if len(final_scenes) < 4:
            raise RuntimeError(
                "Insufficient valid content scenes"
            )

        if len(used_media) < 3:
            raise RuntimeError(
                "Insufficient visual variety"
            )

        visual_keywords = list(dict.fromkeys(
            scene.get("visual_keyword", "")
            for scene in final_scenes
            if scene.get("visual_keyword")
        ))

        final_scenes.append({
            "narration": CTA,
            "visual_keyword": "",
            "type": "cta",
            "media_path": None,
            "media_type": "cta",
            "is_fallback": False
        })

        result = {
            "id": 1,
            "title": title[:100],
            "description": description,
            "tags": tags,
            "voiceover_script": " ".join(
                scene["narration"]
                for scene in final_scenes
            ),
            "visual_keywords": visual_keywords,
            "scenes": final_scenes,
            "used": False
        }

        print("Media-first script generated")
        print("Title:", result["title"])
        print("Unique visuals:", len(used_media))
        print("Total scenes:", len(final_scenes))

        for index, scene in enumerate(final_scenes, 1):

            print(f"\nScene {index}")
            print("Narration:", scene["narration"])
            print(
                "Visual:",
                scene.get("visual_keyword", "")
            )

        return result


# END OF SCRIPT GENERATOR FILE
