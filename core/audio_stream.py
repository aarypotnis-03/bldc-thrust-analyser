"""
Audio Stream Manager.
Handles real-time audio input capture via sounddevice, automatic detection
of Micstream virtual audio devices, thread-safe circular buffering, and level metering.
"""

import threading
from typing import List, Dict, Any, Optional
import numpy as np
import sounddevice as sd


class AudioStreamManager:
    """
    Manages live microphone audio capture with thread-safe ring buffer.
    Specialized support for Micstream Virtual Audio Device.
    """

    def __init__(
        self,
        sample_rate: int = 48000,
        buffer_size: int = 16384,
        block_size: int = 2048,
    ):
        self.sample_rate = sample_rate
        self.buffer_size = buffer_size
        self.block_size = block_size

        self._stream: Optional[sd.InputStream] = None
        self._is_running = False
        self._lock = threading.Lock()

        # Preallocated ring buffer
        self._ring_buffer = np.zeros(self.buffer_size, dtype=np.float32)
        self._write_pos = 0

        # Current audio signal level metrics
        self._current_rms_db = -100.0
        self._active_device_index: Optional[int] = None

    @staticmethod
    def get_input_devices() -> List[Dict[str, Any]]:
        """
        Query and return a list of available audio input devices.
        """
        devices = sd.query_devices()
        input_devs = []
        for idx, dev in enumerate(devices):
            if dev.get("max_input_channels", 0) > 0:
                input_devs.append({
                    "index": idx,
                    "name": dev.get("name", f"Device {idx}"),
                    "channels": dev.get("max_input_channels"),
                    "default_samplerate": dev.get("default_samplerate", 48000),
                    "hostapi": dev.get("hostapi", 0),
                    "is_micstream": "micstream" in dev.get("name", "").lower(),
                })
        return input_devs

    @classmethod
    def find_micstream_device_index(cls) -> Optional[int]:
        """
        Find and return the device index of the Micstream virtual microphone if present.
        Prefers MME or DirectSound/WASAPI.
        """
        devices = cls.get_input_devices()
        # Look for micstream in name
        for dev in devices:
            if dev["is_micstream"]:
                return dev["index"]
        return None

    def start_stream(self, device_index: Optional[int] = None) -> bool:
        """
        Start non-blocking real-time audio capture on the specified or default device.
        """
        with self._lock:
            if self._is_running:
                return True

            if device_index is None:
                device_index = self.find_micstream_device_index()

            # Fallback to system default input if Micstream not specified or found
            try:
                target_sr = self.sample_rate
                # Check device's supported rate
                if device_index is not None:
                    dev_info = sd.query_devices(device_index)
                    def_sr = int(dev_info.get("default_samplerate", 48000))
                    if def_sr in (44100, 48000, 96000):
                        target_sr = def_sr

                self._stream = sd.InputStream(
                    device=device_index,
                    channels=1,
                    samplerate=target_sr,
                    blocksize=self.block_size,
                    dtype="float32",
                    callback=self._audio_callback,
                )
                self._stream.start()
                self.sample_rate = target_sr
                self._active_device_index = device_index
                self._is_running = True
                return True
            except Exception as e:
                print(f"Error starting audio stream on device {device_index}: {e}")
                self._is_running = False
                self._stream = None
                return False

    def stop_stream(self):
        """Stop audio capture."""
        with self._lock:
            if self._stream is not None:
                try:
                    self._stream.stop()
                    self._stream.close()
                except Exception as e:
                    print(f"Error closing stream: {e}")
                finally:
                    self._stream = None
            self._is_running = False
            self._current_rms_db = -100.0

    def is_streaming(self) -> bool:
        """Check if audio stream is currently active."""
        return self._is_running

    def get_active_device_index(self) -> Optional[int]:
        """Get the active audio input device index."""
        return self._active_device_index

    def get_audio_buffer(self, n_samples: int = 8192) -> np.ndarray:
        """
        Thread-safely retrieve the most recent n_samples from the ring buffer.
        """
        n_samples = min(n_samples, self.buffer_size)
        with self._lock:
            # Unroll circular buffer
            pos = self._write_pos
            if pos >= n_samples:
                return self._ring_buffer[pos - n_samples : pos].copy()
            else:
                part1 = self._ring_buffer[self.buffer_size - (n_samples - pos) :]
                part2 = self._ring_buffer[:pos]
                return np.concatenate((part1, part2))

    def get_current_level_db(self) -> float:
        """Get current RMS level in dBFS."""
        return self._current_rms_db

    def feed_synthetic_chunk(self, chunk: np.ndarray):
        """
        Manually feed an audio chunk into the buffer (used for simulation / testing).
        """
        self._audio_callback(chunk.reshape(-1, 1), len(chunk), None, None)

    def _audio_callback(self, indata, frames, time_info, status):
        """SoundDevice real-time input stream callback."""
        if status:
            pass  # Overflow or underflow

        # Extract mono audio
        if indata.ndim > 1:
            data = indata[:, 0].astype(np.float32)
        else:
            data = indata.astype(np.float32)

        # Calculate RMS & level in dBFS
        rms = np.sqrt(np.mean(data**2)) + 1e-12
        self._current_rms_db = float(np.clip(20.0 * np.log10(rms), -100.0, 0.0))

        # Write to circular buffer
        n = len(data)
        with self._lock:
            if self._write_pos + n <= self.buffer_size:
                self._ring_buffer[self._write_pos : self._write_pos + n] = data
                self._write_pos += n
            else:
                first_part = self.buffer_size - self._write_pos
                self._ring_buffer[self._write_pos :] = data[:first_part]
                second_part = n - first_part
                self._ring_buffer[:second_part] = data[first_part:]
                self._write_pos = second_part
