import os
import json
import time
import random
import requests
from io import BytesIO
from google import genai
from moviepy.editor import (
    AudioFileClip,
    VideoFileClip,
    ImageClip,
    ColorClip,
    CompositeVideoClip,
    concatenate_videoclips,
    vfx
)
from moviepy.config import change_settings
from PIL import Image, ImageDraw, ImageFont, ImageOps
from pathlib import Path

ASSETS_PATH = Path("assets")
FONT_FILE = ASSETS_PATH / "fonts/arial.ttf"
OUTPUT_DIR = Path("output")

if os.name == 'posix':
    change_settings({"IMAGEMAGICK_BINARY": "/usr/bin/convert"})

# Primary model first, followed by reliable fallbacks if Google servers are overloaded
GEMINI_MODELS = [
    'gemini-3.5-flash-lite',
    'gemini-4-hydrogen',
    'gemini-3.8-flash',
    'gemini-3.6-flash'
]

# Pure nature queries to guarantee no people or crowds appear
SAFE_NATURE_QUERIES = [
    "starry night sky",
    "golden sunrise clouds",
    "peaceful ocean waves",
    "misty forest",
    "nebula galaxy",
    "calm mountain lake",
    "flowing waterfall",
    "sunset sky",
    "northern lights"
]

THUMBNAIL_IMAGE_QUERIES = [
    "golden sunrise rays clouds",
    "dramatic sunlight clouds sky",
    "sunbeams through clouds nature",
    "golden sunset sky clouds",
    "bright morning sunrise mountain"
]


def call_gemini_with_fallback(client, prompt, task_name="Request"):
    """Tries each model with retries before falling back to the next available model."""
    last_error = None
    for model_name in GEMINI_MODELS:
        for attempt in range(1, 3):  # 2 attempts per model
            try:
                print(f"🤖 Calling {model_name} for {task_name} (Attempt {attempt}/2)...")
                response = client.models.generate_content(model=model_name, contents=prompt)
                json_string = response.text.strip().replace("```json", "").replace("```", "")
                return json.loads(json_string)
            except Exception as e:
                last_error = e
                print(f"⚠️ {model_name} failed on {task_name} (Attempt {attempt}/2): {e}")
                if attempt < 2:
                    print("⏳ Waiting 15 seconds before retrying...")
                    time.sleep(15)
        print(f"🔄 Switching away from {model_name} due to repeated errors...")
    raise last_error


def generate_curriculum(previous_titles=None):
    print("🤖 Generating a new Christian prayer curriculum...")
    client = genai.Client(
        api_key=os.environ["GOOGLE_API_KEY"],
        http_options={'timeout': 60000}
    )
    history = ""
    if previous_titles:
        formatted = "\n".join([f"{i+1}. {t}" for i, t in enumerate(previous_titles)])
        history = f"The following lessons have already been created:\n{formatted}\n\nPlease continue from where this series left off.\n"

    prompt = f"""
    You are an expert Christian devotional writer and YouTube strategist targeting a US/UK Christian audience aged 55+.
    Generate a curriculum for a YouTube series focused on daily Christian prayers, Psalms, morning blessings, and midnight protection prayers.
    {history}

    CRITICAL INSTRUCTION - EVERY SINGLE TITLE MUST INCLUDE A CLEAR BIBLICAL / CHRISTIAN ANCHOR:
    Every title MUST explicitly include at least one of these words: "Psalm 91", "Psalm 23", "Jesus", "God", "Morning Prayer", or "Midnight Prayer".
    This is mandatory so YouTube suggests the videos to Christian prayer viewers and NOT astrology or New Age channels.

    Examples of GREAT titles:
- "Psalm 91 Morning Prayer Before 7AM for Protection & Peace"
- "Pray This Psalm 23 Prayer to God Before You Start Your Day"
- "Powerful Midnight Prayer to Jesus to Break Every Delay & Fear"
- "Morning Prayer for God's Provision, Healing & Family Protection"

    Respond with ONLY a valid JSON object. The object must contain a key "lessons" which is a list of 20 lesson objects.
    Each lesson object must have these keys: "chapter", "part", "title", "status" (defaulted to "pending"), and "youtube_id" (defaulted to null).
    """
    return call_gemini_with_fallback(client, prompt, task_name="Curriculum")


def generate_lesson_content(lesson_title):
    client = genai.Client(
        api_key=os.environ["GOOGLE_API_KEY"],
        http_options={'timeout': 60000}
    )
    prompt = f"""
    Write a warm, deeply comforting Christian prayer script for the video titled: "{lesson_title}".
    Target audience: US/UK Christian viewers aged 55+.

    CRITICAL INSTRUCTIONS:
1. "thumbnail_hook": EXACTLY 3 to 4 powerful, punchy UPPERCASE words for the thumbnail image (e.g., "PSALM 91 PROTECTION", "PRAY BEFORE 7AM", "GOD'S MORNING PEACE"). Do not exceed 4 words.
2. "long_form_slides": A list of exactly 10 to 12 slide objects.
  - Slide 1 MUST jump STRAIGHT into the prayer immediately (e.g., "Heavenly Father, as I rise this morning, I place my day into Your hands..."). NO "Welcome to today's video" or robotic intro.
  - Each slide's "content" must be 60 to 85 words so it is warm, unhurried, and easy to read on screen.
  - Each slide's "title" MUST be a 1-2 word pure nature VIDEO query (e.g., "sunrise", "ocean", "forest", "stars", "waterfall"). NO PEOPLE, NO FACES, NO CHURCHES.
3. "short_form_prayer": A complete, heartfelt 3 to 4 sentence standalone Christian prayer (55 to 75 words total, around 25 seconds spoken) that starts immediately with "Heavenly Father..." or "Lord Jesus...". Do NOT just repeat the title.
4. "hashtags": A string of 5-7 relevant, space-separated Christian prayer hashtags (e.g., "#MorningPrayer #Psalm91 #ChristianPrayer #DailyPrayer #Faith").

    Return ONLY valid JSON with keys: "thumbnail_hook", "long_form_slides", "short_form_prayer", "hashtags".
    """
    return call_gemini_with_fallback(client, prompt, task_name="Lesson Script")


def get_pixabay_video(query):
    pixabay_api_key = os.getenv("PEXELS_API_KEY")
    if not pixabay_api_key:
        return None

    q_lower = str(query).lower()
    if any(word in q_lower for word in ["prayer", "daily", "amen", "god", "jesus", "bible", "psalm", "church"]):
        clean_query = random.choice(SAFE_NATURE_QUERIES)
    else:
        clean_query = f"{query} nature"

    safe_query = requests.utils.quote(clean_query)
    try:
        url = f"https://pixabay.com/api/videos/?key={pixabay_api_key}&q={safe_query}&video_type=film&category=nature"
        res = requests.get(url, timeout=20).json()
        hits = res.get('hits', [])
        if not hits:
            fallback_q = requests.utils.quote(random.choice(SAFE_NATURE_QUERIES))
            url = f"https://pixabay.com/api/videos/?key={pixabay_api_key}&q={fallback_q}&video_type=film&category=nature"
            hits = requests.get(url, timeout=20).json().get('hits', [])

        if hits:
            chosen_hit = random.choice(hits[:10])
            video_url = chosen_hit['videos']['medium']['url']
            vid_data = requests.get(video_url, timeout=30)
            path = OUTPUT_DIR / f"bg_{random.randint(10000,99999)}.mp4"
            with open(path, 'wb') as f:
                f.write(vid_data.content)
            return str(path)
    except Exception as e:
        print(f"❌ Failed to fetch video for {clean_query}: {e}")
    return None


def get_pixabay_thumbnail_bg(width, height):
    """Fetches a bright, cinematic nature photo from Pixabay for high-CTR thumbnails."""
    pixabay_api_key = os.getenv("PEXELS_API_KEY")
    if pixabay_api_key:
        try:
            query = requests.utils.quote(random.choice(THUMBNAIL_IMAGE_QUERIES))
            orientation = "horizontal" if width > height else "vertical"
            url = f"https://pixabay.com/api/?key={pixabay_api_key}&q={query}&image_type=photo&orientation={orientation}&category=nature&safesearch=true"
            res = requests.get(url, timeout=15).json()
            hits = res.get('hits', [])
            if hits:
                img_url = random.choice(hits[:10])['largeImageURL']
                img_res = requests.get(img_url, timeout=20)
                img = Image.open(BytesIO(img_res.content)).convert('RGBA')
                img = ImageOps.fit(img, (width, height))
                # Subtle dark overlay so bright white/gold text pops
                dark_tint = Image.new('RGBA', (width, height), (0, 0, 0, 105))
                return Image.alpha_composite(img, dark_tint)
        except Exception as e:
            print(f"⚠️ Thumbnail photo fetch failed, using fallback gradient: {e}")

    # Fallback warm dark navy background if API fails
    return Image.new('RGBA', (width, height), color=(18, 24, 42, 255))


def load_font(size):
    try:
        return ImageFont.truetype(str(FONT_FILE), size)
    except IOError:
        return ImageFont.load_default()


def generate_visuals(output_dir, video_type, slide_content=None, thumbnail_title=None, slide_number=0, total_slides=0):
    output_dir.mkdir(exist_ok=True, parents=True)
    is_thumbnail = thumbnail_title is not None
    width, height = (1280, 720) if video_type == 'long' else (720, 1280)

    if is_thumbnail:
        bg_image = get_pixabay_thumbnail_bg(width, height)
        draw = ImageDraw.Draw(bg_image)

        hook_words = str(thumbnail_title).upper().split()[:4]
        if len(hook_words) <= 2:
            lines = [" ".join(hook_words)]
        else:
            mid = len(hook_words) // 2
            lines = [" ".join(hook_words[:mid]), " ".join(hook_words[mid:])]

        font_size = 110 if video_type == 'long' else 92
        thumb_font = load_font(font_size)

        # Auto-shrink font slightly if a line is wider than 86% of canvas
        while font_size > 56 and any(draw.textbbox((0, 0), ln, font=thumb_font)[2] > width * 0.86 for ln in lines):
            font_size -= 6
            thumb_font = load_font(font_size)

        line_height = thumb_font.getbbox("A")[3] + 28
        total_text_h = len(lines) * line_height
        # Position slightly above center so bottom-right duration badge never covers text
        y_text = (height * 0.44) - (total_text_h / 2)

        for idx, line in enumerate(lines):
            bbox = draw.textbbox((0, 0), line, font=thumb_font)
            x = (width - (bbox[2] - bbox[0])) / 2
            fill_color = (255, 255, 255) if idx == 0 else (255, 215, 0)  # White top, Gold bottom
            draw.text(
                (x, y_text),
                line,
                font=thumb_font,
                fill=fill_color,
                stroke_width=8,
                stroke_fill=(0, 0, 0)
            )
            y_text += line_height

        thumb_path = output_dir / f"thumb_{video_type}.jpg"
        bg_image.convert("RGB").save(thumb_path, quality=92)
        return str(thumb_path)

    # Regular video slide overlay (larger, cleaner font for 55+ viewers)
    title = slide_content.get("title", "sunrise")
    bg_image = Image.new('RGBA', (width, height), color=(0, 0, 0, 0))
    draw = ImageDraw.Draw(bg_image)

    content_font = load_font(44 if video_type == 'long' else 48)
    content = slide_content.get("content", "")
    words = content.split()
    lines, current_line = [], ""

    for word in words:
        test_line = f"{current_line} {word}".strip()
        if draw.textbbox((0, 0), test_line, font=content_font)[2] < width * 0.84:
            current_line = test_line
        else:
            lines.append(current_line)
            current_line = word
    lines.append(current_line)

    line_height = content_font.getbbox("A")[3] + 18
    total_h = len(lines) * line_height
    y_text = (height - total_h) / 2

    # Soft translucent dark backdrop behind text for effortless readability
    pad_x, pad_y = 40, 30
    box_top = max(20, int(y_text - pad_y))
    box_bottom = min(height - 20, int(y_text + total_h + pad_y))
    draw.rounded_rectangle(
        [int(width * 0.05), box_top, int(width * 0.95), box_bottom],
        radius=24,
        fill=(0, 0, 0, 125)
    )

    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=content_font)
        x = (width - (bbox[2] - bbox[0])) / 2
        draw.text((x, y_text), line, font=content_font, fill=(255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0))
        y_text += line_height

    text_overlay_path = output_dir / f"overlay_{slide_number}.png"
    bg_image.save(text_overlay_path)

    return {"text_image": str(text_overlay_path), "bg_video": get_pixabay_video(title)}


def create_video(slide_data, audio_paths, output_path, video_type, thumbnail_path=None):
    print(f"🎬 Assembling cinematic {video_type} video...")
    image_clips = []
    canvas_size = (1280, 720) if video_type == 'long' else (720, 1280)

    # No static thumbnail flash at 0:00 — start moving visuals & voiceover immediately
    for i, (visuals, audio_path) in enumerate(zip(slide_data, audio_paths)):
        audio_clip = AudioFileClip(str(audio_path))
        duration = audio_clip.duration + 0.4

        if visuals['bg_video']:
            bg_clip = VideoFileClip(visuals['bg_video']).without_audio()
            if video_type == 'long':
                bg_clip = bg_clip.resize(height=720)
            else:
                bg_clip = bg_clip.resize(height=1280)

            if bg_clip.duration < duration:
                bg_clip = bg_clip.fx(vfx.loop, duration=duration)
            else:
                bg_clip = bg_clip.subclip(0, duration)
        else:
            bg_clip = ColorClip(size=canvas_size, color=(12, 17, 29), duration=duration)

        txt_clip = ImageClip(visuals['text_image']).set_duration(duration)
        slide_clip = CompositeVideoClip(
            [bg_clip.set_position("center"), txt_clip],
            size=canvas_size
        ).set_audio(audio_clip)

        # Keep first slide instant (no fade-in black screen at 0:00)
        if i > 0:
            slide_clip = slide_clip.fadein(0.4)
        slide_clip = slide_clip.fadeout(0.4)
        image_clips.append(slide_clip)

    final_video = concatenate_videoclips(image_clips, method="compose")
    final_video.write_videofile(
        str(output_path),
        fps=15,
        codec="libx264",
        audio_codec="aac",
        preset="ultrafast",
        threads=4,
        ffmpeg_params=["-y"]
    )
