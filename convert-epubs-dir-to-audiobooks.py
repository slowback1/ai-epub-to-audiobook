import argparse
import os
import re
import subprocess
from pathlib import Path

import ebooklib
from ebooklib import epub
from bs4 import BeautifulSoup
from TTS.api import TTS
import soundfile as sf
import numpy as np
import torch

# ── Config ──────────────────────────────────────────────────────
INPUT_DIR   = 'input'
OUTPUT_DIR  = 'audiobook_output'
VOICE       = 'sample'                 # name of file in samples/ (without extension)
VOICE_SAMPLE = f'samples/{VOICE}.wav'  # full default path to speaker sample
SPEED       = 1.0
LANG        = 'a'                      # 'a' = American English
SAMPLE_RATE = 22050
# ────────────────────────────────────────────────────────────────

DEFAULT_SAMPLE_RATE = SAMPLE_RATE


def extract_chapters(epub_path, min_chars=500):
    book = epub.read_epub(epub_path)
    chapters = []
    for item in book.get_items():
        if item.get_type() == ebooklib.ITEM_DOCUMENT:
            soup = BeautifulSoup(item.get_content(), 'html.parser')
            title = None
            for tag in ['h1', 'h2', 'h3']:
                heading = soup.find(tag)
                if heading:
                    title = heading.get_text(strip=True)
                    break
            text = clean_text(soup.get_text(separator=' ', strip=True))
            if len(text) >= min_chars:
                chapters.append({
                    'title': title or f'Chapter {len(chapters) + 1}',
                    'text': text
                })
    return chapters


def clean_text(text):
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'\s\d{1,4}\s', ' ', text)
    text = text.replace('\xa0', ' ').replace('\u200b', '')
    return text.strip()


def chunk_text(text, max_chars=500):
    sentences = re.split(r'(?<=[.!?])\s+', text)
    chunks, current = [], ''
    for sentence in sentences:
        if len(current) + len(sentence) < max_chars:
            current += ' ' + sentence
        else:
            if current:
                chunks.append(current.strip())
            current = sentence
    if current:
        chunks.append(current.strip())
    return chunks


def text_to_audio(tts, text, output_dir, voice_sample, sample_rate=DEFAULT_SAMPLE_RATE, max_chunk_chars=500):
    chunks = chunk_text(text, max_chars=max_chunk_chars)
    all_audio = []
    temp_path = os.path.join(output_dir, '_temp_chunk.wav')
    for i, chunk in enumerate(chunks):
        # generate to a temp file and read back
        tts.tts_to_file(
            text=chunk,
            speaker_wav=voice_sample,
            language="en",
            file_path=temp_path
        )
        audio, sr = sf.read(temp_path)
        if sr != sample_rate:
            # If sample rates differ, try simple conversion by resampling with numpy (nearest neighbor)
            # Note: this is a very simple resample; for high quality use librosa or sox.
            ratio = sample_rate / float(sr)
            new_len = int(len(audio) * ratio)
            audio = np.interp(np.linspace(0, len(audio), new_len, endpoint=False), np.arange(len(audio)), audio)
        all_audio.append(audio)
    if all_audio:
        return np.concatenate(all_audio)
    return np.array([], dtype=np.float32)


def add_silence(duration_sec=1.0, sample_rate=DEFAULT_SAMPLE_RATE):
    return np.zeros(int(sample_rate * duration_sec))


def build_m4b(chapter_files, output_path, chapter_titles, sample_rate=DEFAULT_SAMPLE_RATE):
    output_dir = os.path.dirname(output_path)
    os.makedirs(output_dir, exist_ok=True)
    filelist_path = os.path.join(output_dir, 'filelist.txt')
    metadata_path = os.path.join(output_dir, 'metadata.txt')

    # Write ffmpeg concat file
    with open(filelist_path, 'w', encoding='utf-8') as f:
        for wav in chapter_files:
            f.write(f"file '{os.path.abspath(wav)}'\n")

    # Calculate chapter timestamps in milliseconds
    timestamps = [0]
    for wav in chapter_files[:-1]:
        info = sf.info(wav)
        duration_ms = int(info.frames / info.samplerate * 1000)
        timestamps.append(timestamps[-1] + duration_ms)

    with open(metadata_path, 'w', encoding='utf-8') as f:
        f.write(';FFMETADATA1\n')
        for i, (title, start) in enumerate(zip(chapter_titles, timestamps)):
            end = timestamps[i + 1] if i + 1 < len(timestamps) else start + 999999
            f.write(f"\n[CHAPTER]\nTIMEBASE=1/1000\nSTART={start}\nEND={end}\ntitle={title}\n")

    try:
        subprocess.run([
            'ffmpeg', '-y',
            '-f', 'concat', '-safe', '0', '-i', filelist_path,
            '-i', metadata_path,
            '-map_metadata', '1',
            '-c:a', 'aac', '-b:a', '64k',
            output_path
        ], check=True)
    except subprocess.CalledProcessError as e:
        print('ffmpeg failed:', e)
        raise


def process_epub(tts, epub_path, output_base, voice_sample, sample_rate=DEFAULT_SAMPLE_RATE, silence_between=1.5, min_chars=500, max_chunk_chars=500):
    epub_path = Path(epub_path)
    book_name = epub_path.stem
    book_out_dir = Path(output_base) / book_name
    book_out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Processing '{epub_path.name}' -> '{book_out_dir}'")
    chapters = extract_chapters(str(epub_path), min_chars=min_chars)
    if not chapters:
        print('  No chapters found (skipping)')
        return

    chapter_files = []
    chapter_titles = []

    for i, chapter in enumerate(chapters):
        print(f"  Chapter {i+1}/{len(chapters)}: {chapter['title']}")
        audio = text_to_audio(tts, chapter['text'], str(book_out_dir), voice_sample, sample_rate=sample_rate, max_chunk_chars=max_chunk_chars)
        # add silence
        audio = np.concatenate([audio, add_silence(silence_between, sample_rate)])
        wav_path = book_out_dir / f'chapter_{i+1:03d}.wav'
        sf.write(str(wav_path), audio, sample_rate)
        chapter_files.append(str(wav_path))
        chapter_titles.append(chapter['title'])
        print(f"    Saved {wav_path.name}")

    # Place the final .m4b inside the book's output directory to avoid collisions
    output_m4b = book_out_dir / f"{book_name}.m4b"
    print(f"  Stitching into {output_m4b}")
    build_m4b(chapter_files, str(output_m4b), chapter_titles, sample_rate=sample_rate)
    print(f"  Done: {output_m4b}\n")


def find_epubs(input_dir, recursive=False):
    p = Path(input_dir)
    if recursive:
        return sorted([str(pf) for pf in p.rglob('*.epub')])
    else:
        return sorted([str(pf) for pf in p.glob('*.epub')])


def main():
    parser = argparse.ArgumentParser(description='Convert a directory of EPUBs into audiobooks (.m4b)')
    parser.add_argument('input_dir', nargs='?', default=INPUT_DIR, help='Directory containing .epub files')
    parser.add_argument('--output-dir', default=OUTPUT_DIR, help='Directory to place generated audiobooks')
    parser.add_argument('--voice-sample', default=VOICE_SAMPLE, help='Path to a speaker sample WAV to condition the TTS')
    parser.add_argument('--sample-rate', type=int, default=SAMPLE_RATE)
    parser.add_argument('--silence', type=float, default=1.5, help='Seconds of silence between chapters')
    parser.add_argument('--min-chars', type=int, default=500, help='Minimum characters for an item to be considered a chapter')
    parser.add_argument('--max-chunk-chars', type=int, default=500, help='Max characters per TTS chunk')
    parser.add_argument('--recursive', action='store_true', help='Search for epubs recursively')
    args = parser.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Using device: {device}")

    epub_files = find_epubs(args.input_dir, recursive=args.recursive)
    if not epub_files:
        print('No .epub files found in', args.input_dir)
        return

    print(f"Found {len(epub_files)} .epub files to process")
    # load TTS once
    print('Loading TTS model (this may take a while)')
    tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(device)

    for epub_path in epub_files:
        try:
            process_epub(tts, epub_path, args.output_dir, args.voice_sample, sample_rate=args.sample_rate, silence_between=args.silence, min_chars=args.min_chars, max_chunk_chars=args.max_chunk_chars)
        except Exception as e:
            print(f"Error processing {epub_path}: {e}")
            continue


if __name__ == '__main__':
    main()
