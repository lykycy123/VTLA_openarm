#!/usr/bin/env python3
"""Monitor configured Xense fingers without commanding robot hardware."""

import argparse
from datetime import datetime
import json
import math
import os
from pathlib import Path
import signal
import sys
import time

import cv2
import numpy as np


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial', action='append', help='Sensor serial; repeat for multiple sensors, overrides device config')
    parser.add_argument('--devices-file', type=Path, help='Sensor name/serial YAML; defaults to data_collection/tactile.local.yaml if present')
    parser.add_argument('--list', action='store_true', help='List connected sensors and exit')
    parser.add_argument('--headless', action='store_true', help='No OpenCV window')
    parser.add_argument('--fps', type=float, default=30, help='Maximum polling rate per sensor (default: 30)')
    parser.add_argument('--depth-range', type=float, nargs=2, default=(0.0, 0.3), metavar=('MIN', 'MAX'),
                        help='Fixed display range in SDK units (default: 0 0.3)')
    parser.add_argument('--frames', type=int, default=0, help='Stop after N polling cycles; 0 runs until interrupted')
    parser.add_argument('--log', type=Path, help='JSONL path; default: datasets/xense/<timestamp>/monitor.jsonl')
    parser.add_argument('--snapshot-dir', type=Path, help='Save final images/NPZ; per-finger subdirectories for multiple sensors')
    args = parser.parse_args()
    if not math.isfinite(args.fps) or args.fps <= 0 or args.frames < 0:
        parser.error('--fps must be finite and positive; --frames must be nonnegative')
    if not all(math.isfinite(value) for value in args.depth_range) or args.depth_range[0] >= args.depth_range[1]:
        parser.error('--depth-range requires finite MIN < MAX')
    if args.serial and args.devices_file:
        parser.error('Choose --serial or --devices-file, not both')
    if args.serial and len(set(args.serial)) != len(args.serial):
        parser.error('Duplicate --serial values')
    return args


def emit(log_file, event, **fields):
    record = dict(time=datetime.now().astimezone().isoformat(), event=event, **fields)
    log_file.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + '\n')
    log_file.flush()


def targets(args, devices):
    if args.serial:
        return {serial: serial for serial in args.serial}
    path = args.devices_file or Path(__file__).resolve().parents[1] / 'data_collection/tactile.local.yaml'
    if path.is_file():
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'data_collection'))
        from tactile import load_settings
        settings = load_settings({'enabled': True, 'devices_file': str(path.resolve())}, Path.cwd())
        names = sorted(settings['sensors'], key=lambda name: (name != 'right_left_finger', name))
        return {name: settings['sensors'][name]['serial'] for name in names}
    if args.devices_file:
        raise RuntimeError(f'Device config missing: {path}')
    if not devices:
        raise RuntimeError('No sensors connected')
    return {serial: serial for serial in sorted(devices)}


class SensorMonitor:
    def __init__(self, name, serial, args, log_file):
        self.name = name
        self.serial = serial
        self.args = args
        self.log_file = log_file
        self.sensor = None
        self.error = None
        self.count = 0
        self.stamp = None
        self.last_fresh = time.monotonic()
        self.last_report = self.last_fresh
        self.report_count = 0
        self.actual_fps = 0.0
        self.image = None
        self.depth = None
        self.wrench = None
        self.preview = None

    def fail(self, exc):
        self.error = f'{type(exc).__name__}: {exc}'
        emit(self.log_file, 'error', name=self.name, serial=self.serial, message=self.error, frames=self.count)
        print(f'ERROR {self.name} ({self.serial}): {self.error}', file=sys.stderr, flush=True)

    def read(self, output_types):
        started = time.monotonic()
        image, depth, wrench, stamp = self.sensor.selectSensorInfo(*output_types)
        read_seconds = time.monotonic() - started
        image, depth, wrench = np.asarray(image), np.asarray(depth), np.asarray(wrench).reshape(-1)
        stamp = float(stamp)
        if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
            raise RuntimeError(f'Invalid image: {image.shape}, {image.dtype}')
        if depth.shape != image.shape[:2] or wrench.size != 6:
            raise RuntimeError(f'Invalid depth/wrench shape: {depth.shape}, {wrench.shape}')
        if not (np.isfinite(depth).all() and np.isfinite(wrench).all() and math.isfinite(stamp)):
            raise RuntimeError('Sensor returned non-finite data')
        if self.stamp is not None and stamp < self.stamp:
            raise RuntimeError('Sensor timestamp moved backwards')
        fresh = self.stamp is None or stamp > self.stamp
        if fresh:
            self.last_fresh = time.monotonic()
        elif time.monotonic() - self.last_fresh > 3:
            raise RuntimeError('Sensor timestamp stalled for over 3 seconds')
        self.image, self.depth, self.wrench, self.stamp = image.copy(), depth.copy(), wrench.copy(), stamp
        self.count += 1
        self.report_count += 1
        emit(self.log_file, 'frame', name=self.name, serial=self.serial, frame=self.count, sensor_timestamp=stamp,
             fresh=fresh, read_s=read_seconds, shape=list(image.shape), depth_min=float(depth.min()),
             depth_max=float(depth.max()), wrench=wrench.tolist())
        now = time.monotonic()
        self.actual_fps = self.report_count / max(now - self.last_report, 1e-9)
        if now - self.last_report >= 1:
            print(f'{self.name} {self.serial} frame={self.count} fps={self.actual_fps:.1f} '
                  f'wrench={np.array2string(wrench, precision=4)}', flush=True)
            self.last_report, self.report_count = now, 0

    def render(self):
        panel = np.zeros((785, 800, 3), dtype=np.uint8)
        depth_low, depth_high = self.args.depth_range
        if self.image is not None:
            depth_u8 = (np.clip((self.depth - depth_low) / (depth_high - depth_low), 0, 1) * 255).astype(np.uint8)
            heatmap = cv2.applyColorMap(depth_u8, cv2.COLORMAP_TURBO)
            panel[85:] = cv2.resize(np.hstack((self.image, heatmap)), (800, 700))
        label = {'right_left_finger': 'Right hand / LEFT finger', 'right_finger': 'Right hand / RIGHT finger'}.get(self.name, self.name)
        stale = time.monotonic() - self.last_fresh > .1
        color = (40, 40, 240) if self.error or stale else (40, 210, 40)
        status = 'MISSING / ERROR' if self.error else 'STALE' if stale else 'OK'
        depth_text = '--' if self.depth is None else f'{self.depth.min():.4g} .. {self.depth.max():.4g}'
        lines = [f'{label} | {self.serial} | {status} | {self.actual_fps:.1f} fps | #{self.count}',
                 f'Depth: {depth_text} | fixed: {depth_low:g} .. {depth_high:g} (SDK) | q / Esc: quit all',
                 'Wrench (SDK order/units): --' if self.wrench is None else
                 'Wrench (SDK order/units): ' + ' '.join(f'{value:.4g}' for value in self.wrench)]
        for index, text in enumerate(lines):
            cv2.putText(panel, text[:110], (8, 23 + index*25), cv2.FONT_HERSHEY_SIMPLEX, .46, color, 1, cv2.LINE_AA)
        if self.error:
            cv2.rectangle(panel, (0, 85), (800, 120), (0, 0, 100), -1)
            cv2.putText(panel, self.error[:108], (8, 108), cv2.FONT_HERSHEY_SIMPLEX, .43, (255, 255, 255), 1, cv2.LINE_AA)
        self.preview = panel
        return panel

    def snapshot(self, directory):
        if self.image is None:
            return
        directory.mkdir(parents=True, exist_ok=True)
        for filename, pixels in [('rectify.png', self.image), ('preview.png', self.render())]:
            if not cv2.imwrite(str(directory / filename), pixels):
                raise RuntimeError(f'Failed to write {directory / filename}')
        np.savez_compressed(directory / 'data.npz', rectify=self.image, depth=self.depth, wrench=self.wrench,
                            sensor_timestamp=self.stamp, serial=self.serial, name=self.name,
                            depth_range=np.asarray(self.args.depth_range))
        emit(self.log_file, 'snapshot', name=self.name, serial=self.serial, directory=str(directory.resolve()))


def main():
    args = arguments()
    from xensesdk import Sensor
    devices = Sensor.scanSerialNumber()
    print('Connected sensors:', devices, flush=True)
    if args.list:
        return 0
    selected = targets(args, devices)
    if not args.headless and sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        raise RuntimeError('No graphical display; use --headless')
    log_path = args.log or (Path(__file__).resolve().parents[1] / 'datasets' / 'xense'
                            / datetime.now().strftime('%Y%m%d_%H%M%S_%f') / 'monitor.jsonl')
    log_path.parent.mkdir(parents=True, exist_ok=True)
    running = True

    def stop(signum, frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    title = 'Xense tactile | q / Esc: quit all'
    created = False
    cycles = 0
    with log_path.open('x', encoding='utf-8') as log_file:
        monitors = [SensorMonitor(name, serial, args, log_file) for name, serial in selected.items()]
        try:
            for monitor in monitors:
                try:
                    started = time.monotonic()
                    emit(log_file, 'opening', name=monitor.name, serial=monitor.serial, fps_limit=args.fps,
                         headless=args.headless, depth_range=args.depth_range)
                    if monitor.serial not in devices:
                        raise RuntimeError(f'Sensor not connected; available: {devices}')
                    monitor.sensor = Sensor.create(monitor.serial)
                    emit(log_file, 'opened', name=monitor.name, serial=monitor.serial, duration_s=time.monotonic()-started)
                except Exception as exc:
                    monitor.fail(exc)
            output_types = (Sensor.OutputType.Rectify, Sensor.OutputType.Depth,
                            Sensor.OutputType.ForceResultant, Sensor.OutputType.TimeStamp)
            for monitor in monitors:
                monitor.last_report = time.monotonic()
            while running and (args.frames == 0 or cycles < args.frames):
                started = time.monotonic()
                for monitor in monitors:
                    if monitor.error is None:
                        try:
                            monitor.read(output_types)
                        except Exception as exc:
                            monitor.fail(exc)
                cycles += 1
                if not args.headless:
                    if created and cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                        break
                    if not created:
                        cv2.namedWindow(title, cv2.WINDOW_NORMAL)
                        cv2.resizeWindow(title, min(800*len(monitors), 1400), 785)
                        created = True
                    cv2.imshow(title, np.hstack([monitor.render() for monitor in monitors]))
                    if (cv2.waitKey(1) & 0xFF) in (27, ord('q'), ord('Q')):
                        break
                    if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                        break
                elif all(monitor.error for monitor in monitors):
                    break
                time.sleep(max(0, 1/args.fps - (time.monotonic()-started)))
            if args.snapshot_dir:
                for monitor in monitors:
                    directory = args.snapshot_dir / monitor.name if len(monitors) > 1 else args.snapshot_dir
                    monitor.snapshot(directory)
            emit(log_file, 'complete', frames=cycles,
                 sensors={monitor.name: {'serial': monitor.serial, 'frames': monitor.count, 'error': monitor.error} for monitor in monitors})
        finally:
            for monitor in monitors:
                if monitor.sensor is not None:
                    try:
                        monitor.sensor.release()
                        emit(log_file, 'released', name=monitor.name, serial=monitor.serial)
                    except Exception as exc:
                        monitor.fail(exc)
            if created:
                cv2.destroyAllWindows()
        return 1 if any(monitor.error or monitor.count == 0 for monitor in monitors) else 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr, flush=True)
        sys.exit(1)
