import os
import time
import requests
import tempfile
import hashlib
import re
from pathlib import Path
from PIL import Image

API_URL = "https://commons.wikimedia.org/w/api.php"

HEADERS = {
    "User-Agent": (
        "AutoYou-MohitSingh/2.0 "
        "(https://github.com/MohitSingh-1005/Auto_You)"
    )
}

MAX_CLIPS = 5
MAX_IMAGES = 8
MAX_FILE_SIZE = 60 * 1024 * 1024

ALLOWED_LICENSES = {
    "cc0",
    "cc0 1.0",
    "public domain"
}

BLOCKED_WORDS = {
    "logo",
    "flag",
    "banner",
    "watermark",
    "interview",
    "conference",
    "meeting",
    "ceremony",
    "airplane",
    "aircraft",
    "headquarters",
    "portrait",
    "document",
    "speech",
    "naca"
}

KEYWORD_MAP = {
    "nasa": "planet earth from space",
    "earth": "planet earth from space",
    "sun": "sun solar surface",
    "venus": "planet venus",
    "mars": "planet mars surface",
    "space": "galaxy nebula stars",
    "moon": "moon lunar surface",
    "jupiter": "planet jupiter",
    "saturn": "planet saturn rings",
    "ocean": "underwater ocean wildlife"
}


class VideoDownloader:

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.rate_limited = False

    def normalize_keywords(self, keywords):

        result = []

        for keyword in keywords:

            keyword = str(keyword).strip()

            if not keyword:
                continue

            keyword = KEYWORD_MAP.get(
                keyword.lower(),
                keyword
            )

            if keyword not in result:
                result.append(keyword)

        return result[:8]

    def is_relevant(self, title, keyword):

        title = title.lower()

        title_words = set(
            re.findall(r"[a-z0-9]+", title)
        )

        if title_words.intersection(BLOCKED_WORDS):
            return False

        query_words = {
            word.lower()
            for word in re.findall(
                r"[a-z0-9]+", keyword.lower()
            )
            if len(word) > 2
            and word not in {
                "the", "from", "with", "and"
            }
        }

        return bool(
            title_words.intersection(query_words)
        )

    def search_media(self, keywords, media_type, limit):

        results = []
        seen = set()

        for keyword in self.normalize_keywords(keywords):

            if self.rate_limited:
                break

            print(f"Searching {media_type}: {keyword}")

            params = {
                "action": "query",
                "generator": "search",
                "gsrsearch": (
                    f"{keyword} filetype:{media_type}"
                ),
                "gsrnamespace": 6,
                "gsrlimit": 12,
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
                    timeout=30
                )

                if response.status_code == 429:
                    self.rate_limited = True
                    print("Wikimedia rate limit reached.")
                    break

                response.raise_for_status()

                pages = response.json().get(
                    "query", {}
                ).get("pages", {})

                candidates = []

                for page in pages.values():

                    title = page.get("title", "")

                    if not self.is_relevant(
                        title, keyword
                    ):
                        continue

                    info = page.get("imageinfo", [])

                    if not info:
                        continue

                    item = info[0]

                    mime = item.get("mime", "")
                    width = item.get("width", 0)
                    height = item.get("height", 0)
                    size = item.get("size", 0)

                    metadata = item.get(
                        "extmetadata", {}
                    )

                    license_name = metadata.get(
                        "LicenseShortName", {}
                    ).get("value", "").strip().lower()

                    if license_name not in ALLOWED_LICENSES:
                        continue

                    if min(width, height) < 360:
                        continue

                    if media_type == "video":

                        if mime not in (
                            "video/webm",
                            "video/mp4"
                        ):
                            continue

                        if size > MAX_FILE_SIZE:
                            continue

                        url = item.get("url", "")

                    else:

                        if mime not in (
                            "image/jpeg",
                            "image/png"
                        ):
                            continue

                        url = (
                            item.get("thumburl")
                            or item.get("url", "")
                        )

                    media_id = page.get("pageid")

                    if not url or media_id in seen:
                        continue

                    candidates.append({
                        "id": media_id,
                        "url": url,
                        "title": title,
                        "width": width,
                        "height": height,
                        "license": license_name,
                        "source": item.get(
                            "descriptionurl", ""
                        )
                    })

                candidates.sort(
                    key=lambda x: (
                        x["width"] * x["height"]
                    ),
                    reverse=True
                )

                for item in candidates[:2]:

                    seen.add(item["id"])
                    results.append(item)

                    if len(results) >= limit:
                        return results

                time.sleep(1)

            except Exception as e:

                print(f"Search error: {e}")

        return results

    def search_clips(self, keywords):

        return self.search_media(
            keywords,
            "video",
            MAX_CLIPS
        )

    def search_images(self, keywords):

        return self.search_media(
            keywords,
            "bitmap",
            MAX_IMAGES
        )

    def download_file(
        self,
        url,
        output_dir,
        prefix
    ):

        if self.rate_limited:
            return None

        ext = Path(
            url.split("?")[0]
        ).suffix.lower()

        if ext not in (
            ".mp4", ".webm",
            ".jpg", ".jpeg", ".png"
        ):
            return None

        file_hash = hashlib.sha256(
            url.encode()
        ).hexdigest()[:12]

        output = os.path.join(
            output_dir,
            f"{prefix}_{file_hash}{ext}"
        )

        try:

            with self.session.get(
                url,
                stream=True,
                timeout=(15, 90)
            ) as response:

                if response.status_code == 429:

                    self.rate_limited = True

                    print(
                        "Rate limit reached. "
                        "Stopping further downloads."
                    )

                    return None

                response.raise_for_status()

                content_type = response.headers.get(
                    "Content-Type", ""
                ).lower()

                if "text/html" in content_type:
                    return None

                downloaded = 0

                with open(output, "wb") as file:

                    for chunk in response.iter_content(
                        chunk_size=65536
                    ):

                        if not chunk:
                            continue

                        downloaded += len(chunk)

                        if downloaded > MAX_FILE_SIZE:
                            raise RuntimeError(
                                "Media file too large"
                            )

                        file.write(chunk)

            if os.path.getsize(output) < 1024:
                raise RuntimeError(
                    "Downloaded file is too small"
                )

            if ext in (".jpg", ".jpeg", ".png"):

                with Image.open(output) as image:
                    image.verify()

            print(f"Downloaded: {output}")

            time.sleep(2)

            return output

        except Exception as e:

            print(f"Download error: {e}")

            if os.path.exists(output):
                os.remove(output)

            return None

    def download_clip(self, clip, output_dir):

        return self.download_file(
            clip["url"],
            output_dir,
            f"clip_{clip['id']}"
        )

    def download_image(self, image, output_dir):

        return self.download_file(
            image["url"],
            output_dir,
            f"img_{image['id']}"
        )

    def download_all(
        self,
        keywords,
        output_dir=None
    ):

        if output_dir is None:

            output_dir = tempfile.mkdtemp(
                prefix="shorts_"
            )

        os.makedirs(
            output_dir,
            exist_ok=True
        )

        print("=" * 50)
        print("AutoYou 2.0 Visual Downloader")
        print("=" * 50)

        video_paths = []
        image_paths = []

        images = self.search_images(keywords)

        for image in images:

            if self.rate_limited:
                break

            path = self.download_image(
                image,
                output_dir
            )

            if path:
                image_paths.append(path)

        if not self.rate_limited:

            clips = self.search_clips(keywords)

            for clip in clips:

                if self.rate_limited:
                    break

                path = self.download_clip(
                    clip,
                    output_dir
                )

                if path:
                    video_paths.append(path)

        print(
            f"Downloaded {len(video_paths)} videos"
        )

        print(
            f"Downloaded {len(image_paths)} images"
        )

        return video_paths, image_paths
