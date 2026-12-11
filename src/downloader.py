import os
import re
import time
import hashlib
import tempfile
import requests

from PIL import Image

API_URL = "https://commons.wikimedia.org/w/api.php"

MAX_IMAGES = 8
MAX_CLIPS = 4
MAX_SIZE = 60 * 1024 * 1024

HEADERS = {
    "User-Agent": (
        "AutoYou-MohitSingh/3.0 "
        "(https://github.com/MohitSingh-1005/Auto_You)"
    )
}

ALLOWED_LICENSES = {
    "cc0",
    "cc0 1.0",
    "public domain"
}

BLOCKED_WORDS = {
    "logo", "flag", "banner", "interview",
    "conference", "ceremony", "aircraft",
    "airplane", "watermark", "naca"
}

KEYWORD_MAP = {
    "human heart": [
        "human heart",
        "heart anatomy",
        "cardiac anatomy"
    ],
    "blood cells": [
        "red blood cells",
        "erythrocytes",
        "blood microscopy"
    ],
    "stomach": [
        "human stomach",
        "digestive system",
        "stomach anatomy"
    ],
    "earth": [
        "planet Earth",
        "Earth from space"
    ],
    "venus": [
        "planet Venus",
        "Venus surface"
    ],
    "sun": [
        "solar surface",
        "Sun photosphere"
    ],
    "space": [
        "galaxy",
        "nebula",
        "stars"
    ]
}

STOP_WORDS = {
    "animation", "animated", "flowing",
    "beating", "background", "loop",
    "cinematic", "realistic", "footage",
    "video", "3d", "4k", "hd",
    "high", "quality", "in", "the",
    "with", "and", "of"
}


class VideoDownloader:

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.rate_limited = False
        self.seen = set()

    def build_queries(self, keyword):

        keyword = str(keyword).lower().strip()

        words = re.findall(
            r"[a-z0-9]+", keyword
        )

        clean = [
            word for word in words
            if word not in STOP_WORDS
        ]

        queries = []

        for key, alternatives in KEYWORD_MAP.items():
            if key in keyword:
                queries.extend(alternatives)

        if clean:
            queries.append(" ".join(clean))
            queries.append(" ".join(clean[:2]))

        queries.append(keyword)

        return list(dict.fromkeys(
            q for q in queries if q
        ))[:4]

    def search(self, query, media_type):

        if self.rate_limited:
            return []

        print(f"Searching {media_type}: {query}")

        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": (
                f"{query} filetype:{media_type}"
            ),
            "gsrnamespace": 6,
            "gsrlimit": 20,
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
                print("Search API error:", data["error"])
                return []

            pages = data.get(
                "query", {}
            ).get("pages", {})

            results = []

            for page in pages.values():

                title = page.get("title", "")
                title_words = set(
                    re.findall(
                        r"[a-z0-9]+",
                        title.lower()
                    )
                )

                if title_words & BLOCKED_WORDS:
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

                if license_name not in ALLOWED_LICENSES:
                    continue

                width = item.get("width", 0)
                height = item.get("height", 0)

                if min(width, height) < 250:
                    continue

                mime = item.get("mime", "")

                if media_type == "video":

                    if mime not in (
                        "video/mp4",
                        "video/webm"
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

                    if mime == "image/svg+xml":
                        url = item.get("thumburl", "")
                        ext = ".png"
                    else:
                        url = (
                            item.get("thumburl")
                            or item.get("url", "")
                        )

                        ext = (
                            ".png"
                            if mime == "image/png"
                            else ".jpg"
                        )

                if not url:
                    continue

                media_id = page.get("pageid")

                if media_id in self.seen:
                    continue

                results.append({
                    "id": media_id,
                    "url": url,
                    "ext": ext,
                    "title": title,
                    "license": license_name,
                    "source": item.get(
                        "descriptionurl", ""
                    )
                })

            print(
                f"Found {len(results)} eligible results"
            )

            time.sleep(1)

            return results

        except Exception as error:
            print(f"Search error: {error}")
            return []

    def download(self, item, output_dir):

        if self.rate_limited:
            return None

        digest = hashlib.sha256(
            item["url"].encode()
        ).hexdigest()[:12]

        output = os.path.join(
            output_dir,
            digest + item["ext"]
        )

        try:

            with self.session.get(
                item["url"],
                stream=True,
                timeout=(15, 90)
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

                with open(output, "wb") as file:

                    for chunk in response.iter_content(
                        65536
                    ):

                        if not chunk:
                            continue

                        size += len(chunk)

                        if size > MAX_SIZE:
                            raise RuntimeError(
                                "File too large"
                            )

                        file.write(chunk)

            if os.path.getsize(output) < 1024:
                raise RuntimeError("Empty media file")

            if item["ext"] in (".jpg", ".png"):

                with Image.open(output) as image:
                    image.verify()

            self.seen.add(item["id"])

            print("Downloaded:", item["title"])
            print("License:", item["license"])
            print("Source:", item["source"])

            time.sleep(2)

            return output

        except Exception as error:

            print(f"Download error: {error}")

            if os.path.exists(output):
                os.remove(output)

            return None

    def collect(
        self,
        keywords,
        media_type,
        limit,
        output_dir
    ):

        paths = []

        for keyword in keywords:

            if self.rate_limited:
                break

            found = False

            for query in self.build_queries(keyword):

                if self.rate_limited:
                    break

                results = self.search(
                    query,
                    media_type
                )

                for item in results:

                    if self.rate_limited:
                        break

                    if item["id"] in self.seen:
                        continue

                    path = self.download(
                        item,
                        output_dir
                    )

                    if path:
                        paths.append(path)
                        found = True
                        break

                if found:
                    break

            if len(paths) >= limit:
                break

        return paths

    def download_all(
        self,
        keywords,
        output_dir=None
    ):

        output_dir = (
            output_dir
            or tempfile.mkdtemp(prefix="shorts_")
        )

        os.makedirs(
            output_dir,
            exist_ok=True
        )

        self.seen.clear()

        keywords = [
            str(k).strip()
            for k in keywords
            if str(k).strip()
        ][:8]

        print("=" * 50)
        print("AutoYou 3.0 Visual Downloader")
        print("=" * 50)

        image_paths = self.collect(
            keywords,
            "bitmap",
            MAX_IMAGES,
            output_dir
        )

        video_paths = []

        if not self.rate_limited:

            video_paths = self.collect(
                keywords,
                "video",
                MAX_CLIPS,
                output_dir
            )

        print(f"Downloaded {len(video_paths)} videos")
        print(f"Downloaded {len(image_paths)} images")

        if not video_paths and not image_paths:
            print(
                "No eligible media found. "
                "Local media fallback is needed."
            )

        return video_paths, image_paths
