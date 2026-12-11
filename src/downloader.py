import os
import re
import time
import json
import hashlib
import tempfile
import requests

from PIL import Image
from src.visual_fallback import VisualFallback


API_URL = "https://commons.wikimedia.org/w/api.php"

MAX_SIZE = 60 * 1024 * 1024

HEADERS = {
    "User-Agent": (
        "AutoYou-MohitSingh/4.0 "
        "(https://github.com/MohitSingh-1005/Auto_You)"
    )
}

LICENSES = {
    "cc0",
    "cc0 1.0",
    "public domain"
}

BLOCKED = {
    "logo", "flag", "banner", "interview",
    "conference", "ceremony", "aircraft",
    "airplane", "watermark", "naca"
}

STOP_WORDS = {
    "animation", "animated", "background",
    "cinematic", "footage", "video",
    "3d", "4k", "hd", "realistic",
    "the", "and", "with", "of", "in"
}


class VideoDownloader:

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.rate_limited = False
        self.seen = set()

    def build_queries(self, keyword):

        keyword = str(keyword).lower().strip()

        words = re.findall(r"[a-z0-9]+", keyword)

        clean = [
            word for word in words
            if word not in STOP_WORDS
        ]

        queries = [
            " ".join(clean),
            keyword
        ]

        return list(dict.fromkeys(
            q for q in queries if q
        ))

    def search(self, query, media_type):

        if self.rate_limited:
            return []

        print(f"Searching {media_type}: {query}")

        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": f"{query} filetype:{media_type}",
            "gsrnamespace": 6,
            "gsrlimit": 15,
            "prop": "imageinfo",
            "iiprop": "url|mime|size|extmetadata",
            "format": "json"
        }

        if media_type == "bitmap":
            params["iiurlwidth"] = 960

        try:

            response = self.session.get(
                API_URL,
                params=params,
                timeout=25
            )

            if response.status_code == 429:
                self.rate_limited = True
                print("Wikimedia rate limit reached")
                return []

            response.raise_for_status()

            data = response.json()

            if "error" in data:
                print("API error:", data["error"])
                return []

            pages = data.get(
                "query", {}
            ).get("pages", {})

            results = []

            query_words = set(
                re.findall(r"[a-z0-9]+", query.lower())
            ) - STOP_WORDS

            for page in pages.values():

                title = page.get("title", "")

                title_words = set(
                    re.findall(
                        r"[a-z0-9]+",
                        title.lower()
                    )
                )

                if title_words & BLOCKED:
                    continue

                if not title_words & query_words:
                    continue

                info = page.get("imageinfo", [])

                if not info:
                    continue

                item = info[0]

                metadata = item.get(
                    "extmetadata", {}
                )

                license_name = metadata.get(
                    "LicenseShortName", {}
                ).get("value", "").lower().strip()

                if license_name not in LICENSES:
                    continue

                media_id = page.get("pageid")

                if media_id in self.seen:
                    continue

                width = item.get("width", 0)
                height = item.get("height", 0)

                if min(width, height) < 250:
                    continue

                mime = item.get("mime", "")

                if media_type == "video":

                    if mime not in (
                        "video/mp4", "video/webm"
                    ):
                        continue

                    if item.get("size", 0) > MAX_SIZE:
                        continue

                    url = item.get("url", "")

                    ext = (
                        ".webm"
                        if mime == "video/webm"
                        else ".mp4"
                    )

                else:

                    if mime not in (
                        "image/jpeg",
                        "image/png",
                        "image/svg+xml"
                    ):
                        continue

                    url = item.get("thumburl")

                    if not url:
                        if mime == "image/svg+xml":
                            continue

                        url = item.get("url", "")

                    ext = (
                        ".jpg"
                        if mime == "image/jpeg"
                        else ".png"
                    )

                if not url:
                    continue

                score = len(
                    title_words & query_words
                )

                results.append({
                    "id": media_id,
                    "title": title,
                    "url": url,
                    "ext": ext,
                    "license": license_name,
                    "source": item.get(
                        "descriptionurl", ""
                    ),
                    "score": score
                })

            results.sort(
                key=lambda item: item["score"],
                reverse=True
            )

            print("Eligible media:", len(results))

            time.sleep(1)

            return results

        except Exception as error:

            print("Search error:", error)
            return []

    def download(self, item, output_dir):

        if self.rate_limited:
            return None

        digest = hashlib.sha256(
            item["url"].encode()
        ).hexdigest()[:12]

        path = os.path.join(
            output_dir,
            digest + item["ext"]
        )

        try:

            with self.session.get(
                item["url"],
                stream=True,
                timeout=(15, 60)
            ) as response:

                if response.status_code == 429:

                    self.rate_limited = True

                    print("Download rate limit reached")
                    return None

                response.raise_for_status()

                content_type = response.headers.get(
                    "Content-Type", ""
                ).lower()

                if "text/html" in content_type:
                    return None

                size = 0

                with open(path, "wb") as file:

                    for chunk in response.iter_content(65536):

                        if not chunk:
                            continue

                        size += len(chunk)

                        if size > MAX_SIZE:
                            raise RuntimeError("File too large")

                        file.write(chunk)

            if os.path.getsize(path) < 1024:
                raise RuntimeError("Invalid media file")

            if item["ext"] in (".jpg", ".png"):

                with Image.open(path) as image:
                    image.verify()

            self.seen.add(item["id"])

            print("Downloaded:", item["title"])

            time.sleep(2)

            return path

        except Exception as error:

            print("Download error:", error)

            if os.path.exists(path):
                os.remove(path)

            return None

    def find_media(self, keyword, output_dir):

        for media_type in ("bitmap", "video"):

            for query in self.build_queries(keyword):

                if self.rate_limited:
                    return None

                results = self.search(
                    query,
                    media_type
                )

                for item in results[:3]:

                    path = self.download(
                        item,
                        output_dir
                    )

                    if path:

                        return {
                            "media_path": path,
                            "media_type": (
                                "video"
                                if media_type == "video"
                                else "image"
                            ),
                            "source": item["source"],
                            "license": item["license"]
                        }

        return None

    def download_scenes(self, scenes, output_dir):

        os.makedirs(output_dir, exist_ok=True)

        manifest = []
        fallback = VisualFallback()

        self.seen.clear()

        print("=" * 50)
        print("AutoYou 4.0 Scene Downloader")
        print("=" * 50)

        for index, scene in enumerate(scenes):

            result = dict(scene)

            keyword = str(
                scene.get("visual_keyword", "")
            ).strip()

            print(f"Preparing scene {index + 1}")

            if scene.get("type") == "cta":

                result.update({
                    "media_path": None,
                    "media_type": "cta",
                    "source": None,
                    "license": None
                })

                manifest.append(result)
                continue

            keyword = keyword or "Amazing Facts"

            media = self.find_media(
                keyword,
                output_dir
            )

            if media is None:

                print("Using local fallback:", keyword)

                path = os.path.join(
                    output_dir,
                    f"scene_fallback_{index + 1}.jpg"
                )

                fallback.create_visual(
                    keyword,
                    path
                )

                media = {
                    "media_path": path,
                    "media_type": "image",
                    "source": "Local generated graphic",
                    "license": "Original graphic"
                }

            result.update(media)

            manifest.append(result)

        manifest_path = os.path.join(
            output_dir,
            "scene_manifest.json"
        )

        with open(
            manifest_path,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                manifest,
                file,
                indent=2,
                ensure_ascii=False
            )

        print("Total prepared scenes:", len(manifest))

        return manifest

    def download_all(self, keywords, output_dir=None):

        output_dir = output_dir or tempfile.mkdtemp()

        scenes = [
            {
                "visual_keyword": keyword,
                "type": "content"
            }
            for keyword in keywords
        ]

        manifest = self.download_scenes(
            scenes,
            output_dir
        )

        videos = []
        images = []

        for scene in manifest:

            path = scene.get("media_path")

            if not path:
                continue

            if scene["media_type"] == "video":
                videos.append(path)
            else:
                images.append(path)

        return videos, images


# END OF DOWNLOADER FILE
