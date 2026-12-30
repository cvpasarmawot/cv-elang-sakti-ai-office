#!/usr/bin/env python3
"""
=========================================================================
CV ELANG SAKTI — AGEN VIDEO OTOMATIS (STORYBOOK 2D 60-90 DETIK)
Render Full HD 1080x1920 (9:16), Multi-Suara Indonesia (Edge-TTS),
Animasi Kamera 2D (Zoom/Pan), Subtitle Otomatis, BGM, & Upload GDrive
=========================================================================
"""

import asyncio
import json
import math
import os
import random
import subprocess
import sys
import textwrap
import time
import urllib.parse
import wave
from pathlib import Path

import edge_tts
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont

WORK_DIR = Path("build_video")
ASSETS_DIR = WORK_DIR / "assets"
BGM_DIR = Path("video_engine/bgm")
OUTPUT_MP4 = WORK_DIR / "final_storybook.mp4"

# Suara Neural Bahasa Indonesia (Gratis Tanpa Batas via Edge-TTS)
VOICES_ID = {
    "male": ["id-ID-ArdiNeural"],
    "female": ["id-ID-GadisNeural"],
}


def run_cmd(cmd):
    print(f"[CMD] {' '.join(cmd)}")
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        print(proc.stderr[-1500:])
        raise RuntimeError(f"Command gagal ({proc.returncode}): {' '.join(cmd[:4])}")
    return proc.stdout.strip()


def get_duration(media_path: Path) -> float:
    out = run_cmd([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ])
    try:
        return max(0.3, float(out))
    except ValueError:
        return 3.0


def format_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    cs = int(round((seconds - math.floor(seconds)) * 100))
    if cs >= 100:
        secs += 1
        cs = 0
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"


def escape_ass(text: str) -> str:
    text = str(text or "").replace("\\", "").replace("{", "(").replace("}", ")")
    return text.strip()


# -------------------------------------------------------------------------
# 1. GENERATOR ILUSTRASI 2D (Auto-Failover: HuggingFace -> Pollinations -> Fallback)
# -------------------------------------------------------------------------
def generate_scene_image(prompt: str, style: str, out_path: Path, scene_idx: int, title: str):
    full_prompt = (
        f"{style}, 2D illustrated storybook art, vibrant clean anime-lofi vector style, "
        f"expressive cinematic lighting, vertical 9:16 composition, no text, no watermark. "
        f"Scene: {prompt}"
    )

    hf_key = os.environ.get("HF_API_KEY", "").strip()

    # Percobaan 1: Hugging Face FLUX.1-schnell (jika HF_API_KEY tersedia)
    if hf_key:
        try:
            print(f"[IMG {scene_idx}] Mencoba HuggingFace FLUX.1-schnell...")
            r = requests.post(
                "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell",
                headers={"Authorization": f"Bearer {hf_key}"},
                json={"inputs": full_prompt, "parameters": {"width": 768, "height": 1344}},
                timeout=90,
            )
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                out_path.write_bytes(r.content)
                validate_and_normalize_image(out_path)
                print(f"[IMG {scene_idx}] Sukses via HuggingFace FLUX!")
                return
            print(f"[IMG {scene_idx}] HF status {r.status_code}, beralih ke Pollinations...")
        except Exception as e:
            print(f"[IMG {scene_idx}] HF error ({e}), beralih ke Pollinations...")

    # Percobaan 2: Pollinations.ai (100% Gratis Tanpa API Key)
    encoded = urllib.parse.quote(full_prompt[:900], safe="")
    seed = random.randint(1000, 999999)
    for model_name in ["flux", "turbo"]:
        try:
            url = (
                f"https://image.pollinations.ai/prompt/{encoded}"
                f"?width=768&height=1344&model={model_name}&nologo=true&seed={seed}"
            )
            print(f"[IMG {scene_idx}] Mengunduh ilustrasi 2D via Pollinations ({model_name})...")
            r = requests.get(url, timeout=90)
            if r.status_code == 200 and len(r.content) > 10000:
                out_path.write_bytes(r.content)
                validate_and_normalize_image(out_path)
                print(f"[IMG {scene_idx}] Sukses via Pollinations ({model_name})!")
                return
        except Exception as e:
            print(f"[IMG {scene_idx}] Pollinations ({model_name}) gagal: {e}")
        time.sleep(2)

    # Percobaan 3: Fallback Ilustrasi 2D Gradien Lokal (agar render tidak pernah gagal)
    print(f"[IMG {scene_idx}] Memakai fallback canvas 2D lokal...")
    create_fallback_image(out_path, scene_idx, title)


def validate_and_normalize_image(img_path: Path):
    """Pastikan gambar valid dan berasio 9:16 (1080x1920)."""
    with Image.open(img_path) as im:
        im = im.convert("RGB")
        target_ratio = 9 / 16
        w, h = im.size
        cur_ratio = w / h
        if cur_ratio > target_ratio:
            new_w = int(h * target_ratio)
            left = (w - new_w) // 2
            im = im.crop((left, 0, left + new_w, h))
        else:
            new_h = int(w / target_ratio)
            top = (h - new_h) // 2
            im = im.crop((0, top, w, top + new_h))
        im = im.resize((1080, 1920), Image.Resampling.LANCZOS)
        im.save(img_path, format="PNG")


def create_fallback_image(out_path: Path, scene_idx: int, title: str):
    palettes = [
        ((24, 36, 74), (82, 134, 196)),
        ((46, 26, 71), (192, 108, 132)),
        ((18, 52, 59), (74, 158, 154)),
        ((64, 36, 24), (218, 148, 86)),
    ]
    c1, c2 = palettes[scene_idx % len(palettes)]
    img = Image.new("RGB", (1080, 1920))
    draw = ImageDraw.Draw(img)
    for y in range(1920):
        t = y / 1920.0
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (1080, y)], fill=(r, g, b))
    # Elemen dekorasi bokeh/bintang
    for _ in range(35):
        bx = random.randint(40, 1040)
        by = random.randint(80, 1200)
        br = random.randint(8, 36)
        draw.ellipse((bx - br, by - br, bx + br, by + br), outline=(255, 255, 255), width=2)
    img.save(out_path, format="PNG")


# -------------------------------------------------------------------------
# 2. VOICE-OVER MULTI-TOKOH INDONESIA (EDGE-TTS)
# -------------------------------------------------------------------------
async def synth_line(text: str, voice: str, pitch: str, rate: str, out_mp3: Path):
    clean = str(text or "").strip()
    if not clean:
        clean = "..."
    comm = edge_tts.Communicate(clean, voice=voice, rate=rate, pitch=pitch)
    await comm.save(str(out_mp3))


def assign_voice(speaker: str, gender: str, speaker_map: dict):
    key = (speaker or "narator").strip().lower()
    if key in speaker_map:
        return speaker_map[key]

    g = (gender or "").strip().lower()
    if g in ("male", "pria", "laki-laki", "cowok", "m"):
        voice = VOICES_ID["male"][0]
    elif g in ("female", "wanita", "perempuan", "cewek", "f"):
        voice = VOICES_ID["female"][0]
    else:
        # Bergantian agar suara tokoh berbeda
        voice = VOICES_ID["female"][0] if len(speaker_map) % 2 == 0 else VOICES_ID["male"][0]

    # Sedikit variasi pitch jika ada >2 karakter dengan gender sama
    same_voice_count = sum(1 for v in speaker_map.values() if v[0] == voice)
    pitches = ["+0Hz", "+5Hz", "-5Hz", "+8Hz"]
    pitch = pitches[same_voice_count % len(pitches)]
    speaker_map[key] = (voice, pitch)
    return speaker_map[key]


def build_scene_audio_and_subs(scene: dict, scene_idx: int, speaker_map: dict, rate: str = "+0%"):
    dialogues = scene.get("dialogues") or []
    if not dialogues:
        dialogues = [{"speaker": "Narator", "gender": "female", "text": scene.get("narration", "...")}]

    line_files = []
    sub_entries = []  # list of (start_rel, end_rel, speaker, text)
    cursor = 0.25

    # Buat jeda awal 0.25s
    intro_sil = ASSETS_DIR / f"s{scene_idx}_sil_start.wav"
    run_cmd(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "0.25", str(intro_sil)])
    line_files.append(intro_sil)

    for li, dlg in enumerate(dialogues):
        text = str(dlg.get("text", "")).strip()
        if not text:
            continue
        speaker = str(dlg.get("speaker", "Narator")).strip()
        gender = str(dlg.get("gender", "")).strip()
        voice, pitch = assign_voice(speaker, gender, speaker_map)

        raw_mp3 = ASSETS_DIR / f"s{scene_idx}_l{li}.mp3"
        norm_wav = ASSETS_DIR / f"s{scene_idx}_l{li}.wav"
        asyncio.run(synth_line(text, voice, pitch, rate, raw_mp3))
        run_cmd(["ffmpeg", "-y", "-i", str(raw_mp3), "-ar", "44100", "-ac", "2", str(norm_wav)])

        dur = get_duration(norm_wav)
        sub_entries.append((cursor, cursor + dur, speaker, text))
        cursor += dur
        line_files.append(norm_wav)

        # Jeda antar kalimat 0.30s
        gap_wav = ASSETS_DIR / f"s{scene_idx}_gap_{li}.wav"
        run_cmd(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "0.30", str(gap_wav)])
        line_files.append(gap_wav)
        cursor += 0.30

    # Gabungkan semua baris audio dalam scene
    concat_txt = ASSETS_DIR / f"s{scene_idx}_audio_list.txt"
    concat_txt.write_text("\n".join(f"file '{p.resolve()}'" for p in line_files), encoding="utf-8")
    scene_audio = ASSETS_DIR / f"scene_{scene_idx}_audio.wav"
    run_cmd(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c:a", "pcm_s16le", str(scene_audio)])

    total_dur = get_duration(scene_audio)
    return scene_audio, total_dur, sub_entries


# -------------------------------------------------------------------------
# 3. RENDER ANIMASI KAMERA 2D PER SCENE (FFMPEG ZOOMPAN)
# -------------------------------------------------------------------------
def render_scene_video(img_path: Path, duration: float, motion: str, out_mp4: Path):
    fps = 30
    frames = max(30, int(math.ceil(duration * fps)))
    m = (motion or "zoom_in").strip().lower()

    if "out" in m:
        zp = (
            f"zoompan=z='if(lte(on\\,1)\\,1.16\\,max(1.0\\,zoom-0.0007))':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps={fps}"
        )
    elif "left" in m:
        zp = (
            f"zoompan=z='1.14':"
            f"x='(iw-iw/zoom)*(1-on/max(1\\,{frames}))':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps={fps}"
        )
    elif "right" in m:
        zp = (
            f"zoompan=z='1.14':"
            f"x='(iw-iw/zoom)*(on/max(1\\,{frames}))':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps={fps}"
        )
    else:  # default zoom_in
        zp = (
            f"zoompan=z='min(zoom+0.0007\\,1.18)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps={fps}"
        )

    fade_out_start = max(0.1, duration - 0.35)
    vf = (
        f"scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,"
        f"{zp},"
        f"fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out_start:.2f}:d=0.35,"
        f"format=yuv420p"
    )

    run_cmd([
        "ffmpeg", "-y",
        "-loop", "1", "-i", str(img_path),
        "-vf", vf,
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
        "-an", str(out_mp4),
    ])


# -------------------------------------------------------------------------
# 4. BACKSOUND AMBIENT LO-FI OTOMATIS (jika folder video_engine/bgm kosong)
# -------------------------------------------------------------------------
def get_or_generate_bgm(total_duration: float) -> Path:
    if BGM_DIR.exists():
        mp3s = list(BGM_DIR.glob("*.mp3")) + list(BGM_DIR.glob("*.wav"))
        if mp3s:
            chosen = random.choice(mp3s)
            print(f"[BGM] Menggunakan file musik kustom: {chosen.name}")
            return chosen

    print("[BGM] Membuat musik latar ambient storybook hangat secara otomatis...")
    bgm_wav = ASSETS_DIR / "ambient_bgm.wav"
    sr = 44100
    dur = int(math.ceil(total_duration)) + 2
    t = np.linspace(0, dur, sr * dur, endpoint=False)

    # Progresi akor lembut emosional: Cmaj7 -> Am7 -> Fmaj7 -> G6 (tiap 4 detik)
    chords = [
        [261.63, 329.63, 392.00, 493.88],
        [220.00, 261.63, 329.63, 392.00],
        [174.61, 220.00, 261.63, 329.63],
        [196.00, 246.94, 293.66, 329.63],
    ]
    signal = np.zeros_like(t)
    chord_len = 4.0

    for sec_start in np.arange(0, dur, chord_len):
        idx = int(sec_start // chord_len) % len(chords)
        i0 = int(sec_start * sr)
        i1 = min(len(t), int((sec_start + chord_len) * sr))
        seg_t = t[i0:i1] - sec_start
        env = np.sin(np.pi * np.clip(seg_t / chord_len, 0, 1)) ** 0.7
        chord_wave = np.zeros_like(seg_t)
        for freq in chords[idx]:
            chord_wave += 0.22 * np.sin(2 * np.pi * freq * seg_t)
            chord_wave += 0.06 * np.sin(2 * np.pi * (freq * 0.5) * seg_t)
        signal[i0:i1] += chord_wave * env

    # Normalisasi lembut & fade in/out
    signal = signal / (np.max(np.abs(signal)) + 1e-6) * 0.55
    fade_samples = min(len(signal) // 4, sr * 2)
    signal[:fade_samples] *= np.linspace(0, 1, fade_samples)
    signal[-fade_samples:] *= np.linspace(1, 0, fade_samples)

    pcm = (signal * 32767).astype(np.int16)
    stereo = np.column_stack((pcm, pcm)).ravel()
    with wave.open(str(bgm_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())
    return bgm_wav


# -------------------------------------------------------------------------
# 5. GENERATOR SUBTITLE ASS GAYA TIKTOK / SHORTS
# -------------------------------------------------------------------------
def write_ass_subtitles(all_subs, title: str, moral: str, total_dur: float, ass_path: Path):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,54,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,70,70,340,1
Style: Title,DejaVu Sans,64,&H0000E5FF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,5,3,8,60,60,180,1
Style: Moral,DejaVu Sans,50,&H0066FF99,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,4,2,8,70,70,220,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []

    # Judul muncul di 3.5 detik pertama (Hook visual)
    wrapped_title = "\\N".join(textwrap.wrap(escape_ass(title).upper(), width=24))
    events.append(f"Dialogue: 1,0:00:00.20,0:00:03.80,Title,,0,0,0,,{wrapped_title}")

    # Subtitle dialog per kalimat
    for start, end, speaker, text in all_subs:
        prefix = f"{escape_ass(speaker)}: " if speaker and speaker.lower() != "narator" else ""
        wrapped = "\\N".join(textwrap.wrap(prefix + escape_ass(text), width=30))
        events.append(
            f"Dialogue: 0,{format_ass_time(start)},{format_ass_time(end)},Default,,0,0,0,,{wrapped}"
        )

    # Pesan moral tampil di 4.5 detik terakhir
    if moral and total_dur > 6:
        m_start = max(0.0, total_dur - 4.8)
        wrapped_moral = "\\N".join(textwrap.wrap("💡 " + escape_ass(moral), width=30))
        events.append(
            f"Dialogue: 1,{format_ass_time(m_start)},{format_ass_time(total_dur - 0.2)},Moral,,0,0,0,,{wrapped_moral}"
        )

    ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


# -------------------------------------------------------------------------
# 6. UPLOAD LANGSUNG KE FOLDER GOOGLE DRIVE & CALLBACK KE DASHBOARD CEO
# -------------------------------------------------------------------------
def upload_to_gdrive_resumable(mp4_path: Path, upload_url: str):
    if not upload_url:
        print("[UPLOAD] Upload URL kosong, melewati upload ke Google Drive.")
        return None
    size_mb = mp4_path.stat().st_size / (1024 * 1024)
    print(f"[UPLOAD] Mengunggah {mp4_path.name} ({size_mb:.2f} MB) ke Google Drive...")
    with open(mp4_path, "rb") as f:
        res = requests.put(
            upload_url,
            data=f,
            headers={"Content-Type": "video/mp4"},
            timeout=300,
        )
    if res.status_code not in (200, 201):
        raise RuntimeError(f"Upload Google Drive gagal: HTTP {res.status_code} - {res.text[:300]}")
    data = res.json()
    file_id = data.get("id", "")
    view_url = f"https://drive.google.com/file/d/{file_id}/view" if file_id else ""
    print(f"[UPLOAD] Berhasil! Link Video: {view_url}")
    return {"id": file_id, "url": view_url}


def send_callback(callback_url: str, payload: dict):
    if not callback_url:
        return
    try:
        print("[CALLBACK] Mengirim laporan hasil render ke Dashboard CEO CV ELANG SAKTI...")
        res = requests.post(callback_url, json=payload, timeout=30)
        print(f"[CALLBACK] Status HTTP: {res.status_code}")
    except Exception as e:
        print(f"[CALLBACK] Peringatan gagal kirim callback: {e}")


# -------------------------------------------------------------------------
# MAIN PIPELINE
# -------------------------------------------------------------------------
def main():
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    payload_path = Path(os.environ.get("PAYLOAD_FILE", "payload.json"))
    if not payload_path.exists():
        raise FileNotFoundError(f"File payload tidak ditemukan: {payload_path}")

    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    story = payload.get("story", {})
    upload_url = payload.get("upload_url", "")
    callback_url = payload.get("callback_url", "")
    callback_secret = payload.get("callback_secret", "")
    doc_url = payload.get("doc_url", "")

    title = story.get("title", "Storybook Edukasi 2D CV Elang Sakti")
    style = story.get("visual_style", "2D cozy anime storybook illustration, warm pastel lighting")
    moral = story.get("moral_message", "")
    scenes = story.get("scenes") or []

    if not scenes:
        raise ValueError("Daftar scenes kosong di dalam payload!")

    print(f"=== MEMULAI PRODUKSI VIDEO: {title} ({len(scenes)} Scene) ===")

    try:
        speaker_map = {}
        # Tahap 1: Buat audio & ukur estimasi durasi total dulu (target 60-90 detik)
        scene_audios = []
        scene_durs = []
        scene_subs_raw = []

        for idx, sc in enumerate(scenes):
            aud, dur, subs = build_scene_audio_and_subs(sc, idx + 1, speaker_map, rate="+0%")
            scene_audios.append(aud)
            scene_durs.append(dur)
            scene_subs_raw.append(subs)

        total_dur = sum(scene_durs)
        print(f"[DURASI] Total durasi awal: {total_dur:.2f} detik")

        # Penjaga durasi 60-90 detik: jika > 90 dtk percepat sedikit; jika < 60 dtk perpanjang jeda penutup
        if total_dur > 90.0:
            pct = min(22, int(((total_dur / 84.0) - 1.0) * 100) + 4)
            print(f"[DURASI] Melebihi 90 detik, menyesuaikan tempo bicara (+{pct}%)...")
            scene_audios, scene_durs, scene_subs_raw = [], [], []
            for idx, sc in enumerate(scenes):
                aud, dur, subs = build_scene_audio_and_subs(sc, idx + 1, speaker_map, rate=f"+{pct}%")
                scene_audios.append(aud)
                scene_durs.append(dur)
                scene_subs_raw.append(subs)
            total_dur = sum(scene_durs)
        elif total_dur < 60.0:
            pad_sec = round(62.0 - total_dur, 2)
            print(f"[DURASI] Kurang dari 60 detik, menambah jeda refleksi akhir {pad_sec} detik...")
            pad_wav = ASSETS_DIR / "outro_pad.wav"
            run_cmd(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", str(pad_sec), str(pad_wav)])
            ext_wav = ASSETS_DIR / "last_scene_extended.wav"
            lst = ASSETS_DIR / "ext_list.txt"
            lst.write_text(f"file '{scene_audios[-1].resolve()}'\nfile '{pad_wav.resolve()}'", encoding="utf-8")
            run_cmd(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "pcm_s16le", str(ext_wav)])
            scene_audios[-1] = ext_wav
            scene_durs[-1] = get_duration(ext_wav)
            total_dur = sum(scene_durs)

        # Tahap 2: Generate Gambar 2D & Render Klip Kamera per Scene
        scene_videos = []
        all_subs = []
        offset = 0.0
        motions_fallback = ["zoom_in", "pan_right", "zoom_out", "pan_left"]

        for idx, sc in enumerate(scenes):
            img_path = ASSETS_DIR / f"scene_{idx + 1}.png"
            vid_path = ASSETS_DIR / f"scene_{idx + 1}.mp4"
            img_prompt = sc.get("image_prompt") or sc.get("background_2d") or title
            motion = sc.get("camera_motion") or motions_fallback[idx % len(motions_fallback)]

            generate_scene_image(img_prompt, style, img_path, idx + 1, title)
            render_scene_video(img_path, scene_durs[idx], motion, vid_path)
            scene_videos.append(vid_path)

            for s_rel, e_rel, spk, txt in scene_subs_raw[idx]:
                all_subs.append((offset + s_rel, offset + e_rel, spk, txt))
            offset += scene_durs[idx]

        # Tahap 3: Gabungkan Semua Klip Video & Semua Audio Dialog
        vid_list = ASSETS_DIR / "video_concat.txt"
        vid_list.write_text("\n".join(f"file '{v.resolve()}'" for v in scene_videos), encoding="utf-8")
        merged_video = ASSETS_DIR / "merged_video.mp4"
        run_cmd(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(vid_list), "-c", "copy", str(merged_video)])

        aud_list = ASSETS_DIR / "audio_concat.txt"
        aud_list.write_text("\n".join(f"file '{a.resolve()}'" for a in scene_audios), encoding="utf-8")
        merged_voice = ASSETS_DIR / "merged_voice.wav"
        run_cmd(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(aud_list), "-c:a", "pcm_s16le", str(merged_voice)])

        # Tahap 4: Siapkan Subtitle ASS & Backsound (BGM)
        ass_path = ASSETS_DIR / "subtitles.ass"
        write_ass_subtitles(all_subs, title, moral, total_dur, ass_path)
        bgm_path = get_or_generate_bgm(total_dur)

        # Tahap 5: Mixing Akhir (Video + Subtitle + Voice-Over + BGM Auto-Balance)
        ass_escaped = str(ass_path.resolve()).replace("\\", "/").replace(":", "\\:")
        run_cmd([
            "ffmpeg", "-y",
            "-i", str(merged_video),
            "-i", str(merged_voice),
            "-stream_loop", "-1", "-i", str(bgm_path),
            "-filter_complex",
            (
                f"[0:v]ass='{ass_escaped}'[vout];"
                f"[1:a]volume=1.15[vo];"
                f"[2:a]volume=0.14[bg];"
                f"[vo][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]"
            ),
            "-map", "[vout]",
            "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            "-shortest",
            str(OUTPUT_MP4),
        ])

        final_dur = get_duration(OUTPUT_MP4)
        print(f"=== RENDER SELESAI! Durasi Akhir: {final_dur:.1f} detik ===")

        # Tahap 6: Upload MP4 ke Folder Video Google Drive Anda
        drive_info = upload_to_gdrive_resumable(OUTPUT_MP4, upload_url)

        # Tahap 7: Lapor balik ke Dashboard CEO CV ELANG SAKTI
        send_callback(callback_url, {
            "secret": callback_secret,
            "status": "SUCCESS",
            "title": title,
            "doc_url": doc_url,
            "video_id": drive_info["id"] if drive_info else "",
            "video_url": drive_info["url"] if drive_info else "",
            "duration": round(final_dur, 1),
        })

    except Exception as e:
        print(f"[ERROR FATAL] {e}", file=sys.stderr)
        send_callback(callback_url, {
            "secret": callback_secret,
            "status": "ERROR",
            "title": title,
            "doc_url": doc_url,
            "error": str(e)[:400],
        })
        raise


if __name__ == "__main__":
    main()
