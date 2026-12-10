"""
Shared dual-stream (mic + system loopback) recording logic, with pause
support. Used by both record.py (CLI) and app.py (GUI).
"""

import wave
import threading
import time
from pathlib import Path

import numpy as np
import pyaudiowpatch as pyaudio

CHUNK = 1024
RECORDINGS_DIR = Path(__file__).parent / "recordings"

# dB floor for the live level meter -- NOT a linear 0-32768 scale. Real
# recorded speech barely nudges a linear meter (verified against an actual
# recording: median chunk RMS is ~0.006% of full scale, 90th percentile
# barely 1%) because of natural pauses and because mic input just never
# gets close to digital full-scale. A dB scale is what real level meters
# use for exactly this reason -- maps to how loudness is actually perceived
# and gives visible movement for real talking instead of a bar that never
# moves. -55dB floor was picked by testing against a real recording: it
# pins at 0 for genuine silence and gives clear, un-clipped movement during
# actual speech.
_LEVEL_FLOOR_DB = -55.0


def get_loopback_device(p: pyaudio.PyAudio, device_index: int | None = None):
    if device_index is not None:
        return p.get_device_info_by_index(device_index)

    wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
    default_speakers = p.get_device_info_by_index(wasapi_info["defaultOutputDevice"])

    if not default_speakers.get("isLoopbackDevice"):
        for loopback in p.get_loopback_device_info_generator():
            if default_speakers["name"] in loopback["name"]:
                return loopback
        raise RuntimeError(
            f"could not find a loopback device matching default output "
            f"'{default_speakers['name']}' -- check Windows sound settings"
        )
    return default_speakers


def list_input_devices(p: pyaudio.PyAudio):
    """All WASAPI input-capable devices (real mics/line-ins, not loopback
    entries) -- for a 'mic source' picker."""
    wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
    devices = []
    for i in range(wasapi_info["deviceCount"]):
        device = p.get_device_info_by_host_api_device_index(wasapi_info["index"], i)
        if device["maxInputChannels"] > 0 and not device.get("isLoopbackDevice"):
            devices.append(device)
    return devices


def list_loopback_devices(p: pyaudio.PyAudio):
    """All WASAPI loopback devices (system audio you can capture) -- for a
    'system audio source' picker."""
    return list(p.get_loopback_device_info_generator())


def list_available_devices():
    """(mic_devices, loopback_devices) for populating a device picker.
    Opens and closes its own throwaway PyAudio instance."""
    p = pyaudio.PyAudio()
    try:
        return list_input_devices(p), list_loopback_devices(p)
    finally:
        p.terminate()


def resolve_preview_devices(mic_device_index: int | None = None, sys_device_index: int | None = None):
    """Resolve device-index picks (None = auto-detect) into full device-info
    dicts, for LevelMonitor. Opens and closes its own throwaway PyAudio
    instance."""
    p = pyaudio.PyAudio()
    try:
        return get_mic_device(p, mic_device_index), get_loopback_device(p, sys_device_index)
    finally:
        p.terminate()


def _level_from_chunk(in_data: bytes) -> float:
    """0.0-1.0 dB-scaled level for a raw int16 PCM chunk (any channel count)."""
    samples = np.frombuffer(in_data, dtype=np.int16)
    if samples.size == 0:
        return 0.0
    rms = float(np.sqrt(np.mean(samples.astype(np.float32) ** 2)))
    if rms <= 1e-6:
        return 0.0
    db = 20.0 * np.log10(rms / 32768.0)
    return float(np.clip((db - _LEVEL_FLOOR_DB) / (0.0 - _LEVEL_FLOOR_DB), 0.0, 1.0))


def get_mic_device(p: pyaudio.PyAudio, device_index: int | None = None):
    """The mic device to record from.

    Pass device_index to use a specific device (from list_input_devices());
    leave it None to auto-detect the WASAPI default *input* device -- i.e.
    the same host API used for get_loopback_device() above, and the one
    Windows Sound Settings / Teams/Zoom actually respect.

    Auto-detect deliberately does NOT use p.get_default_input_device_info():
    that call is host-API-agnostic and can silently resolve to a different
    device (e.g. an MME entry for the laptop's built-in mic array) than
    whatever is actually set as your WASAPI default input -- a Bluetooth/USB
    headset, say. Both opens succeed without error either way, so a mismatch
    doesn't crash anything -- it just means mic.wav is quietly near-silent,
    which the transcriber's VAD filter then reads as "no speech", producing
    zero "You:" lines with nothing in any log to explain why. (This is also
    why a manual override is worth having: auto-detect can still guess
    wrong.)
    """
    if device_index is not None:
        return p.get_device_info_by_index(device_index)
    wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
    return p.get_device_info_by_index(wasapi_info["defaultInputDevice"])


class LevelMonitor:
    """Opens a single input stream purely to drive a live level meter -- no
    file writing. Lets the GUI show 'yes, this device is actually picking
    you up' for a chosen source before committing to a real recording."""

    def __init__(self, device: dict):
        self._p = pyaudio.PyAudio()
        self.level = 0.0
        channels = int(device["maxInputChannels"])
        rate = int(device["defaultSampleRate"])

        def callback(in_data, frame_count, time_info, status):
            self.level = _level_from_chunk(in_data)
            return (None, pyaudio.paContinue)

        self._stream = self._p.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=device["index"],
            frames_per_buffer=CHUNK,
            stream_callback=callback,
        )

    def start(self):
        self._stream.start_stream()

    def stop(self):
        self._stream.stop_stream()
        self._stream.close()
        self._p.terminate()


class DualRecorder:
    """
    Records mic + system loopback to two WAV files at once.
    Call start(), then pause()/resume() any number of times, then stop().
    stop() blocks until both files are closed and returns (mic_path, sys_path).
    """

    def __init__(self, slug: str):
        RECORDINGS_DIR.mkdir(exist_ok=True)
        date_part = time.strftime("%Y-%m-%d")
        time_part = time.strftime("%H-%M-%S")
        session_name = f"{date_part}_{slug}_{time_part}" if slug else f"{date_part}_{time_part}"
        self.session_dir = RECORDINGS_DIR / session_name
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.mic_path = self.session_dir / "mic.wav"
        self.sys_path = self.session_dir / "system.wav"

        self._p = pyaudio.PyAudio()
        self._pause_event = threading.Event()  # set = paused
        self._stop_event = threading.Event()
        self._streams = []
        self._wave_files = []
        self._threads = []
        self.mic_device_name = None
        self.sys_device_name = None
        self.mic_level = 0.0  # 0.0-1.0, updated live from the audio callback
        self.sys_level = 0.0  # so a GUI/CLI can show "yes, it's actually hearing something"

    def _make_callback(self, wf: wave.Wave_write, level_attr: str):
        def callback(in_data, frame_count, time_info, status):
            if not self._pause_event.is_set():
                wf.writeframes(in_data)
            # Level is computed even while paused -- lets you see the mic is
            # still live and picking things up, independent of whether
            # you're currently choosing to record it.
            setattr(self, level_attr, _level_from_chunk(in_data))
            return (None, pyaudio.paContinue)
        return callback

    def _open_stream(self, device: dict, out_path: Path, level_attr: str):
        channels = int(device["maxInputChannels"])
        rate = int(device["defaultSampleRate"])

        wf = wave.open(str(out_path), "wb")
        wf.setnchannels(channels)
        wf.setsampwidth(self._p.get_sample_size(pyaudio.paInt16))
        wf.setframerate(rate)
        self._wave_files.append(wf)

        stream = self._p.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=device["index"],
            frames_per_buffer=CHUNK,
            stream_callback=self._make_callback(wf, level_attr),
        )
        self._streams.append(stream)
        return stream

    def start(self, mic_device_index: int | None = None, sys_device_index: int | None = None):
        mic_device = get_mic_device(self._p, mic_device_index)
        sys_device = get_loopback_device(self._p, sys_device_index)
        self.mic_device_name = mic_device["name"]
        self.sys_device_name = sys_device["name"]
        print(f"[recorder] mic device:    {self.mic_device_name!r} (index {mic_device['index']})")
        print(f"[recorder] system device: {self.sys_device_name!r} (index {sys_device['index']})")

        mic_stream = self._open_stream(mic_device, self.mic_path, "mic_level")
        sys_stream = self._open_stream(sys_device, self.sys_path, "sys_level")

        mic_stream.start_stream()
        sys_stream.start_stream()

    def get_levels(self) -> tuple[float, float]:
        """(mic_level, sys_level), each 0.0-1.0, current as of the last audio
        chunk processed (updates several times a second while recording)."""
        return self.mic_level, self.sys_level

    def pause(self):
        self._pause_event.set()

    def resume(self):
        self._pause_event.clear()

    def is_paused(self) -> bool:
        return self._pause_event.is_set()

    def stop(self):
        for stream in self._streams:
            stream.stop_stream()
            stream.close()
        for wf in self._wave_files:
            wf.close()
        self._p.terminate()
        return self.mic_path, self.sys_path
