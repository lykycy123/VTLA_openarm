"""Bounded Xense acquisition and causal matching to the collector clock."""

from collections import deque
from dataclasses import dataclass
from datetime import datetime
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import re
import threading
import time
import zlib

import cv2
import numpy as np
import yaml


class TactileUnavailable(RuntimeError):
    pass


def load_settings(section, repo_dir):
    if not section.get('enabled', False):
        return {}
    settings = {'fps': 30.0, 'max_age_s': 0.1, 'startup_timeout_s': 15.0}
    for name in settings:
        settings[name] = float(section.get(name, settings[name]))
        if not math.isfinite(settings[name]) or settings[name] <= 0:
            raise ValueError(f'tactile.{name} must be finite and positive')
    if settings['fps'] > 120 or settings['max_age_s'] >= 1:
        raise ValueError('tactile requires fps <= 120 and max_age_s < 1 second')
    settings['preview'] = section.get('preview', True)
    settings['stream_timeout_s'] = float(section.get('stream_timeout_s', 1.0))
    if not math.isfinite(settings['stream_timeout_s']) or settings['stream_timeout_s'] <= settings['max_age_s']:
        raise ValueError('tactile.stream_timeout_s must be finite and greater than max_age_s')
    if not isinstance(settings['preview'], bool):
        raise ValueError('tactile.preview must be true or false')
    depth_range = np.asarray(section.get('depth_range_mm', [0.0, 0.3]), dtype=float)
    if depth_range.shape != (2,) or not np.isfinite(depth_range).all() or depth_range[0] >= depth_range[1]:
        raise ValueError('tactile.depth_range_mm requires finite MIN < MAX')
    settings['depth_range_mm'] = depth_range.tolist()
    path = Path(section.get('devices_file', 'data_collection/tactile.local.yaml')).expanduser()
    if not path.is_absolute():
        path = repo_dir / path
    if not path.is_file():
        raise ValueError(f'Tactile device config missing: {path}; copy tactile.local.yaml.example and fill serials')
    with path.open(encoding='utf-8') as source:
        document = yaml.safe_load(source) or {}
    if not isinstance(document, dict):
        raise ValueError('Tactile device config must be a YAML mapping')
    devices = document.get('sensors')
    if not isinstance(devices, dict) or not devices:
        raise ValueError('Tactile device config requires a nonempty sensors mapping')
    serials = []
    for name, device in devices.items():
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', name):
            raise ValueError(f'Invalid tactile sensor name: {name!r}')
        serial = device.get('serial') if isinstance(device, dict) else None
        if not isinstance(serial, str) or not serial.strip() or serial.startswith('REPLACE_'):
            raise ValueError(f'Missing actual serial for tactile sensor {name}')
        serials.append(serial)
    if len(set(serials)) != len(serials):
        raise ValueError('Each tactile sensor must have a unique serial')
    settings['sensors'] = {name: {'serial': devices[name]['serial']} for name in sorted(devices)}
    guard = section.get('force_guard', {})
    if not isinstance(guard, dict) or not isinstance(guard.get('enabled', False), bool):
        raise ValueError('tactile.force_guard must contain a boolean enabled')
    settings['force_guard'] = dict(guard)
    if guard.get('enabled', False):
        if guard.get('force_unit') != 'N':
            raise ValueError('Verify ForceResultant force units, then set tactile.force_guard.force_unit: N')
        limit = float(guard.get('limit_n', 5.0))
        if not math.isfinite(limit) or limit <= 0:
            raise ValueError('tactile.force_guard.limit_n must be finite and positive')
        if not set(settings['sensors']).issubset({'right_finger', 'right_left_finger'}):
            raise ValueError('Right gripper force guard requires explicitly mapped right-hand fingers')
        settings['force_guard']['limit_n'] = limit
    return settings


def force_guard_payload(samples, errors, limit_n):
    forces = [float(np.linalg.norm(sample.force_resultant[:3])) for sample in samples.values() if sample is not None]
    ready = bool(samples) and not errors and len(forces) == len(samples) and all(math.isfinite(force) for force in forces)
    return [1.0, float(ready), max(forces) if ready else 0.0, float(limit_n)]


@dataclass(frozen=True)
class ForceSample:
    force_resultant: np.ndarray
    received: float


@dataclass(frozen=True)
class TactileSample:
    sample_id: int
    image: bytes
    image_shape: tuple
    force_resultant: np.ndarray
    received: float
    available: float
    sdk_timestamp: float
    capture_timestamp: float
    depth: bytes
    depth_shape: tuple
    depth_dtype: str

    def decode_depth(self):
        return np.frombuffer(zlib.decompress(self.depth), dtype=np.dtype(self.depth_dtype)).reshape(self.depth_shape)


class Journal:
    def __init__(self, directory):
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / (datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.jsonl')
        self._file = self.path.open('x', encoding='utf-8')
        self._lock = threading.Lock()

    def write(self, event, **fields):
        record = {'event': event, 'wall_time': time.time(), 'perf_counter': time.perf_counter(), **fields}
        with self._lock:
            self._file.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + '\n')
            self._file.flush()

    def close(self):
        with self._lock:
            self._file.close()


class TactileReader:
    def __init__(self, name, serial, settings, journal):
        self.name = name
        self.serial = serial
        self.settings = settings
        self.journal = journal
        self.sdk_version = 'unknown'
        self.error = None
        self.started = time.perf_counter()
        self._samples = deque(maxlen=math.ceil(settings['fps']) + 3)
        self._force_sample = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name=f'tactile-{name}', daemon=True)

    def start(self):
        self._thread.start()

    def snapshot(self):
        with self._lock:
            return (self._samples[-1] if self._samples else None), self.error

    def select(self, timestamp):
        with self._lock:
            if self.error is not None:
                raise TactileUnavailable(f'{self.name}: {self.error}')
            sample = next((item for item in reversed(self._samples) if item.available <= timestamp), None)
        if sample is None:
            elapsed = timestamp - self.started
            state = 'startup timed out' if elapsed > self.settings['startup_timeout_s'] else 'not ready'
            raise TactileUnavailable(f'{self.name}: {state}; no completed sample before main frame')
        age = timestamp - sample.received
        if age < 0 or timestamp-sample.available > self.settings.get('stream_timeout_s', 1.0):
            raise TactileUnavailable(f'{self.name}: tactile stream stopped, age={age:.3f}s')
        return sample

    def select_force(self, timestamp):
        with self._lock:
            sample, error = self._force_sample, self.error
        if error is not None:
            raise TactileUnavailable(f'{self.name}: {error}')
        if sample is None:
            raise TactileUnavailable(f'{self.name}: force not ready')
        age = timestamp - sample.received
        if not 0 <= age <= self.settings['max_age_s']:
            raise TactileUnavailable(f'{self.name}: stale force, age={age:.3f}s')
        return sample

    def request_stop(self):
        self._stop.set()

    def join(self):
        self._thread.join(timeout=5)
        if self._thread.is_alive():
            raise RuntimeError(f'{self.name}: SDK still blocked during shutdown')

    def _run(self):
        sensor = None
        try:
            from xensesdk import Sensor
            self.sdk_version = importlib.metadata.version('xensesdk')
            self.journal.write('opening', name=self.name, serial=self.serial,
                               sdk_version=self.sdk_version, outputs=['Rectify', 'Depth', 'ForceResultant', 'TimeStamp', 'CaptureTimeStamp'])
            devices = Sensor.scanSerialNumber()
            if self.serial not in devices:
                raise TactileUnavailable(f'serial {self.serial} not connected; available={devices}')
            sensor = Sensor.create(self.serial)
            if sensor is None:
                raise TactileUnavailable('Sensor.create returned None')
            self.journal.write('opened', name=self.name, serial=self.serial)
            previous_stamp = None
            previous_capture = None
            last_fresh = time.perf_counter()
            sample_id = 0
            while not self._stop.is_set():
                started = time.perf_counter()
                image, depth, force, stamp, capture_stamp = sensor.selectSensorInfo(
                    Sensor.OutputType.Rectify, Sensor.OutputType.Depth, Sensor.OutputType.ForceResultant,
                    Sensor.OutputType.TimeStamp, Sensor.OutputType.CaptureTimeStamp,
                )
                received = time.perf_counter()
                image = np.asarray(image)
                depth = np.asarray(depth)
                force = np.asarray(force)
                stamp, capture_stamp = float(stamp), float(capture_stamp)
                if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8 or not image.size:
                    raise TactileUnavailable(f'invalid image {image.shape}/{image.dtype}')
                if depth.shape != image.shape[:2] or not np.issubdtype(depth.dtype, np.floating) or not np.isfinite(depth).all():
                    raise TactileUnavailable(f'invalid Depth {depth.shape}/{depth.dtype}')
                if force.shape != (6,) or not np.issubdtype(force.dtype, np.floating) or not np.isfinite(force).all():
                    raise TactileUnavailable(f'invalid ForceResultant {force.shape}/{force.dtype}')
                if not math.isfinite(stamp) or not math.isfinite(capture_stamp):
                    raise TactileUnavailable('nonfinite SDK timestamp')
                if previous_stamp is not None and stamp < previous_stamp:
                    raise TactileUnavailable('SDK timestamp moved backwards')
                if previous_capture is not None and capture_stamp < previous_capture:
                    raise TactileUnavailable('Capture timestamp moved backwards')
                if previous_stamp is not None and (stamp == previous_stamp or capture_stamp == previous_capture):
                    self.journal.write('duplicate', name=self.name, sdk_timestamp=stamp, read_s=received-started)
                else:
                    force = force.copy()
                    force.setflags(write=False)
                    with self._lock:
                        self._force_sample = ForceSample(force, received)
                    if previous_stamp is not None and received-last_fresh > self.settings['max_age_s']:
                        self.journal.write('acquisition_gap', name=self.name, gap_s=received-last_fresh,
                                           max_age_s=self.settings['max_age_s'])
                    success, encoded = cv2.imencode('.png', image, [cv2.IMWRITE_PNG_COMPRESSION, 3])
                    if not success:
                        raise TactileUnavailable('PNG encoding failed')
                    payload = encoded.tobytes()
                    depth_bytes = depth.tobytes()
                    compressed_depth = zlib.compress(depth_bytes, level=1)
                    sample_id += 1
                    sample = TactileSample(sample_id, payload, tuple(image.shape), force,
                                            received, time.perf_counter(), stamp, capture_stamp,
                                            compressed_depth, tuple(depth.shape), depth.dtype.str)
                    with self._lock:
                        self._samples.append(sample)
                    previous_stamp, previous_capture, last_fresh = stamp, capture_stamp, received
                    self.journal.write('sample', name=self.name, serial=self.serial, sample_id=sample_id,
                                       received=received, available=sample.available, sdk_timestamp=stamp,
                                       capture_timestamp=capture_stamp, read_s=received-started,
                                       encode_s=sample.available-received, image_bytes=len(payload),
                                       shape=list(image.shape), image_sha256=hashlib.sha256(image.tobytes()).hexdigest(),
                                       depth_shape=list(depth.shape), depth_dtype=depth.dtype.str,
                                       depth_bytes=len(compressed_depth), depth_min_mm=float(depth.min()),
                                       depth_max_mm=float(depth.max()), depth_sha256=hashlib.sha256(depth_bytes).hexdigest(),
                                       force_resultant=force.tolist())
                self._stop.wait(max(0, 1/self.settings['fps']-(time.perf_counter()-started)))
        except Exception as exc:
            with self._lock:
                self.error = f'{type(exc).__name__}: {exc}'
            self.journal.write('error', name=self.name, message=self.error)
        finally:
            if sensor is not None:
                try:
                    sensor.release()
                    self.journal.write('released', name=self.name)
                except Exception as exc:
                    with self._lock:
                        self.error = f'release failed: {exc}'
                    self.journal.write('error', name=self.name, message=self.error)


class TactilePool:
    def __init__(self, settings, datasets_dir):
        self.settings = settings
        self.journal = Journal(datasets_dir / 'tactile_logs') if settings else None
        self.readers = {
            name: TactileReader(name, device['serial'], settings, self.journal)
            for name, device in settings.get('sensors', {}).items()
        }
        for reader in self.readers.values():
            reader.start()

    def select(self, timestamp):
        return {name: reader.select(timestamp) for name, reader in self.readers.items()}

    def select_optional(self, timestamp):
        samples = {}
        errors = {}
        for name, reader in self.readers.items():
            try:
                samples[name] = reader.select(timestamp)
            except TactileUnavailable as exc:
                samples[name] = None
                errors[name] = str(exc)
        return samples, errors

    def select_force_optional(self, timestamp):
        samples = {}
        errors = {}
        for name, reader in self.readers.items():
            try:
                samples[name] = reader.select_force(timestamp)
            except TactileUnavailable as exc:
                samples[name] = None
                errors[name] = str(exc)
        return samples, errors

    def record(self, event, **fields):
        if self.journal is not None:
            self.journal.write(event, **fields)

    def metadata(self):
        return {name: {'serial': reader.serial, 'sdk_version': reader.sdk_version}
                for name, reader in self.readers.items()}

    def close(self):
        for reader in self.readers.values():
            reader.request_stop()
        errors = []
        for reader in self.readers.values():
            try:
                reader.join()
            except RuntimeError as exc:
                errors.append(str(exc))
        if errors:
            raise RuntimeError('; '.join(errors))
        if self.journal is not None:
            self.journal.close()
