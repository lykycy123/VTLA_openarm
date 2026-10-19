"""Main-thread preview of the collector's existing tactile cache."""

import os
import sys
import time

import cv2
import numpy as np


class TactilePreview:
    title = 'Data collection - tactile | SPACE: start/save | ESC: exit'

    def __init__(self, node):
        if sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
            raise RuntimeError('Tactile preview needs a desktop; set tactile.preview: false for headless collection')
        self.node = node
        self._last_draw = 0.0
        self._decoded = {}
        self._created = False

    def update(self):
        if self._created and cv2.getWindowProperty(self.title, cv2.WND_PROP_VISIBLE) < 1:
            self.node.request_shutdown()
            return
        now = time.perf_counter()
        if now - self._last_draw < 0.1:
            return
        self._last_draw = now
        with self.node._lock:
            recording = self.node._recording
            saving = self.node._saving
            failures = self.node.episode.missing_reasons.copy()
            missing_counts = self.node.episode.missing_counts.copy()
            frames = self.node.episode.frame_count
            outcome = self.node._tactile_episode_outcome
            matches = {name: samples[-1] if samples else None
                       for name, samples in self.node.episode.tactile.items()}
            last_main = self.node.episode.timestamp[-1] if frames else None
        status = 'SAVING' if saving else 'RECORDING' if recording else 'READY'
        panels = []
        names = sorted(self.node._tactile.readers, key=lambda name: (name != 'right_left_finger', name))
        for name in names:
            reader = self.node._tactile.readers[name]
            failure = failures.get(name)
            had_missing = failure is not None
            sample, error = reader.snapshot()
            age = now - sample.received if sample is not None else None
            stopped = sample is not None and now-sample.available > reader.settings.get('stream_timeout_s', 1.0)
            missing = error is not None or sample is None or stopped
            delayed = not missing and age > reader.settings['max_age_s']
            color = (40, 40, 240) if missing else (40, 190, 240) if delayed or had_missing else (40, 210, 40)
            panel = np.zeros((1040, 800, 3), dtype=np.uint8)
            depth_low, depth_high = reader.settings['depth_range_mm']
            label = {'right_left_finger': 'Right hand / LEFT finger', 'right_finger': 'Right hand / RIGHT finger'}.get(name, name)
            lines = [f'{status} | main frames: {frames}', f'{label} | {reader.serial}',
                     'MISSING / STREAM STOPPED' if missing else 'DELAYED (sample retained)' if delayed else 'TACTILE OK',
                     'Age: --' if age is None else f'Sample age: {age*1000:.1f} ms | stream timeout: {reader.settings.get("stream_timeout_s", 1.0):g}s']
            match = matches.get(name)
            lines.append('Last main match: --' if match is None else
                         f'Last main match: #{match.sample_id} age={(last_main-match.received)*1000:.1f} ms')
            if sample is None:
                lines.extend(['F [N] | T [SDK-native]: --', 'Waiting for first sample'])
            else:
                force = sample.force_resultant
                lines.extend(['F [N] | T [SDK-native]:',
                              '  '.join(f'{value:.5g}' for value in force[:3]) + ' | ' +
                              '  '.join(f'{value:.5g}' for value in force[3:])])
                cached = self._decoded.get(name)
                if cached is None or cached[0] != sample.sample_id:
                    image = cv2.imdecode(np.frombuffer(sample.image, dtype=np.uint8), cv2.IMREAD_COLOR)
                    if image is None:
                        raise RuntimeError(f'{name}: cannot decode tactile preview PNG')
                    depth = sample.decode_depth()
                    depth_u8 = (np.clip((depth-depth_low)/(depth_high-depth_low), 0, 1)*255).astype(np.uint8)
                    heatmap = cv2.applyColorMap(depth_u8, cv2.COLORMAP_TURBO)
                    cached = (sample.sample_id, cv2.resize(image, (400, 700)),
                              cv2.resize(heatmap, (400, 700)), float(depth.min()), float(depth.max()))
                    self._decoded[name] = cached
                panel[280:980, :400] = cached[1]
                panel[280:980, 400:800] = cached[2]
                cv2.putText(panel, f'Depth min/max: {cached[3]:.5g} / {cached[4]:.5g} mm',
                            (10, 1004), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (230, 230, 230), 1, cv2.LINE_AA)
            cv2.putText(panel, 'Rectify', (10, 274), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 230, 230), 1)
            cv2.putText(panel, f'Depth [mm] fixed {depth_low:g} .. {depth_high:g}', (410, 274),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.48, (230, 230, 230), 1)
            gradient = np.tile(np.linspace(0, 255, 360, dtype=np.uint8), (12, 1))
            panel[1016:1028, 420:780] = cv2.applyColorMap(gradient, cv2.COLORMAP_TURBO)
            lines.extend(['SPACE: start/save | ESC / close window: exit',
                          f'Missing frames: {missing_counts.get(name, 0)} | seen: {"YES" if had_missing else "NO"} | B saves / stick discards',
                          outcome or ''])
            for index, text in enumerate(lines):
                cv2.putText(panel, text[:86], (10, 22 + index*23), cv2.FONT_HERSHEY_SIMPLEX,
                            0.48, color if index != 7 else (230, 230, 230), 1, cv2.LINE_AA)
            reason = failure or error
            if reason:
                cv2.putText(panel, str(reason)[:86], (10, 252), cv2.FONT_HERSHEY_SIMPLEX,
                            0.43, (40, 40, 240), 1, cv2.LINE_AA)
            panels.append(panel)
        if not self._created:
            cv2.namedWindow(self.title, cv2.WINDOW_NORMAL)
            cv2.resizeWindow(self.title, 800*len(panels), 1040)
            self._created = True
        cv2.imshow(self.title, np.hstack(panels))
        key = cv2.waitKey(1) & 0xFF
        if key == 27 or cv2.getWindowProperty(self.title, cv2.WND_PROP_VISIBLE) < 1:
            self.node.request_shutdown()
        elif key == ord(' '):
            self.node.toggle_recording()

    def close(self):
        if self._created:
            cv2.destroyAllWindows()
            self._created = False
