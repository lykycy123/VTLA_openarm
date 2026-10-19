#!/usr/bin/env python3
"""独立夹爪命令节点。

为什么单独一个进程：
    rclpy 的 ActionClient 会订阅 action 的 status 话题，executor 因此会忙轮询
    （实测 ~100% 一个核）。如果和 50Hz 的 IK 控制循环放在同一进程，会抢 GIL，
    导致关节命令偶发迟到 30~180ms。把 action 客户端隔离到本进程后，控制循环
    恢复稳定 50Hz（实测最大间隔 23.9ms）。

数据接口（统一给遥操作 / 回放 / 推理使用）：
    输入  /gripper/{left,right}/command  std_msgs/Float32  目标开口 (m)
    输出  /gripper/{left,right}/issued   std_msgs/Float32  实际发出的 GripperCommand.position (m)

    issued 每 tick 发布（50Hz），所以采集端拿到的永远是"最后一次真正发出去的值"，
    且 age 很小；尚未发过 goal 时按全开位置发布。

    安全：两次 goal 之间有最小间隔（默认 0.1s / 10Hz）。即使命令源来回跳变，
    夹爪也不会高频开合。
"""

from __future__ import annotations

import threading
import time
import math
import json
import os
from pathlib import Path
import tempfile

import rclpy
from control_msgs.action import GripperCommand
from rclpy.action import ActionClient
from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import Float32, Float64MultiArray


class GripperCmdNode(Node):
    def __init__(self) -> None:
        super().__init__("openarm_gripper_cmd")
        self.declare_parameter("left_command_topic", "/gripper/left/command")
        self.declare_parameter("right_command_topic", "/gripper/right/command")
        self.declare_parameter("left_issued_topic", "/gripper/left/issued")
        self.declare_parameter("right_issued_topic", "/gripper/right/issued")
        self.declare_parameter("left_action", "left_gripper_controller/gripper_cmd")
        self.declare_parameter("right_action", "right_gripper_controller/gripper_cmd")
        self.declare_parameter("gripper_open_m", 0.044)
        self.declare_parameter("gripper_closed_m", 0.0)
        self.declare_parameter("update_throttle_s", 0.1)
        self.declare_parameter("min_step_m", 0.002)
        # 两次 goal 的最小间隔：即使命令源在来回跳变，也不允许高频开合（10Hz 上限）
        self.declare_parameter("min_goal_interval_s", 0.1)
        self.declare_parameter("publish_rate", 50.0)
        self.declare_parameter("closing_speed_m_s", 0.044)
        self.declare_parameter("right_guard_topic", "/gripper/right/tactile_guard")
        self.declare_parameter("joint_states_topic", "/joint_states")
        self.declare_parameter("right_gripper_joint", "openarm_right_finger_joint1")
        self.declare_parameter("guard_timeout_s", 0.25)
        self.declare_parameter("guard_recovery_s", 0.2)

        p = self.get_parameter
        self.open_m = float(p("gripper_open_m").value)
        self.closed_m = float(p("gripper_closed_m").value)
        self.lo = min(self.closed_m, self.open_m)
        self.hi = max(self.closed_m, self.open_m)
        self.throttle_s = float(p("update_throttle_s").value)
        self.min_step = float(p("min_step_m").value)
        self.min_goal_interval = max(0.0, float(p("min_goal_interval_s").value))
        self.closing_speed = float(p("closing_speed_m_s").value)
        if not math.isfinite(self.closing_speed) or self.closing_speed <= 0:
            raise ValueError("closing_speed_m_s must be finite and positive")

        self.desired = {"left": self.open_m, "right": self.open_m}
        self.last_sent = {"left": None, "right": None}
        self.last_time = {"left": 0.0, "right": 0.0}
        self._lock = threading.Lock()
        self._last_warn = 0.0
        self._guard_enabled = False
        self._guard_ready = False
        self._guard_received = 0.0
        self._guard_healthy_since = None
        self._guard_latched = False
        self._guard_hold = None
        self._guard_timeout = float(p("guard_timeout_s").value)
        self._guard_recovery = float(p("guard_recovery_s").value)
        if not math.isfinite(self._guard_recovery) or self._guard_recovery < 0:
            raise ValueError("guard_recovery_s must be finite and nonnegative")
        if not math.isfinite(self._guard_timeout) or self._guard_timeout <= 0:
            raise ValueError("guard_timeout_s must be finite and positive")
        self._right_position = None
        self._right_position_time = 0.0
        self._right_goal_handle = None
        self._right_goal_closing = False
        self._guard_last_state = None
        self._guard_log = None
        self._guard_log_lock = threading.Lock()
        self._stopping = threading.Event()
        self._guard_log_path = Path(tempfile.gettempdir()) / f"openarm_force_guard_{os.getpid()}.jsonl"

        self.pub = {
            "left": self.create_publisher(Float32, p("left_issued_topic").value, 10),
            "right": self.create_publisher(Float32, p("right_issued_topic").value, 10),
        }
        self.create_subscription(
            Float32, p("left_command_topic").value,
            lambda m: self._on_command("left", m), 10,
        )
        self.create_subscription(
            Float32, p("right_command_topic").value,
            lambda m: self._on_command("right", m), 10,
        )
        self.create_subscription(Float64MultiArray, p("right_guard_topic").value, self._on_right_guard, 1)
        self.create_subscription(JointState, p("joint_states_topic").value, self._on_guard_joint_state, 1)

        # action 客户端放在独立执行器线程里（忙轮询被隔离在本进程，不拖慢控制循环）
        self._action_node = rclpy.create_node("openarm_gripper_action_client")
        # 注意：不要命名成 self._clients / self._executor，会覆盖 rclpy Node 的内部字段
        self._gripper_clients = {
            "left": ActionClient(
                self._action_node, GripperCommand, p("left_action").value
            ),
            "right": ActionClient(
                self._action_node, GripperCommand, p("right_action").value
            ),
        }
        self._action_executor = SingleThreadedExecutor()
        self._action_executor.add_node(self._action_node)
        self._period = 1.0 / max(1.0, float(p("publish_rate").value))
        self._last_tick = 0.0
        self._spin_thread = threading.Thread(target=self._spin, daemon=True)
        self._spin_thread.start()
        # issued 发布放独立线程：不依赖 executor，避免被 action 回调阻塞。
        self._pub_thread = threading.Thread(target=self._publish_loop, daemon=True)
        self._pub_thread.start()
        self.get_logger().info(
            "gripper cmd node ready: %s -> %s, %s -> %s"
            % (
                p("left_command_topic").value, p("left_action").value,
                p("right_command_topic").value, p("right_action").value,
            )
        )

    def _on_command(self, side: str, msg: Float32) -> None:
        value = float(msg.data)
        if value != value:  # NaN
            return
        with self._lock:
            self.desired[side] = min(self.hi, max(self.lo, value))

    def _on_guard_joint_state(self, msg: JointState) -> None:
        name = self.get_parameter("right_gripper_joint").value
        if name not in msg.name:
            return
        index = msg.name.index(name)
        if index >= len(msg.position) or not math.isfinite(msg.position[index]):
            return
        with self._lock:
            self._right_position = min(self.hi, max(self.lo, float(msg.position[index])))
            self._right_position_time = time.monotonic()

    def _guard_event(self, event, **fields):
        with self._guard_log_lock:
            if self._guard_log is None:
                self._guard_log = self._guard_log_path.open('a', encoding='utf-8', buffering=1)
            self._guard_log.write(json.dumps({'event': event, 'monotonic': time.monotonic(), **fields}, allow_nan=False) + '\n')

    def _on_right_guard(self, msg: Float64MultiArray) -> None:
        values = list(msg.data)
        valid = len(values) == 4 and all(math.isfinite(value) for value in values)
        valid = valid and values[0] in (0, 1) and values[1] in (0, 1) and values[2] >= 0 and values[3] > 0
        with self._lock:
            now = time.monotonic()
            fresh = valid and bool(values[0]) and bool(values[1])
            if not fresh or now-self._guard_received > self._guard_timeout:
                self._guard_healthy_since = None
            if fresh and self._guard_healthy_since is None:
                self._guard_healthy_since = now
            self._guard_enabled = bool(values[0]) if valid else True
            self._guard_ready = fresh and now-self._guard_healthy_since >= self._guard_recovery
            self._guard_received = now
            if fresh and values[2] > values[3]:
                self._guard_latched = True
            self._guard_event('input', valid=valid, values=values if valid else None,
                              closing_ready=self._guard_ready, healthy_since=self._guard_healthy_since)

    def _right_guard_target(self, now, target, last):
        blocked = self._guard_latched or (self._guard_enabled and
                  (not self._guard_ready or now - self._guard_received > self._guard_timeout))
        if blocked and self._guard_hold is None:
            if self._right_goal_handle is not None and self._right_goal_closing:
                future = self._right_goal_handle.cancel_goal_async()
                future.add_done_callback(self._on_guard_cancel)
                self._right_goal_handle = None
            if self._right_position is not None and now - self._right_position_time <= self._guard_timeout:
                self._guard_hold = self._right_position
            else:
                opening_without_state = abs(target-self.open_m) < 1e-6 or (last is not None and
                    (target-last) * (self.open_m-self.closed_m) > 0 and abs(target-last) > 1e-6)
                if opening_without_state:
                    self._guard_latched = False
                    self._guard_state('opening_no_joint', target=target)
                    return target, False
                self._guard_state('blocked_no_joint', target=None)
                return None, True
        reference = self._guard_hold
        opening = abs(target-self.open_m) < 1e-6 or (reference is not None and
                  (target-reference) * (self.open_m-self.closed_m) > 0 and abs(target-reference) > 1e-6)
        if opening:
            self._guard_latched = False
            self._guard_hold = None
            self._guard_state('opening', target=target)
            return target, False
        if blocked:
            self._guard_state('holding', target=self._guard_hold)
            return self._guard_hold, True
        self._guard_hold = None
        self._guard_state('inactive' if not self._guard_enabled else 'clear', target=None)
        return target, False

    def _guard_state(self, state, **fields):
        if self._guard_last_state != state:
            self._guard_event('state', state=state, latched=self._guard_latched, **fields)
            self._guard_last_state = state
            self.get_logger().info(f'right tactile guard: {state}; log={self._guard_log_path}')

    def _on_guard_cancel(self, future):
        try:
            result = future.result()
            self._guard_event('cancel_response', return_code=int(result.return_code), canceled=len(result.goals_canceling))
            if result.return_code != 0:
                self.get_logger().error('Right gripper cancellation rejected; no new closing goals will be sent')
        except Exception as exc:
            self.get_logger().error(f'Right gripper cancellation failed: {exc}')

    def _spin(self) -> None:
        # 只负责 goal 发送与 action 回调；issued 发布在独立线程。
        while rclpy.ok() and not self._stopping.is_set():
            try:
                self._action_executor.spin_once(timeout_sec=0.0)
            except Exception:
                break
            now = time.monotonic()
            if now - self._last_tick >= self._period:
                self._last_tick = now
                try:
                    self._tick()
                except Exception as exc:
                    self.get_logger().error("gripper tick failed: %s" % exc)
            time.sleep(0.001)

    def _publish_loop(self) -> None:
        """固定 50 Hz 发布 issued（最后实际发出的值）；不受 executor 影响。"""
        while rclpy.ok() and not self._stopping.is_set():
            for side in ("left", "right"):
                with self._lock:
                    issued = self.last_sent[side]
                msg = Float32()
                msg.data = float(issued if issued is not None else self.open_m)
                self.pub[side].publish(msg)
            time.sleep(self._period)

    def _on_goal_response(self, future, side=None, hold=False, closing=False, target=None) -> None:
        """消费 goal 响应与结果，避免 ActionClient 内部状态随发送次数累积。"""
        try:
            goal_handle = future.result()
            if goal_handle is not None and goal_handle.accepted:
                if side == 'right':
                    with self._lock:
                        self._right_goal_handle = goal_handle
                        self._right_goal_closing = closing or hold
                        blocked = self._guard_latched or (self._guard_enabled and
                                  (not self._guard_ready or time.monotonic()-self._guard_received > self._guard_timeout))
                        opening_requested = self._guard_received > 0 and target is not None and (
                            (self.desired['right']-target) * (self.open_m-self.closed_m) > 0 and
                            abs(self.desired['right']-target) > 1e-6)
                        if (blocked and closing and not hold) or opening_requested:
                            goal_handle.cancel_goal_async().add_done_callback(self._on_guard_cancel)
                result_future = goal_handle.get_result_async()
                result_future.add_done_callback(lambda f: f.result())
            else:
                self.get_logger().error(f'{side} gripper goal rejected (hold={hold})')
            if side == 'right' and self._guard_log is not None:
                self._guard_event('goal_response', accepted=bool(goal_handle is not None and goal_handle.accepted), hold=hold)
        except Exception as exc:
            self.get_logger().error(f'{side} gripper goal response failed: {exc}')

    def _tick(self) -> None:
        now = time.monotonic()
        for side in ("left", "right"):
            hold = False
            with self._lock:
                target = self.desired[side]
                last = self.last_sent[side]
                last_t = self.last_time[side]
                if side == 'right' and (self._guard_enabled or self._guard_latched or self._guard_hold is not None):
                    target, hold = self._right_guard_target(now, target, last)
            if target is None:
                continue
            changed = last is None or abs(target - last) > self.min_step
            urgent_hold = hold and (last is None or abs(target-last) > 1e-9)
            due = urgent_hold or changed or (now - last_t) >= self.throttle_s
            rate_ok = urgent_hold or last is None or (now - last_t) >= self.min_goal_interval
            if due and rate_ok:
                client = self._gripper_clients[side]
                if client.server_is_ready():
                    previous = self.open_m if last is None else last
                    if not hold and (target - previous) * (self.closed_m - self.open_m) > 0:
                        elapsed = self._period if last is None else min(now - last_t, max(self.min_goal_interval, self._period))
                        step = min(abs(target - previous), self.closing_speed * elapsed)
                        target = previous + math.copysign(step, target - previous)
                    goal = GripperCommand.Goal()
                    goal.command.position = float(target)
                    goal.command.max_effort = 0.0
                    reference = self._right_position if side == 'right' and self._right_position is not None else previous
                    closing = (target-reference) * (self.closed_m-self.open_m) > 0
                    future = client.send_goal_async(goal)
                    future.add_done_callback(lambda response, side=side, hold=hold, closing=closing, target=target: self._on_goal_response(response, side, hold, closing, target))
                    with self._lock:
                        self.last_sent[side] = target
                        self.last_time[side] = now
                elif now - self._last_warn > 5.0:
                    self._last_warn = now
                    self.get_logger().warning(
                        "%s gripper action server not ready; holding last command" % side
                    )

    def shutdown(self) -> None:
        self._stopping.set()
        self._spin_thread.join(timeout=1.0)
        self._pub_thread.join(timeout=1.0)
        try:
            self._action_executor.shutdown(timeout_sec=0.3)
        except Exception:
            pass
        if self._guard_log is not None:
            self._guard_log.close()
        try:
            self._action_node.destroy_node()
        except Exception:
            pass


def main(argv=None) -> None:
    rclpy.init(args=argv)
    node = None
    try:
        node = GripperCmdNode()
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node is not None:
            node.shutdown()
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
