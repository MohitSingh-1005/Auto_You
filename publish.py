import json
import os
from src.uploader import YouTubeUploader

with open('output/metadata.json', encoding='utf-8') as f:
    metadata = json.load(f)
quality = metadata['quality']
if not (quality['approved'] and quality['technical_pass'] and quality['ai_verified'] and quality['score'] >= 9 and not quality.get('bad_scenes')):
    raise SystemExit('Upload blocked by quality gate')
if any(s.get('review_required') or s.get('is_fallback') for s in metadata['scenes']):
    raise SystemExit('Upload blocked by media gate')
YouTubeUploader().upload('output/final_short.mp4', metadata['title'][:100], metadata['description'][:5000], metadata['tags'], visibility=os.environ.get('YT_VISIBILITY', 'private'))
