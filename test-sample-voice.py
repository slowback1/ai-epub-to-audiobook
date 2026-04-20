import argparse
import os
from pathlib import Path
import sys
import torch
from TTS.api import TTS

DEFAULT_SAMPLE = 'sample'
SAMPLES_DIR = Path('samples')
OUTPUT_DIR = Path('output')
MODEL = "tts_models/multilingual/multi-dataset/xtts_v2"


def find_sample(sample_name: str) -> Path:
    p = Path(sample_name)
    # If user provided a path that exists, use it directly
    if p.exists():
        return p
    # Otherwise look under samples/{sample_name}.wav
    candidate = SAMPLES_DIR / f"{sample_name}.wav"
    if candidate.exists():
        return candidate
    raise FileNotFoundError(f"Sample file not found: tried '{sample_name}' and '{candidate}'")


def main():
    parser = argparse.ArgumentParser(description='Quickly test a speaker sample with the XTTS_v2 model')
    parser.add_argument('--sample', '-s', default=DEFAULT_SAMPLE, help='Sample name (will look for samples/{sample}.wav) or a path to a .wav file')
    parser.add_argument('--text', '-t', default='Hello, this is a short test of the sample voice.', help='Text to speak')
    parser.add_argument('--model', default=MODEL, help='TTS model to load (default: XTTS_v2 multilingual)')
    args = parser.parse_args()

    try:
        sample_path = find_sample(args.sample)
    except FileNotFoundError as e:
        print(e)
        sys.exit(2)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / f"{Path(args.sample).stem}.wav"

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Using device: {device}")
    print(f"Using speaker sample: {sample_path}")
    print(f"Generating -> {output_path}")

    try:
        tts = TTS(args.model)
        # Move model to device if supported by the TTS wrapper
        try:
            tts = tts.to(device)
        except Exception:
            # If .to isn't available or fails, continue (TTS wrapper may handle device internally)
            pass

        # Synthesize to file
        tts.tts_to_file(text=args.text, speaker_wav=str(sample_path), language="en", file_path=str(output_path))

        print(f"Saved test audio to: {output_path}")
    except Exception as e:
        print('Error during synthesis:')
        print(e)
        sys.exit(1)


if __name__ == '__main__':
    main()

