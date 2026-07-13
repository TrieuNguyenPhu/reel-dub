# Video processor worker (Python / uv)

Local proof-of-concept video localization pipeline. Uses FFmpeg/FFprobe and
**fake deterministic providers** (no cloud credentials or network required).

## Setup

```bash
cd workers/video-processor
uv sync --extra dev
```

Requires `ffmpeg` and `ffprobe` on `PATH`.

## CLI

```bash
uv run video-processor \
  --video /path/to/input.mp4 \
  --job-id job-123 \
  --work-dir /path/to/work \
  --source-language en \
  --target-language vi
```

### Expected outputs (under `--work-dir`)

| Path | Description |
| --- | --- |
| `probe.json` | Normalized FFprobe validation snapshot |
| `audio_16k_mono.wav` | Extracted mono 16 kHz PCM audio |
| `transcript.json` | Fake ASR timestamped segments |
| `translated.json` | Fake translated segments |
| `tts/segment_XXXX.wav` | Fake TTS clips (sine tones) |
| `tts/manifest.json` | TTS clip manifest |
| `subtitles.ass` | Burn-in ASS subtitles |
| `dubbed_timeline.wav` | Mixed dubbed mono timeline |
| `output_dubbed.mp4` | Local H.264/AAC MP4 with burned subtitles (S3 upload key: `output/dubbed.mp4`) |
| `result.json` | Machine-readable pipeline result |
| `checkpoints/*.json` | Per-stage checkpoint metadata (input hashes) |

The CLI prints the `result.json` payload to stdout. Example shape:

```json
{
  "job_id": "job-123",
  "status": "COMPLETED",
  "source_language": "en",
  "target_language": "vi",
  "stages_completed": [
    "validate",
    "extract_audio",
    "asr",
    "translate",
    "tts",
    "subtitles",
    "timeline",
    "render",
    "result"
  ],
  "output_video": ".../output_dubbed.mp4",
  "result_path": ".../result.json",
  "segments": [
    {
      "index": 0,
      "start_ms": 0,
      "end_ms": 1000,
      "text": "[vi] hello world (en) (from:en)"
    }
  ]
}
```

Re-running the same command reuses hash-verified checkpoints. Stages are **not**
skipped based on output file existence alone — input hashes must match.

## Development

```bash
uv run ruff check .
uv run ruff format .
uv run mypy src
uv run pytest
```

## Production adapters

Injectable AWS / HTTP adapters (interfaces stay domain-oriented; boto3 models do not leak):

| Adapter | Module |
| --- | --- |
| `AmazonTranscribeProvider` | `amazon_transcribe.py` |
| `AmazonTranslateProvider` | `amazon_translate.py` |
| `VietnameseTtsProvider` | `vietnamese_tts.py` |
| `S3ArtifactStore` | `s3_artifact_store.py` (keys under `users/{userId}/jobs/{jobId}/`) |
| `DynamoDbJobRepository` | `dynamodb_job_repository.py` (conditional status transitions) |

Regions, timeouts, and retry bounds are configured via environment variables
(see repo-root `.env.example`). Provider secrets are loaded through `SecretLoader`
and never embedded in error messages. Contract tests mock AWS/HTTP clients and do
**not** call real AWS.

## Pipeline stages

1. Validate container / streams / duration / resolution / file size (FFprobe)
2. Extract mono 16 kHz audio (FFmpeg)
3. `AsrProvider.transcribe`
4. `TranslationProvider.translate_segments`
5. `TtsProvider.synthesize_segment`
6. Generate ASS subtitles
7. Build dubbed audio timeline
8. Render H.264/AAC MP4 with burned subtitles
9. Write `result.json`

Local CLI still defaults to fake providers. Production Batch entrypoint:

```bash
uv run video-processor-batch
```

Batch container overrides: `JOB_ID`, `USER_ID`, `INPUT_BUCKET`, `INPUT_KEY`,
`JOB_TABLE`, `TARGET_LANGUAGE`, `VOICE_ID`, `SUBTITLE_STYLE`, `REWRITE_ENABLED`.
The worker validates the input key prefix, downloads under a randomized local
name, transitions `QUEUED → VALIDATING → PROCESSING → COMPLETED` (or a typed
`FAILED_*` status), uploads checkpoints under `work/`, handles SIGTERM by
persisting interrupted state, and cleans ephemeral files in `finally`.
