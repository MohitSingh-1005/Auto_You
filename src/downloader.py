import os
import re
import json
import time
import hashlib
import tempfile
import requests

from PIL import Image
from src.visual_fallback import VisualFallback

WIKI_API = "https://commons.wikimedia.org/w/api.php"
NASA_API = "https://images-api.nasa.gov/search"
OPENVERSE_API = "https://api.openverse.org/v1/images/"

MAX_SIZE = 60 * 1024 * 1024

LICENSES = {
    "cc0", "cc0 1.0", "public domain", "pdm"
}

BLOCKED = {
    "logo", "flag", "banner", "interview",
    "conference", "ceremony", "watermark",
    "airplane", "aircraft", "naca"
}

SPACE_WORDS = {
    "space", "planet", "earth", "moon",
    "sun", "mars", "venus", "jupiter",
    "saturn", "galaxy", "nebula", "asteroid",
    "universe", "solar", "mercury", "neptune"
}

STOP_WORDS = {
    "animation", "animated", "footage",
    "cinematic", "background", "video",
    "the", "and", "with", "of", "in",
    "3d", "4k", "hd"
}


class VideoDownloader:

    def __init__(self):
        self.session = requests.Session()

        self.session.headers.update({
            "User-Agent": (
                "AutoYou/5.0 "
                "(https://github.com/MohitSingh-1005/Auto_You)"
            )
        })

        self.disabled = set()
        self.seen = set()
        self.blocked_sources = set()

    def words(self, text):
        return set(
            re.findall(r"[a-z0-9]+", text.lower())
        ) - STOP_WORDS

    def relevant(self, title, keyword):

        title_words = self.words(title)
        query_words = self.words(keyword)

        if title_words & BLOCKED:
            return False

        if not query_words:
            return False

        matches = title_words & query_words

        return len(matches) >= max(
            1, (len(query_words) + 1) // 2
        )

    def get_json(self, provider, url, params):

        if provider in self.disabled:
            return {}

        try:
            response = self.session.get(
                url,
                params=params,
                timeout=20
            )

            if response.status_code in (403, 429):
                self.disabled.add(provider)
                print(provider, "temporarily unavailable")
                return {}

            response.raise_for_status()

            time.sleep(1)

            return response.json()

        except Exception as error:
            print(provider, "error:", error)
            return {}

    def search_wikimedia(self, keyword):

        results = []

        for media_type in ("video", "bitmap"):

            data = self.get_json(
                "wikimedia",
                WIKI_API,
                {
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": (
                        f"{keyword} filetype:{media_type}"
                    ),
                    "gsrnamespace": 6,
                    "gsrlimit": 15,
                    "prop": "imageinfo",
                    "iiprop": "url|mime|size|extmetadata",
                    "iiurlwidth": 960,
                    "format": "json"
                }
            )

            pages = data.get(
                "query", {}
            ).get("pages", {})

            for page in pages.values():

                title = page.get("title", "")

                if not self.relevant(title, keyword):
                    continue

                info = page.get("imageinfo", [])

                if not info:
                    continue

                item = info[0]

                metadata = item.get("extmetadata", {})

                license_name = metadata.get(
                    "LicenseShortName", {}
                ).get("value", "").lower().strip()

                if license_name not in LICENSES:
                    continue

                mime = item.get("mime", "")

                if min(
                    item.get("width", 0),
                    item.get("height", 0)
                ) < 250:
                    continue

                if mime in ("video/mp4", "video/webm"):

                    if item.get("size", 0) > MAX_SIZE:
                        continue

                    url = item.get("url")
                    kind = "video"

                    ext = (
                        ".webm"
                        if mime == "video/webm"
                        else ".mp4"
                    )

                elif mime in (
                    "image/jpeg",
                    "image/png",
                    "image/svg+xml"
                ):

                    url = item.get("thumburl")

                    if not url and mime != "image/svg+xml":
                        url = item.get("url")

                    kind = "image"
                    ext = ".jpg"

                else:
                    continue

                if url:
                    results.append({
                        "url": url,
                        "title": title,
                        "ext": ext,
                        "media_type": kind,
                        "provider": "wikimedia",
                        "license": license_name,
                        "source": item.get(
                            "descriptionurl", ""
                        )
                    })

        return results

    def search_openverse(self, keyword):

        data = self.get_json(
            "openverse",
            OPENVERSE_API,
            {
                "q": keyword,
                "license": "cc0,pdm",
                "page_size": 15
            }
        )

        results = []

        for item in data.get("results", []):

            title = item.get("title") or ""

            if not self.relevant(title, keyword):
                continue

            license_name = (
                item.get("license") or ""
            ).lower()

            if license_name not in LICENSES:
                continue

            url = (
                item.get("thumbnail")
                or item.get("url")
            )

            if not url:
                continue

            results.append({
                "url": url,
                "title": title,
                "ext": ".jpg",
                "media_type": "image",
                "provider": "openverse",
                "license": license_name,
                "source": item.get(
                    "foreign_landing_url", ""
                )
            })

        return results

    def search_nasa(self, keyword):

        data = self.get_json(
            "nasa",
            NASA_API,
            {
                "q": keyword,
                "media_type": "image",
                "page_size": 15
            }
        )

        results = []

        for item in data.get(
            "collection", {}
        ).get("items", []):

            details = item.get("data", [])

            if not details:
                continue

            detail = details[0]

            title = detail.get("title", "")

            if not self.relevant(title, keyword):
                continue

            links = item.get("links", [])

            if not links:
                continue

            url = links[0].get("href")

            if not url:
                continue

            nasa_id = detail.get("nasa_id", "")

            results.append({
                "url": url,
                "title": title,
                "ext": ".jpg",
                "media_type": "image",
                "provider": "nasa",
                "license": "NASA usage review required",
                "source": (
                    "https://images.nasa.gov/details/"
                    + nasa_id
                )
            })

        return results

    def download(self, item, output_dir):

        url = item["url"]

        if url in self.seen:
            return None

        provider = item["provider"]

        if provider in self.disabled:
            return None

        digest = hashlib.sha256(
            url.encode()
        ).hexdigest()[:14]

        path = os.path.join(
            output_dir,
            digest + item["ext"]
        )

        try:
            with self.session.get(
                url,
                stream=True,
                timeout=(10, 45)
            ) as response:

                if response.status_code in (403, 429):
                    self.disabled.add(provider)
                    return None

                response.raise_for_status()

                size = 0

                with open(path, "wb") as file:

                    for chunk in response.iter_content(65536):

                        if not chunk:
                            continue

                        size += len(chunk)

                        if size > MAX_SIZE:
                            raise RuntimeError("Media too large")

                        file.write(chunk)

            if os.path.getsize(path) < 1024:
                raise RuntimeError("Invalid media")

            if item["media_type"] == "image":

                with Image.open(path) as source:
                    image = source.convert("RGB")

                if min(image.size) < 250:
                    raise RuntimeError("Low resolution")

                image.save(path, format="JPEG", quality=95)

            self.seen.add(url)

            print("Downloaded:", item["title"])
            print("Provider:", provider)
            print("License:", item["license"])

            time.sleep(2)

            return path

        except Exception as error:

            print("Download failed:", error)

            if os.path.exists(path):
                os.remove(path)

            return None

    def find_media(self, keyword, output_dir):

        space_topic = bool(
            self.words(keyword) & SPACE_WORDS
        )

        providers = [
            self.search_wikimedia,
            self.search_openverse
        ]

        if space_topic:
            providers.append(self.search_nasa)

        for search in providers:

            results = search(keyword)

            for item in results[:6]:
                if item.get("source") in self.blocked_sources or item["provider"] == "nasa":
                    continue

                path = self.download(
                    item,
                    output_dir
                )

                if path:

                    return {
                        "media_path": path,
                        "title": item["title"],
                        "media_type": item["media_type"],
                        "provider": item["provider"],
                        "source": item["source"],
                        "license": item["license"],
                        "is_fallback": False,
                        "review_required": (
                            item["provider"] == "nasa"
                        )
                    }

        return None

    def download_scenes(self, scenes, output_dir):

        os.makedirs(output_dir, exist_ok=True)

        manifest = []
        fallback = VisualFallback()

        self.seen.clear()

        fallback_count = 0
        content_count = 0

        print("AutoYou 5.0 Multi-Source Downloader")

        for index, scene in enumerate(scenes):

            result = dict(scene)

            if scene.get("type") == "cta":

                result.update({
                    "media_path": None,
                    "media_type": "cta",
                    "source": None,
                    "license": None,
                    "is_fallback": False
                })

                manifest.append(result)
                continue

            content_count += 1

            keyword = (
                scene.get("visual_keyword")
                or "Amazing Facts"
            )

            print(f"Scene {index + 1}: {keyword}")

            media = self.find_media(
                keyword,
                output_dir
            )

            if media is None:

                fallback_count += 1

                path = os.path.join(
                    output_dir,
                    f"fallback_{index + 1}.jpg"
                )

                fallback.create_visual(
                    keyword,
                    path
                )

                media = {
                    "media_path": path,
                    "media_type": "image",
                    "provider": "local",
                    "source": "Local graphic",
                    "license": "Original graphic",
                    "is_fallback": True,
                    "review_required": False
                }

            result.update(media)
            manifest.append(result)

        ratio = fallback_count / max(1, content_count)

        print("Content scenes:", content_count)
        print("Fallback scenes:", fallback_count)
        print(f"Fallback ratio: {ratio:.0%}")

        if ratio > 0.30:
            print("QUALITY WARNING: Too many fallback graphics")

        if any(
            scene.get("review_required")
            for scene in manifest
        ):
            print("LICENSE WARNING: Manual NASA media review required")

        with open(
            os.path.join(
                output_dir,
                "scene_manifest.json"
            ),
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                manifest,
                file,
                indent=2,
                ensure_ascii=False
            )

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
