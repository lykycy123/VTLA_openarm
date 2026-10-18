#!/usr/bin/env python3
"""Monitor one Xense tactile sensor without commanding robot hardware."""

import argparse
from datetime import datetime
import json
import math
import os
from pathlib import Path
import signal
import sys
import time


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial', help='Sensor serial; auto-select only if exactly one is connected')
    parser.add_argument('--list', action='store_true', help='List connected sensors and exit')
    parser.add_argument('--headless', action='store_true', help='No OpenCV window')
    parser.add_argument('--fps', type=float, default=30, help='Maximum polling rate (default: 30)')
    parser.add_argument('--depth-range', type=float, nargs=2, default=(0.0, 0.3),
                        metavar=('MIN', 'MAX'), help='Fixed display range in SDK units (default: 0 0.3)')
    parser.add_argument('--frames', type=int, default=0, help='Stop after N frames; 0 runs until interrupted')
    parser.add_argument('--log', type=Path, help='JSONL path; default: datasets/xense/<timestamp>/monitor.jsonl')
    parser.add_argument('--snapshot-dir', type=Path, help='Save final rectify.png, preview.png and data.npz')
    args = parser.parse_args()
    if not math.isfinite(args.fps) or args.fps <= 0 or args.frames < 0:
        parser.error('--fps must be finite and positive; --frames must be nonnegative')
    if not all(math.isfinite(value) for value in args.depth_range) or args.depth_range[0] >= args.depth_range[1]:
        parser.error('--depth-range requires finite MIN < MAX')
    return args


def emit(log_file, event, **fields):
    record = dict(time=datetime.now().astimezone().isoformat(), event=event, **fields)
    log_file.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + '\n')
    log_file.flush()


def main():
    args = arguments()
    depth_low, depth_high = args.depth_range
    import cv2
    import numpy as np
    from xensesdk import Sensor

    devices = Sensor.scanSerialNumber()
    print('Connected sensors:', devices, flush=True)
    if args.list:
        return 0
    if args.serial is None:
        if len(devices) != 1:
            raise RuntimeError('Expected exactly one sensor; use --list and --serial SERIAL')
        args.serial = sorted(devices)[0]
    if args.serial not in devices:
        raise RuntimeError(f'Sensor {args.serial!r} not connected; available: {devices}')
    if not args.headless and sys.platform.startswith('linux') and not (
        os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')
    ):
        raise RuntimeError('No graphical display; use --headless')

    log_path = args.log or (
        Path(__file__).resolve().parents[1] / 'datasets' / 'xense'
        / datetime.now().strftime('%Y%m%d_%H%M%S_%f') / 'monitor.jsonl'
    )
    log_path.parent.mkdir(parents=True, exist_ok=True)
    running = True

    def stop(signum, frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    sensor = None
    count = 0
    title = f'Xense {args.serial} | q / Esc: quit'
    with log_path.open('x', encoding='utf-8') as log_file:
        try:
            started = time.monotonic()
            emit(log_file, 'opening', serial=args.serial, camera=devices[args.serial],
                 fps_limit=args.fps, headless=args.headless, depth_range=args.depth_range)
            sensor = Sensor.create(args.serial)
            emit(log_file, 'opened', duration_s=time.monotonic() - started)
            print(f'Monitoring {args.serial}; JSONL: {log_path}', flush=True)
            previous_stamp = None
            last_fresh = time.monotonic()
            last_report = last_fresh
            report_count = 0
            actual_fps = 0.0
            while running and (args.frames == 0 or count < args.frames):
                frame_start = time.monotonic()
                image, depth, wrench, stamp = sensor.selectSensorInfo(
                    Sensor.OutputType.Rectify, Sensor.OutputType.Depth,
                    Sensor.OutputType.ForceResultant, Sensor.OutputType.TimeStamp,
                )
                read_seconds = time.monotonic() - frame_start
                image = np.asarray(image)
                depth = np.asarray(depth)
                wrench = np.asarray(wrench).reshape(-1)
                stamp = float(stamp)
                if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
                    raise RuntimeError(f'Invalid image: {image.shape}, {image.dtype}')
                if depth.shape != image.shape[:2] or wrench.size != 6:
                    raise RuntimeError(f'Invalid depth/wrench shape: {depth.shape}, {wrench.shape}')
                if not (np.isfinite(depth).all() and np.isfinite(wrench).all() and math.isfinite(stamp)):
                    raise RuntimeError('Sensor returned non-finite data')
                if previous_stamp is not None and stamp < previous_stamp:
                    raise RuntimeError('Sensor timestamp moved backwards')
                fresh = previous_stamp is None or stamp > previous_stamp
                if fresh:
                    last_fresh = time.monotonic()
                elif time.monotonic() - last_fresh > 3:
                    raise RuntimeError('Sensor timestamp stalled for over 3 seconds')
                previous_stamp = stamp
                count += 1
                report_count += 1
                depth_min, depth_max = float(depth.min()), float(depth.max())
                emit(log_file, 'frame', serial=args.serial, frame=count, sensor_timestamp=stamp,
                     fresh=fresh, read_s=read_seconds, shape=list(image.shape),
                     depth_min=depth_min, depth_max=depth_max, wrench=wrench.tolist())
                now = time.monotonic()
                if now - last_report >= 1:
                    actual_fps = report_count / (now - last_report)
                    print(f'{args.serial} frame={count} fps={actual_fps:.1f} '
                          f'depth=[{depth_min:.6g}, {depth_max:.6g}] '
                          f'wrench={np.array2string(wrench, precision=4)}', flush=True)
                    last_report, report_count = now, 0
                need_preview = not args.headless or args.snapshot_dir is not None
                if need_preview:
                    depth_u8 = (np.clip((depth - depth_low) / (depth_high - depth_low), 0, 1) * 255).astype(np.uint8)
                    heatmap = cv2.applyColorMap(depth_u8, cv2.COLORMAP_TURBO)
                    preview = np.hstack((image, heatmap))
                    labels = [f'{args.serial} | {actual_fps:.1f} fps | frame {count}',
                              f'Depth: {depth_min:.5g} .. {depth_max:.5g} | fixed scale: {depth_low:g} .. {depth_high:g} (SDK)',
                              'Wrench (SDK order/units): ' + ' '.join(f'{value:.4g}' for value in wrench)]
                    preview = cv2.copyMakeBorder(preview, 85, 0, 0, 0, cv2.BORDER_CONSTANT)
                    for index, text in enumerate(labels):
                        cv2.putText(preview, text, (8, 23 + index * 25), cv2.FONT_HERSHEY_SIMPLEX,
                                    0.48, (255, 255, 255), 1, cv2.LINE_AA)
                if not args.headless:
                    if count == 1:
                        cv2.namedWindow(title, cv2.WINDOW_NORMAL)
                        cv2.resizeWindow(title, 800, 785)
                    cv2.imshow(title, preview)
                    if (cv2.waitKey(1) & 0xFF) in (27, ord('q'), ord('Q')):
                        running = False
                    if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                        running = False
                time.sleep(max(0, 1 / args.fps - (time.monotonic() - frame_start)))
            if count == 0:
                raise RuntimeError('No frames captured')
            if args.snapshot_dir is not None:
                args.snapshot_dir.mkdir(parents=True, exist_ok=True)
                for filename, pixels in [('rectify.png', image), ('preview.png', preview)]:
                    path = args.snapshot_dir / filename
                    if not cv2.imwrite(str(path), pixels):
                        raise RuntimeError(f'Failed to write {path}')
                np.savez_compressed(args.snapshot_dir / 'data.npz', rectify=image, depth=depth,
                                    wrench=wrench, sensor_timestamp=stamp, serial=args.serial,
                                    depth_range=np.asarray(args.depth_range))
                emit(log_file, 'snapshot', directory=str(args.snapshot_dir.resolve()))
            emit(log_file, 'complete', frames=count)
            return 0
        except Exception as exc:
            emit(log_file, 'error', error_type=type(exc).__name__, message=str(exc), frames=count)
            raise
        finally:
            try:
                if sensor is not None:
                    sensor.release()
                    emit(log_file, 'released')
            finally:
                if not args.headless:
                    cv2.destroyAllWindows()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr, flush=True)
        sys.exit(1)
