import os
import time
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


def get_youtube_service():
    """Authenticates, refreshes token if needed, and returns the YouTube Data API service."""
    creds = Credentials.from_authorized_user_file('token.json')
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build('youtube', 'v3', credentials=creds)


def clean_tags(tags_str, max_total_chars=450):
    """Cleans whitespace and enforces YouTube's 500-char tag limit to prevent API crashes."""
    raw_tags = [t.strip() for t in str(tags_str).split(',') if t.strip()]
    cleaned = []
    total_len = 0
    for tag in raw_tags:
        if len(tag) > 30:
            continue
        if total_len + len(tag) + 1 > max_total_chars:
            break
        cleaned.append(tag)
        total_len += len(tag) + 1
    return cleaned


def upload_to_youtube(video_path, title, description, tags, thumbnail_path=None, publish_at=None):
    """Uploads video to YouTube with US/UK English targeting, scheduling, and custom thumbnail."""
    youtube = get_youtube_service()
    safe_title = str(title).strip()[:100]  # YouTube API strictly rejects titles > 100 chars
    is_short = "#shorts" in safe_title.lower() or "shorts" in str(tags).lower()

    privacy = 'private' if publish_at else 'public'

    status_obj = {
        'privacyStatus': privacy,
        'selfDeclaredMadeForKids': False
    }

    if publish_at:
        status_obj['publishAt'] = publish_at
        print(f"⏰ Scheduling video to go public at: {publish_at} (UTC)")

    body = {
        'snippet': {
            'title': safe_title,
            'description': description,
            'tags': clean_tags(tags),
            'categoryId': '22',  # People & Blogs
            'defaultLanguage': 'en',
            'defaultAudioLanguage': 'en'
        },
        'status': status_obj
    }

    media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True, mimetype='video/mp4')
    request = youtube.videos().insert(part=','.join(body.keys()), body=body, media_body=media)

    print(f"⏳ Uploading video: {safe_title}")
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"   Uploaded {int(status.progress() * 100)}%")

    video_id = response.get('id')
    print(f"✅ Upload Complete! Video ID: {video_id}")

    if thumbnail_path and os.path.exists(thumbnail_path):
        if is_short:
            print("⚠️ Skipping custom thumbnail upload for Shorts (Blocked by YouTube API).")
        else:
            print("🖼️ Attempting to set custom thumbnail via API...")
            try:
                youtube.thumbnails().set(
                    videoId=video_id,
                    media_body=MediaFileUpload(str(thumbnail_path))
                ).execute()
                print("✅ Custom thumbnail uploaded successfully!")
            except Exception as e:
                print(f"❌ Thumbnail upload failed (Often requires Phone Verification): {e}")

    return video_id
