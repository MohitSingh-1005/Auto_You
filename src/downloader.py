import os
import re
import time
import hashlib
import tempfile
import requests
import json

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
