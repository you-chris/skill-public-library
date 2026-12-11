"""
CUDA support for faster-whisper, with a safe CPU fallback.

faster-whisper's backend (ctranslate2) ships its own bundled cuDNN DLL
right next to its compiled extension, but does NOT bundle cuBLAS or the
CUDA runtime -- it expects cublas64_12.dll, cublasLt64_12.dll, and
cudart64_12.dll to already be sitting in that same folder
(site-packages/ctranslate2/). Just pip-installing the nvidia-cublas-cu12 /
nvidia-cuda-runtime-cu12 wheels isn't enough on Windows, and neither is
os.add_dll_directory() -- ctranslate2 only looks in its own directory, not
the general DLL search path. Run `python setup_cuda.py` once (after those
two packages are installed) to copy the right files into place; this
module just detects whether that step has actually succeeded and falls
back cleanly to CPU if not.
"""

from __future__ import annotations


def resolve_whisper_device(preferred: str = "auto") -> tuple[str, str]:
    """(device, compute_type) for WhisperModel(...).
    preferred: "auto" (use CUDA if it actually works, else CPU), "cuda", or "cpu".
    """
    if preferred == "cpu":
        return "cpu", "int8"

    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except Exception as e:
        if preferred == "cuda":
            print(f"[gpu] CUDA requested but unavailable ({e}) -- falling back to CPU")
        return "cpu", "int8"

    if preferred == "cuda":
        print("[gpu] no CUDA device detected -- falling back to CPU")
    return "cpu", "int8"


def resolve_torch_device(preferred: str = "auto") -> str:
    """"cuda" or "cpu", for torch-based code (pyannote diarization).

    Deliberately does NOT trust torch.cuda.is_available() alone: on this
    machine (a Blackwell GPU, compute capability sm_120)
    that call returns True even though the installed torch build has no
    compiled kernels for it -- confirmed by testing, the first real op
    raises `cudaErrorNoKernelImageForDevice`. The actual underlying
    problem is the NVIDIA driver here (577.05) is too old for the CUDA
    13.0+ torch build that *does* ship sm_120 kernels (needs driver
    >= 580); every CUDA 12.x build lacks them entirely, no fallback.
    So: always run one tiny real matmul before believing "cuda" works.
    """
    if preferred == "cpu":
        return "cpu"

    try:
        import torch
        if torch.cuda.is_available():
            (torch.randn(8, 8, device="cuda") @ torch.randn(8, 8, device="cuda")).sum().item()
            return "cuda"
    except Exception as e:
        if preferred == "cuda":
            print(f"[gpu] CUDA requested for torch but not usable ({e}) -- falling back to CPU")
        return "cpu"

    if preferred == "cuda":
        print("[gpu] no usable CUDA device for torch -- falling back to CPU")
    return "cpu"


# The transcript made after the meeting uses the most accurate model, large-v3 (about 4 GB of GPU memory, a 26-minute call in about 2 minutes); it is
# released again as soon as the transcript is written. The live captions use "large-v3-turbo" (about 2 GB,
# 0.8 s per 20 s window, so well ahead of real time). Both fall back to "small" if the GPU is busy.
LIVE_MODEL = "large-v3-turbo"
FINAL_MODEL = "large-v3"


def load_whisper_model(model_size: str, preferred: str = "auto", fallback: str | None = "small"):
    """Load a WhisperModel, preferring CUDA but always landing on a working
    model. If the GPU load fails (other programs hold the memory, or
    setup_cuda.py was never run), try `fallback` on the GPU, then fall back
    to CPU instead of crashing the whole transcription run."""
    from faster_whisper import WhisperModel

    device, compute_type = resolve_whisper_device(preferred)
    if device == "cuda":
        for size in dict.fromkeys([model_size, fallback]):
            if not size:
                continue
            try:
                model = WhisperModel(size, device="cuda", compute_type=compute_type)
                print(f"[gpu] loaded whisper '{size}' on CUDA ({compute_type})")
                return model
            except Exception as e:
                print(
                    f"[gpu] CUDA load of '{size}' failed ({e}) -- is the GPU busy, or did "
                    "you run setup_cuda.py?"
                )
        print("[gpu] falling back to CPU")
        model_size = fallback or model_size

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    print(f"[gpu] loaded whisper '{model_size}' on CPU (int8)")
    return model
