# openarm_vr_ik_teleop

**功能包作用**：将 VR 手柄位姿、握把与扳机状态转换为 OpenArm 双臂关节目标与夹爪命令，通过 Placo IK 解算后发布到 `forward_position_controller` 与夹爪 Action，实现 VR 遥操作机械臂。握把激活时，手柄相对位移/旋转映射为末端位移/旋转；**扳机**：按下(1)=夹爪闭合，松开(0)=夹爪全开。

## 输入 / 输出话题

限力缺失恢复需ready持续至少200ms（`guard_recovery_s=0.2`），坏帧或超过 `guard_timeout_s` 的消息间隔重置计时；期间超5N仍立即锁存，松扳机张开不等待恢复，已全开时也可清锁定。反馈端先更新独立力缓存再编码图像/深度，录制完整样本匹配不变。接收端与采集器均需重启加载修改，不自动重启现场进程。

独立 `gripper_cmd_node` 新增可选 `/gripper/right/tactile_guard`（Float64MultiArray，`[enabled, ready, max_force_N, limit_N]`）输入，仅限制右侧闭合。无此输入默认行为不变。启用后超力锁存，取消原目标并锁定当时实测开口，不自动张开；操作者张开才复位。输入/关节状态过期时不继续闭合，张开不受限。阈值反馈由原数采进程产生，不产生第二个夹爪命令源；接收端参数 `right_guard_topic`、`joint_states_topic`、`right_gripper_joint`、`guard_timeout_s`（默认0.25秒）可配置，不硬编码主机地址。用户确认N单位后，本机已配置启用5N阈值，需重启夹爪节点与采集器加载，真实带载尚未验收。原关闭速率、左侧及 issued 语义不变；完整启用/限制说明见根目录 `data_collection/README.md`。

| 方向 | 话题 | 类型 | 说明 |
|------|------|------|------|
| 订阅 | `/joint_states` | `sensor_msgs/JointState` | 当前关节状态，用于同步 Placo 模型与 IK 初始解 |
| 订阅 | `/vr/left_controller/pose` | `geometry_msgs/PoseStamped` | 左手柄位姿（frame_id: headset_world） |
| 订阅 | `/vr/right_controller/pose` | `geometry_msgs/PoseStamped` | 右手柄位姿 |
| 订阅 | `/vr/left_grip` | `std_msgs/Float32` | 左手柄握把，> 0.9 激活左臂跟随 |
| 订阅 | `/vr/right_grip` | `std_msgs/Float32` | 右手柄握把，> 0.9 激活右臂跟随 |
| 订阅 | `/vr/left_gripper` | `std_msgs/Float32` | 左手柄扳机：0=夹爪开，1=夹爪闭 |
| 订阅 | `/vr/right_gripper` | `std_msgs/Float32` | 右手柄扳机：0=夹爪开，1=夹爪闭 |
| 订阅 | `/vr/controller_input` | `sensor_msgs/Joy` | 按钮：X=左臂回 hands_up，A=右臂回 hands_up |
| 发布 | `/left_forward_position_controller/commands` | `std_msgs/Float64MultiArray` | 左臂 7 关节目标位置（弧度） |
| 发布 | `/right_forward_position_controller/commands` | `std_msgs/Float64MultiArray` | 右臂 7 关节目标位置（弧度） |
| Action | `left_gripper_controller/gripper_cmd` | `control_msgs/GripperCommand` | 左夹爪目标开口 (m) |
| Action | `right_gripper_controller/gripper_cmd` | `control_msgs/GripperCommand` | 右夹爪目标开口 (m) |

## 参数

- `scale_factor` (float): VR 位移到末端的缩放，默认 0.8
- `control_rate` (float): 控制频率 Hz，默认 50
- `grip_threshold` (float): 握把激活阈值，默认 0.9
- `gripper_open_m` (float): 夹爪全开时的关节位置 (m)，默认 0.044
- `gripper_closed_m` (float): 夹爪闭合时的关节位置 (m)，默认 0.0
- `gripper_update_throttle_s` (float): 夹爪 Action 发送节流间隔 (s)，默认 0.1
- `hands_up_duration_s` (float): 关节空间插值到 hands_up 的时长 (s)，默认 2.0
- `max_joint_vel_rad_s` (float): IK 输出关节限速 (rad/s)，默认 1.5，抑制启动跳变
- `vr_pose_lpf` (float): VR 位姿一阶低通系数 (0~1)，默认 0.22
- `grip_release_threshold` (float): 握把松开阈值，默认 0.55（与 `grip_threshold` 形成滞回）
- `engage_blend_s` (float): 握把激活后笛卡尔增量缓入时长 (s)，默认 0.45

可通过环境变量覆盖：`IK_SCALE_FACTOR`、`IK_GRIP_THRESHOLD`。

启动后双臂插值到 MoveIt `hands_up`。握把超过阈值后从当前末端做增量跟随，接手约 0.45 s 缓入，避免 hands_up 上刚握把时的抖动。运行中按 **X** 复位左臂、**A** 复位右臂到 `hands_up`。结束 VR 遥操作（关终端 / Ctrl+C / 菜单 0）时双臂插值回到 MoveIt `home`（全零）。

## 夹爪映射

独立 `gripper_cmd_node` 对左右夹爪仅限制闭合方向：`closing_speed_m_s=0.044`（目标开口坐标 m/s），全开 0.044m 到 0m 的下发过程约 1 秒；张开仍直接下发最终目标。保持原 10Hz goal 上限和 50Hz issued 发布；数采记录逐步实际下发的位置，不是扳机瞬时最终目标。此限制是软件位置目标斜率，不是电机硬速度/力限制，实际接触速度还受硬件跟踪影响。5N限制不变，较快闭合可能增加反馈延迟期间的接触力超调，不保证峰值不超过5N。

如需更慢，可单独启动节点并传 `--ros-args -p closing_speed_m_s:=0.011`（约 4 秒）；不要与菜单启动的同名节点同时运行。节点重启后参数生效，已运行的旧进程不会自动更新。原始 Action 直发客户端若绕过该节点，不受此限制；只改启动节点不会重写历史 episode。

菜单启动脚本明确从当前仓库加载该节点源码，避免复制工作空间的旧 egg-link 指向其他仓库；未改变机械臂/IK 的加载和控制。应用改动时先正常退出原遥操作/数采，再重启菜单 12/13，勿在持物时强行杀进程。

扳机值 0~1 与夹爪开口的对应关系：

| 扳机状态 | 话题值 | 夹爪状态 |
|----------|--------|----------|
| 松开 | 0 | 全开 (0.044 m) |
| 按下 | 1 | 闭合 (0 m) |

中间值线性插值。按下扳机即闭合夹爪，松开即打开，符合抓取直觉。

## 依赖与运行

需 conda 环境 `openarm`（含 placo）。bringup 与 xr_bridge 需先启动。

```bash
conda activate openarm
source <workspace>/install/setup.bash
ros2 launch openarm_vr_ik_teleop ik_teleop.launch.py
# 或脚本: <workspace>/install/openarm_vr_ik_teleop/share/openarm_vr_ik_teleop/scripts/run_ik_teleop.sh
```

## URDF 加载验证（阶段 2）

验证 Placo 能否正确加载 OpenArm 双臂 URDF：

```bash
conda activate openarm
source <workspace>/install/setup.bash
<workspace>/install/openarm_vr_ik_teleop/share/openarm_vr_ik_teleop/scripts/run_check_urdf_placo.sh
```

预期：`[OK] Placo 成功加载 OpenArm 双臂 URDF`，Joint 与 link7 列表正确。
