# AI Epub to Audiobook Converter

This is a project to convert an EPUB book file into an audiobook in .m4b format.  This project is a wrapper around XTTS_v2 and ffmpeg, and works by providing a voice sample to the model. 

## Dependencies

Make sure you have the following installed and on your PATH:

- Python (3.X)
- ffmpeg

Since this script runs off of AI TTS generation, you will likely need a somewhat modern GPU in order to run this.

## Set-up

- Run the one-time setup script `./setup.sh` 
- Record/gather a 15-30 second audio clip of someone speaking, whose voice you want the "reader" to mimic.  Make sure the recording is in the `.wav` format, and place in `samples/{speaker}.wav`.  
- Gather your epub file that you want to convert, and place in `input/book.epub`

## Running the project

This repository includes a script that converts a directory of EPUB files into audiobooks (one book at a time) while loading the TTS model only once:

- `convert-epubs-dir-to-audiobooks.py`

- Run the one-time setup script (it installs Python dependencies and performs initial setup):

```cmd
./setup.sh
```

(On Windows you can run `setup.sh` from Git Bash or WSL if necessary.)

3) Basic usage (process the default `input/` directory and write outputs to `audiobook_output/`):

```cmd
python convert-epubs-dir-to-audiobooks.py
```

Note: the script now creates a subdirectory for each book inside the output directory. For a book named `book.epub` the script will create:

```
audiobook_output/book/
  chapter_001.wav
  chapter_002.wav
  ...
  book.m4b
```

4) Command-line arguments and what they control:

- input_dir (positional) — Directory containing one or more `.epub` files to process. Default: `input`
- --output-dir — Directory where generated outputs and intermediate chapter WAVs will be written. Default: `audiobook_output`
- --voice-sample — Path to the speaker WAV used to condition the TTS model. Default: `samples/sample.wav` (change to `samples/your_speaker.wav` if you recorded a different voice)
- --sample-rate — Target audio sample rate (Hz) for output WAV files; default is 22050
- --silence — Seconds of silence appended after each chapter (float); default is 1.5
- --min-chars — Minimum number of characters for an EPUB document item to be treated as a chapter; default is 500
- --max-chunk-chars — Maximum characters per TTS chunk when splitting long chapter text (helps avoid model timeouts); default is 500
- --recursive — If specified, search the input directory and all subdirectories for `.epub` files

5) Examples:

- Process all epubs in `input/` and use a custom voice sample:

```cmd
python convert-epubs-dir-to-audiobooks.py input --voice-sample samples/sample.wav
```

- Process epubs recursively and change silence between chapters:

```cmd
python convert-epubs-dir-to-audiobooks.py input --recursive --silence 2.0
```

- Process with a different sample rate (if needed):

```cmd
python convert-epubs-dir-to-audiobooks.py input --sample-rate 24000
```

## Testing sample voices

A small helper script is included to quickly test a recorded speaker sample with the XTTS_v2 model without processing an entire book. It will generate a short WAV using the sample voice and save it to `output/{sample}.wav`.

Usage (examples):

```cmd
python test-sample-voice.py --sample sample --text "Hello, this is a voice test."
```

The `--sample` (or `-s`) argument can be either the base name of a file inside `samples/` (for example `sample` will use `samples/sample.wav`), or a path to an existing `.wav` file.

By default the script uses the `tts_models/multilingual/multi-dataset/xtts_v2` model. You can override this with `--model`.

Output:

- Generated WAV is written to `output/{sample}.wav` (the `output/` directory will be created if needed).

Notes:

- The script will attempt to use CUDA if available. If you only have CPU it will still run but will be slower.
- If the model needs to download weights, the first run may take a while and requires network access.

Notes and troubleshooting

- The first run will download the TTS model weights (this may take a while and requires network access). The model also benefits from a reasonably powerful GPU; CPU-only runs can be extremely slow.
- ffmpeg must be available on your PATH. The script uses ffmpeg to concatenate chapter WAVs into an `.m4b` and will overwrite existing output files (ffmpeg is invoked with `-y`).
- If you see poor audio quality when the voice sample has a different sample rate, consider resampling your voice sample to the project's default sample rate (22050 Hz) using a tool like `sox` or `ffmpeg`.
