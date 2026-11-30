import os
import re
import sys
import json
import datetime
import time
import traceback
from pathlib import Path
from src.generator import (
    generate_curriculum,
    generate_lesson_content,
    generate_visuals,
    create_video
)
from src.uploader import upload_to_youtube

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)

CONTENT_PLAN_FILE = Path("content_plan.json")
OUTPUT_DIR = Path("output")
LESSONS_PER_RUN = 1
GUMROAD_LINK = "https://jaswanth541.gumroad.com/l/itpnqw"


def get_content_plan():
    if not CONTENT_PLAN_FILE.exists():
        print("📄 content_plan.json not found. Generating new plan...")
        new_plan = generate_curriculum()
        with open(CONTENT_PLAN_FILE, 'w') as f:
            json.dump(new_plan, f, indent=2)
        print(f"✅ New curriculum saved to {CONTENT_PLAN_FILE}")
        return new_plan
    else:
        try:
            with open(CONTENT_PLAN_FILE, 'r') as f:
                plan = json.load(f)
            if not plan.get("lessons") or not isinstance(plan["lessons"], list):
                raise ValueError("⚠️ Invalid or empty lesson plan detected.")
            return plan
        except Exception as e:
            print(f"❌ ERROR loading existing plan: {e}. Regenerating...")
            new_plan = generate_curriculum()
            with open(CONTENT_PLAN_FILE, 'w') as f:
                json.dump(new_plan, f, indent=2)
            return new_plan


def update_content_plan(plan):
    with open(CONTENT_PLAN_FILE, 'w') as f:
        json.dump(plan, f, indent=2)


def text_to_speech_kokoro(text, output_path):
    """Uses Kokoro ONNX for ultra-realistic Michael voice."""
    print("🎤 Converting script to Kokoro Michael voice...")
    from kokoro_onnx import Kokoro
    import soundfile as sf

    kokoro = Kokoro("kokoro-v1.0.onnx", "voices-v1.0.bin")
    wav_path = str(output_path.with_suffix('.wav'))

    try:
        samples, sample_rate = kokoro.create(text, voice="am_michael", speed=1.0, lang="en-us")
        sf.write(wav_path, samples, sample_rate)
        print("✅ Speech generated successfully!")
        return Path(wav_path)
    except Exception as e:
        print(f"❌ Failed to generate Kokoro TTS: {e}")
        raise


def split_text_for_short(text):
    """Splits a 25-30s Short prayer into 2 readable slides with a visual scene change."""
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', text.strip()) if s.strip()]
    if len(sentences) <= 1:
        return [text.strip()]
    mid = len(sentences) // 2
    return [" ".join(sentences[:mid]), " ".join(sentences[mid:])]


def produce_lesson_videos(lesson):
    print(f"\n▶️ Starting production for Lesson: '{lesson['title']}'")
    chapter_safe = re.sub(r'[^\w]', '_', str(lesson['chapter'])).strip('_')
    part_safe = re.sub(r'[^\w]', '_', str(lesson['part'])).strip('_')
    unique_id = f"{datetime.datetime.now().strftime('%Y%m%d')}_{chapter_safe}_{part_safe}"

    lesson_content = generate_lesson_content(lesson['title'])
    thumb_hook = lesson_content.get('thumbnail_hook', lesson['title'][:28])

    print("\n--- Producing Long-Form Video ---")
    long_thumb_path = generate_visuals(
        output_dir=OUTPUT_DIR,
        video_type='long',
        thumbnail_title=thumb_hook
    )

    # Mid-roll urgent CTA (inserted around the 2-minute mark so most viewers hear it)
    mid_cta_slide = {
        "title": "golden sunrise clouds",
        "content": "7-Day Midnight Prayer Guide ($5.99)\n\nTap the link in the DESCRIPTION right below this video (or in our Channel Bio) to download it today!"
    }
    mid_cta_audio = (
        "Before we continue praying, do not let today pass without covering your home in daily scripture. "
        "Right now, you can download our 7-Day Midnight Prayer Guide for just 5 dollars and 99 cents. "
        "Tap the link in the description right below this video, or in our channel bio, to get your copy today. "
        "Now, let us continue in prayer."
    )

    # Outro urgent CTA
    outro_slide = {
        "title": "golden sunrise clouds",
        "content": "AMEN! Type AMEN in the comments & Subscribe.\n\nGet Your 7-Day Midnight Prayer Guide ($5.99) — Tap the Link in the Description Below!"
    }
    outro_audio = (
        "Amen. Do not wait until tomorrow to claim God's peace and protection over your family. "
        "Tap the link in the description right below this video, or in our channel bio, to download your 7-Day Midnight Prayer Guide today. "
        "Type Amen in the comments to receive this blessing, and subscribe to pray with us every morning. May God bless your household."
    )

    # Insert the mid-roll CTA after slide 4 (approx. 1.5 to 2 minutes into the video)
    raw_slides = lesson_content['long_form_slides']
    mid_index = min(4, len(raw_slides) // 2)

    all_slides = raw_slides[:mid_index] + [mid_cta_slide] + raw_slides[mid_index:] + [outro_slide]
    slide_scripts = (
        [s['content'] for s in raw_slides[:mid_index]]
        + [mid_cta_audio]
        + [s['content'] for s in raw_slides[mid_index:]]
        + [outro_audio]
    )

    slide_audio_paths = []
    for i, script in enumerate(slide_scripts):
        audio_path = OUTPUT_DIR / f"audio_slide_{i+1}_{unique_id}.wav"
        wav_path = text_to_speech_kokoro(script, audio_path)
        slide_audio_paths.append(wav_path)

    slide_dir = OUTPUT_DIR / f"slides_long_{unique_id}"
    slide_paths = []
    for i, slide in enumerate(all_slides):
        path = generate_visuals(
            output_dir=slide_dir,
            video_type='long',
            slide_content=slide,
            slide_number=i + 1,
            total_slides=len(all_slides)
        )
        slide_paths.append(path)

    long_video_path = OUTPUT_DIR / f"long_video_{unique_id}.mp4"
    print(f"🎥 Creating long-form video at: {long_video_path}")
    create_video(slide_paths, slide_audio_paths, long_video_path, 'long')

    print("\n--- Producing Short Video ---")
    short_thumb_path = generate_visuals(
        output_dir=OUTPUT_DIR,
        video_type='short',
        thumbnail_title=thumb_hook
    )

    raw_short_prayer = lesson_content.get(
        'short_form_prayer',
        lesson_content.get('short_form_highlight', lesson['title'])
    )
    short_parts = split_text_for_short(raw_short_prayer)
    short_parts[-1] = (
        f"{short_parts[-1]} Type Amen in the comments right now, and tap the link in our channel bio "
        f"for your 7-Day Midnight Prayer Guide today."
    )

    short_slide_dir = OUTPUT_DIR / f"slides_short_{unique_id}"
    short_slide_paths = []
    short_audio_paths = []

    for idx, part_text in enumerate(short_parts):
        s_audio = text_to_speech_kokoro(
            part_text,
            OUTPUT_DIR / f"short_audio_{idx+1}_{unique_id}.wav"
        )
        short_audio_paths.append(s_audio)

        s_visual = generate_visuals(
            output_dir=short_slide_dir,
            video_type='short',
            slide_content={"title": "golden sunrise clouds" if idx == 0 else "starry night sky", "content": part_text},
            slide_number=idx + 1,
            total_slides=len(short_parts)
        )
        short_slide_paths.append(s_visual)

    short_video_path = OUTPUT_DIR / f"short_video_{unique_id}.mp4"
    print(f"🎥 Creating short video at: {short_video_path}")
    create_video(short_slide_paths, short_audio_paths, short_video_path, 'short')

    print("\n📤 Uploading to YouTube with Scheduling...")
    hashtags = lesson_content.get("hashtags", "#MorningPrayer #Psalm91 #ChristianPrayer #DailyPrayer #Faith")

    long_desc = (
        f"{lesson['title']}\n\n"
        f"📖 Download Your 7-Day Midnight Prayer Guide Today ($5.99):\n"
        f"{GUMROAD_LINK}\n\n"
        f"🙏 Type \"AMEN\" in the comments below to claim this blessing over your home and family today.\n"
        f"🔔 Subscribe to join our daily prayer family and never miss your morning and midnight blessings.\n\n"
        f"{hashtags}"
    )
    long_tags = "Morning Prayer, Christian Prayer, Psalm 91, Psalm 23, Midnight Prayer, Daily Prayer, Faith, Blessing, Jesus, " + lesson['title'].replace(" ", ", ")

    # Calculate exact schedule times (UTC — 09:00 UTC = 4:00 AM EST / 2:30 PM IST)
    now_utc = datetime.datetime.utcnow()
    target_utc = now_utc.replace(hour=9, minute=0, second=0, microsecond=0)
    if target_utc < now_utc:
        target_utc += datetime.timedelta(days=1)

    long_publish_at = target_utc.strftime('%Y-%m-%dT%H:%M:%S.000Z')
    short_publish_at = (target_utc + datetime.timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%S.000Z')

    long_video_id = upload_to_youtube(
        long_video_path,
        lesson['title'],
        long_desc,
        long_tags,
        long_thumb_path,
        publish_at=long_publish_at
    )

    if long_video_id:
        print("⏳ Waiting 30 seconds before uploading the short...")
        time.sleep(30)

        short_title = f"{lesson['title'][:78].rstrip()} 🙏 #Shorts #Prayer"
        short_desc = (
            f"{raw_short_prayer}\n\n"
            f"📖 7-Day Midnight Prayer Guide ($5.99) — Tap the link in our Channel Bio or here:\n"
            f"{GUMROAD_LINK}\n\n"
            f"🙏 Type \"AMEN\" in the comments to receive this blessing!\n\n"
            f"{hashtags} #Shorts"
        )
        upload_to_youtube(
            short_video_path,
            short_title.strip(),
            short_desc,
            "Shorts,Morning Prayer,Christian Prayer,Psalm 91,Daily Prayer,Faith,Jesus",
            short_thumb_path,
            publish_at=short_publish_at
        )
        return long_video_id
    return None


def main():
    print("🚀 Starting Autonomous Channel Generator")
    print(f"📁 Current working dir: {os.getcwd()}")
    print(f"📁 OUTPUT_DIR: {OUTPUT_DIR.resolve()}")

    try:
        OUTPUT_DIR.mkdir(exist_ok=True)
        plan = get_content_plan()
        pending = [(i, lesson) for i, lesson in enumerate(plan['lessons']) if lesson['status'] == 'pending']

        if not pending:
            print("🎉 All lessons produced! Generating new content plan to restart from scratch...")
            previous_titles = [lesson['title'] for lesson in plan['lessons']]
            new_plan = generate_curriculum(previous_titles=previous_titles)
            update_content_plan(new_plan)
            plan = new_plan
            pending = [(i, lesson) for i, lesson in enumerate(new_plan['lessons']) if lesson['status'] == 'pending']
            if not pending:
                return

        failed_lessons = []
        for lesson_index, lesson in pending[:LESSONS_PER_RUN]:
            try:
                video_id = produce_lesson_videos(lesson)
                if video_id:
                    for original_lesson in plan['lessons']:
                        if original_lesson['title'].strip().lower() == lesson['title'].strip().lower():
                            original_lesson['status'] = 'complete'
                            original_lesson['youtube_id'] = video_id
                            print(f"✅ Completed lesson: {lesson['title']}")
                            break
                else:
                    print(f"❌ Upload failed (no video ID returned): {lesson['title']}")
                    failed_lessons.append(lesson['title'])
            except Exception as e:
                print(f"❌ Failed producing lesson: {lesson['title']}")
                traceback.print_exc()
                failed_lessons.append(lesson['title'])
            finally:
                update_content_plan(plan)
                print("📦 Content plan saved.")

        if failed_lessons:
            print(f"\n❌ PIPELINE FAILED — {len(failed_lessons)} lesson(s) did not complete")
            sys.exit(1)

    except Exception as e:
        print(f"❌ CRITICAL ERROR IN PIPELINE: {e}")
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
