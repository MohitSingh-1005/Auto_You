import os
import requests
import tempfile
import hashlib
from pathlib import Path

API_URL = "https://commons.wikimedia.org/w/api.php"

HEADERS = {
    "User-Agent": "AutoYou-MohitSingh/1.0 (Wikimedia Commons media downloader)"
}

MAX_CLIPS = 10
MAX_IMAGES = 8


class VideoDownloader:

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)

    def search_media(self, keywords, media_type, limit):
        results = []
        seen = set()

        for keyword in keywords:
            params = {
                "action": "query",
                "generator": "search",
                "gsrsearch": f"{keyword} filetype:{media_type}",
                "gsrnamespace": 6,
                "gsrlimit": 15,
                "prop": "imageinfo",
                "iiprop": "url|mime|size|extmetadata",
                "format": "json"
            }

            try:
                response = self.session.get(
                    API_URL, params=params, timeout=30
                )
                response.raise_for_status()

                pages = response.json().get(
                    "query", {}
                ).get("pages", {})

                for page in pages.values():
                    info = page.get("imageinfo", [])

                    if not info:
                        continue

                    item = info[0]
                    url = item.get("url", "")
                    mime = item.get("mime", "")

                    metadata = item.get("extmetadata", {})
                    license_name = metadata.get(
                        "LicenseShortName", {}
                    ).get("value", "").lower()

                    if license_name not in (
                        "cc0", "cc0 1.0", "public domain"
                    ):
                        continue

                    if media_type == "video":
                        if mime not in ("video/webm", "video/mp4"):
                            continue
                    else:
                        if mime not in ("image/jpeg", "image/png"):
                            continue

                    if not url or url in seen:
                        continue

                    seen.add(url)

                    results.append({
                        "id": page["pageid"],
                        "url": url,
                        "width": item.get("width", 0),
                        "height": item.get("height", 0),
                        "duration": 10
                    })

                    if len(results) >= limit:
                        return results

            except Exception as e:
                print(f"Search failed: {e}")

        return results

    def search_clips(self, keywords):
        return self.search_media(
            keywords, "video", MAX_CLIPS
        )

    def search_images(self, keywords):
        return self.search_media(
            keywords, "bitmap", MAX_IMAGES
        )

    def download_file(self, url, output_dir, prefix):
        ext = Path(url.split("?")[0]).suffix or ".mp4"
        file_hash = hashlib.md5(
            url.encode()
        ).hexdigest()[:12]

        output = os.path.join(
            output_dir, f"{prefix}_{file_hash}{ext}"
        )

        try:
            response = self.session.get(
                url, stream=True, timeout=120
            )
            response.raise_for_status()

            with open(output, "wb") as file:
                for chunk in response.iter_content(8192):
                    file.write(chunk)

            return output

        except Exception as e:
            print(f"Download failed: {e}")
            return None

    def download_clip(self, clip, output_dir):
        return self.download_file(
            clip["url"], output_dir, f"clip_{clip['id']}"
        )

    def download_image(self, image, output_dir):
        return self.download_file(
            image["url"], output_dir, f"img_{image['id']}"
        )

    def download_all(self, keywords, output_dir=None):

        if output_dir is None:
            output_dir = tempfile.mkdtemp(prefix="shorts_")

        os.makedirs(output_dir, exist_ok=True)

        print("Searching Wikimedia Commons...")

        clips = self.search_clips(keywords)
        images = self.search_images(keywords)

        video_paths = []
        image_paths = []

        for clip in clips:
            path = self.download_clip(clip, output_dir)
            if path:
                video_paths.append(path)

        for image in images:
            path = self.download_image(image, output_dir)
            if path:
                image_paths.append(path)

        print(f"Downloaded {len(video_paths)} videos")
        print(f"Downloaded {len(image_paths)} images")

        return video_paths, image_paths
