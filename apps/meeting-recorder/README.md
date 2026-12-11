# Meeting Recorder

A local, free meeting recorder and transcriber for Windows. It records your mic and your system audio as two
separate tracks (so "You" and "Meeting" are known without guessing), transcribes both with Whisper on your own
machine, and can split the other speakers with pyannote. Nothing is uploaded; there is no subscription and no
minute cap. A live transcript and a Claude "meeting companion" (ask what was said, what something means, what
to raise) are built in.

## Get permission before you record

Recording a conversation without everyone's consent is illegal in many places, and rude everywhere else. Tell
people you are recording, get their agreement, and follow your employer's and your country's rules before you
press Start. Keep recordings and transcripts private. The window carries a reminder, and a meeting named
"test ..." stays on your computer and is never copied anywhere.

## Set up

1. Python 3.11 (not 3.14: better wheels for torch and pyannote), then in this folder:
   ```powershell
   py -3.11 -m venv venv
   venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
2. Copy `config.example.json` to `personal-config.json` and fill in what you want (see [SETUP.md](SETUP.md)).
   With the defaults nothing is copied anywhere and no Claude run starts: you get recordings and transcripts in
   `recordings\`.
3. Start it with `Meeting Recorder.bat` (opens the app window).

Optional, for speaker names: a free Hugging Face account, accept the model terms for
[pyannote/speaker-diarization-3.1](https://huggingface.co/pyannote/speaker-diarization-3.1),
[segmentation-3.0](https://huggingface.co/pyannote/segmentation-3.0) and
[speaker-diarization-community-1](https://huggingface.co/pyannote/speaker-diarization-community-1), make a
read token, then either `setx HF_TOKEN "hf_..."` (new terminal after) or put the token alone on one line in
`hf_token.txt` next to the scripts (this works when you double-click the .bat). Without a token everyone else is
just "Meeting".

### GPU (optional)

Transcription uses an NVIDIA GPU if it is set up and falls back to the CPU otherwise.

```powershell
venv\Scripts\python.exe -m pip install nvidia-cublas-cu12 nvidia-cuda-runtime-cu12
venv\Scripts\python.exe setup_cuda.py
```

`setup_cuda.py` copies the CUDA runtime DLLs next to ctranslate2 (it looks only in its own folder) and checks
the result. For speaker splitting on a very new GPU (Blackwell, `sm_120`) you need a torch build that ships
those kernels, which means CUDA 13 wheels and a recent driver; check with `nvidia-smi`:

```powershell
venv\Scripts\python.exe -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu130
```

`gpu_support.resolve_torch_device()` verifies with a real matmul, because `torch.cuda.is_available()` can say
`True` while the kernels are missing.

## Use

- **Record:** the app window, or `venv\Scripts\python.exe record.py <slug>` (Ctrl+C stops). Writes
  `<timestamp>_<slug>_mic.wav` and `_system.wav` to `recordings\`.
- **Transcribe:** the app does it at Stop, or
  `venv\Scripts\python.exe transcribe.py <mic.wav> <system.wav> [--in-person] [--no-vault] [--device auto|cuda|cpu]`.
- **In person:** everyone is on the mic, so the mic track is split into speakers (`Room (SPEAKER_NN)`); there is
  no "You" line. Anything on the system track (a remote attendee) is still "Meeting".
- **An existing audio file** (phone, Zoom, anywhere): "Upload Audio File..." or
  `venv\Scripts\python.exe transcribe_upload.py meeting.m4a`. One track, so speakers come out as `SPEAKER_NN`.
- **Test meetings:** a name starting "test" ("Test", "test mic"; not "Testing protocol") stays local.
- **Live transcript** (switch, off by default): a lower-priority process writes `live.md` about 8 seconds behind
  the audio (uses about 0.7 GB of GPU memory). If it crashes the recording is untouched.
- **Notes pad:** one notepad where each new line gets the `[HH:MM:SS]` you started it. Saved with the meeting,
  appended to the transcript after Stop, and shared with the companion (which trusts it over the transcript).
- **Mentions:** a line from "Them" containing one of your `mentionNames` is highlighted and the taskbar blinks.
- **Companion** (bottom pane): buttons for "Catch me up", "Since last check", "What was the ask?", "Suggest
  questions", "Ideas I could add", a free-text box and a model picker. It needs Claude Code installed and logged
  in (`claude`, then `/login`); it uses your login, not an API key, keeps one headless session per meeting, sends
  only new transcript lines each time, and can read (never write) your notes folder if `vaultRoot` is set. Every
  Q&A is logged to `companion.md` and appended to the transcript after Stop. Edit `companion-prompt.default.md`,
  or point `companionPromptFile` at your own, to change how it answers.
- **Copy to a notes folder and auto note:** set `rawTranscriptsDir` to copy each finished transcript there, and
  `autoNote` to true to start a background `claude -p "/transcript-note <file>"` (needs the `transcript-note`
  skill from this repo). `--no-vault`, the window's checkbox, or `MEETING_RECORDER_NO_AUTONOTE=1` turn it off.
- **Whisper models:** the live captions use `large-v3-turbo` (about 2 GB of GPU memory, about 25 times faster than real time). The transcript made after the meeting uses `large-v3`, the most accurate (about 4 GB, about 1.5 GB download on first use for each model); that model is released as soon as the transcript is written. If the GPU is too busy to load one, the recorder falls back to `small` on the GPU, then to CPU. Change `LIVE_MODEL` and `FINAL_MODEL` in `gpu_support.py` (`small` is the lightest).
- **Word list:** names from `peopleFile` and `rosterFile` plus `personal-vocab.txt` are passed to Whisper as
  hints, and `personal-fixes.txt` (`wrong => right`) corrects errors that keep coming back. Start from
  `vocab.example.txt`, `vocab_exclude.example.txt` and `fixes.example.txt`.

## Notes

- Check the mic named under the status line right after you press Start. The meters are dB-scaled so quiet
  speech still moves them; if one stays flat, fix the default device in Windows Sound Settings and restart.
- Loopback records what plays through your speakers, so leave your own system audio unmuted.
- `app.py` is the pywebview window (Edge WebView2); the older Tk window is `app_tk.py`.
- Windows only (WASAPI loopback through PyAudioWPatch).

## Clearing old audio

Audio is the big part of a recording (about 1 GB an hour). `cleanup_audio.py` deletes the audio of meetings
older than 14 days, but only when their `transcript.md` exists, and never touches transcripts, notes or logs:

```powershell
venv\Scripts\python.exe cleanup_audio.py            # shows what would go
venv\Scripts\python.exe cleanup_audio.py --delete   # deletes it (--days 30 keeps a month)
```
