"""
One-time step to make faster-whisper's CUDA backend actually work on
Windows without a full system-wide CUDA Toolkit install.

Prerequisite (not done by this script):
    venv\\Scripts\\python.exe -m pip install nvidia-cublas-cu12 nvidia-cuda-runtime-cu12

Why this script exists: ctranslate2 (faster-whisper's backend) already
bundles its own cudnn64_9.dll next to its compiled extension, but expects
cublas64_12.dll, cublasLt64_12.dll, and cudart64_12.dll to be sitting in
that exact same folder too. The nvidia-* pip packages install those files
under site-packages/nvidia/<pkg>/bin/ instead -- ctranslate2 never looks
there, and os.add_dll_directory() doesn't help either (verified: it only
fixes the DLL's own transitive dependencies when loaded directly, not
ctranslate2's runtime LoadLibrary calls). Copying the three files directly
into site-packages/ctranslate2/ is the fix that actually works.

Safe to re-run any time (e.g. after `pip install --upgrade`); just
overwrites the copies in place.

Usage:
    venv\\Scripts\\python.exe setup_cuda.py
"""

import shutil
import sys
from importlib.util import find_spec
from pathlib import Path

FILES = {
    "nvidia.cublas": ["cublas64_12.dll", "cublasLt64_12.dll"],
    "nvidia.cuda_runtime": ["cudart64_12.dll"],
}


def _pkg_bin_dir(pkg: str) -> Path | None:
    spec = find_spec(pkg)
    if spec is None or not spec.submodule_search_locations:
        return None
    for location in spec.submodule_search_locations:
        bin_dir = Path(location) / "bin"
        if bin_dir.is_dir():
            return bin_dir
    return None


def main():
    ct2_spec = find_spec("ctranslate2")
    if ct2_spec is None or not ct2_spec.submodule_search_locations:
        print("ctranslate2 isn't installed in this environment -- nothing to do.")
        sys.exit(1)
    ct2_dir = Path(next(iter(ct2_spec.submodule_search_locations)))

    missing_pkgs = []
    copied = []
    for pkg, filenames in FILES.items():
        bin_dir = _pkg_bin_dir(pkg)
        if bin_dir is None:
            missing_pkgs.append(pkg)
            continue
        for filename in filenames:
            src = bin_dir / filename
            if not src.exists():
                print(f"  ! expected {src} but it's not there -- skipping")
                continue
            dest = ct2_dir / filename
            shutil.copy2(src, dest)
            copied.append(filename)
            print(f"  copied {filename} -> {ct2_dir}")

    if missing_pkgs:
        print(
            "\nMissing package(s): "
            + ", ".join(p.replace("nvidia.", "nvidia-").replace("_", "-") + "-cu12" for p in missing_pkgs)
            + "\nInstall with:\n"
            "  venv\\Scripts\\python.exe -m pip install nvidia-cublas-cu12 nvidia-cuda-runtime-cu12"
        )
        sys.exit(1)

    print(f"\nCopied {len(copied)} file(s). Verifying CUDA actually loads...")
    import ctranslate2
    count = ctranslate2.get_cuda_device_count()
    if count > 0:
        print(f"CUDA device count: {count} -- GPU transcription is ready.")
    else:
        print(
            "ctranslate2 reports 0 CUDA devices -- check `nvidia-smi` works and "
            "the NVIDIA driver is installed. The DLL copy step itself succeeded."
        )


if __name__ == "__main__":
    main()
