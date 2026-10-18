# RBM OpenArm 数据采集

参考 `ARX_A5_PLAY/data_collection`，面向本仓库话题做 OpenArm + Ranger 示教采集。

## 依赖

```bash
conda activate vtla_medibot
python -m pip check
```

当前数采入口使用已验证的 `vtla_medibot`（Python 3.10、xensesdk 2.2.1、h5py、opencv-python、pyyaml、placo）。另需 source 工作空间以加载 `openarm_vr_ik_teleop` 和 URDF：保存时用它算 `actions_eef`（FK），缺失会导致落盘被拒。菜单仅数采分支切换到该环境，VR/机械臂/回放仍用原环境。已有 `generate-parameter-library-py` 缺 jinja2/typeguard 的告警与此次接入无关，未升级任何依赖。

本机触觉设备配置已填好。新机器请复制 `cp data_collection/tactile.local.yaml.example data_collection/tactile.local.yaml`，将 `serial` 替换为实际序列号；实际配置已 gitignore，不提交环境设备身份。公共开关和阈值在 `config.yaml` 的 `tactile` 段。

## 启动前

推荐控制菜单快速启动 **13**（采集）/ **14**（回放）。手动时建议：`2 → 5 → 8 → 9`（CAN、VR 臂、底盘 VR、相机），或至少保证以下话题有数据：

- `/camera/camera_{l,h,r}/color/image_rect_raw/compressed`
- `/joint_states`
- TF：`world` → `openarm_left_hand_tcp` / `openarm_right_hand_tcp`
- **命令通道（必需）**：`/left_forward_position_controller/commands`、`/right_forward_position_controller/commands`、`/gripper/left/issued`、`/gripper/right/issued`
- 手柄（可选，用于录制控制）：`/vr/controller_input`（由 xr_bridge 发布；没有手柄时 SPACE/ESC 仍可用）
- 夹爪链路：遥操作/回放/推理发 `/gripper/{left,right}/command`（目标开口 m）→ 独立 `gripper_cmd_node` 限幅/节流后发 `GripperCommand`（goal 频率上限 10 Hz，`min_goal_interval_s=0.1`），并把**实际发出的位置**回发到 `/gripper/{left,right}/issued`；采集端记录 issued。
- `/odom`、`/cmd_vel`

命令通道拿不到数据时，帧会被跳过、episode 会被拒绝保存——这是刻意的：没有命令的数据无法用于训练"给出动作"的策略。

## 运行

```bash
cd ~/Medibot_openarm
source source_all.sh
conda activate vtla_medibot
python data_collection/data_collection.py
# 或指定配置/输出目录：
# python data_collection/data_collection.py --config data_collection/config.yaml --datasets-dir ~/Medibot_openarm/datasets
```

- **右手手柄 B**：开始录制；再按一次停止并保存 `datasets/episode_N.hdf5`
- **右摇杆按下**（录制中）：丢弃当前 episode，不落盘
- **SPACE**：键盘兜底，开始 / 停止并保存
- **ESC**：退出

### 并入原流程的右手右指触觉

录制操作、三相机配对、关节/底盘/动作含义不变；只在每个原主帧追加触觉校正图像（无损 PNG，BGR）与六维力 `ForceResultant`（SDK 原始值/顺序，不重排或换算）。当前逻辑名 `right_finger` 表示**右手的右指**，不采深度、局部力场或伪彩图。不要同时运行独立 `tools/xense_monitor.py`，以免争用同一设备。

- 后台持续读取触觉，PNG 编码不在主回调执行；每个传感器缓存约一秒的有限样本。仍由三相机配对触发主帧，使用原有回调入口的 `perf_counter()`。
- 主帧取该时刻之前最新的、已完成编码的触觉样本。不等下一帧、不取未来数据；同一触觉样本可能被相邻主帧复用，`sample_id/is_new` 如实标记，不伪造新采样。
- `max_age_s` 默认 0.1 秒，年龄是主帧时间减 SDK 返回时的本机 `perf_counter()`，包含编码/缓存等待；不是硬件曝光差。另存 SDK 两类时间戳供审计，不直接与主单调时钟相减。
- 触觉未就绪时拒绝开始录制并打印错误。录制期间任意已配置触觉缺失、超过 100ms、时间戳停滞或读取异常，当前 episode 永久作废，B/SPACE 停止时**整段不保存**，不会跳过缺失再保存其余帧。停止保存前再查一次，避免遗漏最后一次故障。日志异常/SDK 读错需修复原因并重启采集器；仅时间年龄过期后若重新就绪，也必须开启新 episode。
- 右摇杆丢弃、B/SPACE 开始/停止和 ESC 退出沿用原流程；ESC 正常释放触觉设备。此处不是独立监测脚本，不增加 q 快捷键。
- 诊断位于输出目录 `tactile_logs/*.jsonl`：SDK 调用输出、读/编码耗时、时间戳、像素摘要、逐主帧匹配及 episode 作废原因。图像和数值仍在主 episode HDF5，不另建触觉 episode。
- 如确需恢复纯原始数采，配置 `tactile.enabled: false`；旧配置未包含 tactile 时也不启用，无需导入 SDK。启用后不允许静默降级。

当前只启用一个传感器。未来装上第二根指头后，在本地配置 `sensors` 增加另一个明确逻辑名及唯一实际序列号即可；所有配置设备都将逐个检查，缺任意一个都拒绝保存。尚未连接的指头不要提前加入配置。新设备的 SDK 支持与性能仍需真机验收，当前未宣称已通过双指验证。

图像按当前样本约 220KB/帧，30Hz 约 0.4GB/分钟/指，仅为估算；编码后的整段仍随原 EpisodeBuffer 存内存，保存时打包还有临时内存开销，长 episode 请留足空间。没有为这次接入重组原数采的存储架构。

### 采集 SOP（含回 hands_up / 回 home）

1. 起好遥操作后先不动手，看终端 `Status=... joint=True cmd=True cmd_age(...)` 四项都在 0.05 s 以内；
2. 右手 B 开始录制 → 做示教 →（手柄回 hands_up，这段会一并被记录）；
3. 确认已回到 hands_up 且手臂静止，再按 B 停止保存；若这条不合格，录制中按右摇杆按下直接丢弃；
4. 最后才退出遥操作（退出时那次回 home 属于收尾，不应出现在数据里）。

回 hands_up 与回 home 段会照样写入 `actions`——它们是实际下发的关节命令，无需特殊处理；但训练时通常要按段屏蔽（用 `meta/cmd_age` 与命令是否变化自行切分，或按采集时的工作习惯对齐）。

## 回放

需先启动带 `forward_position_controller` 的机械臂驱动（不要同时开 VR IK）。回放底盘时再开底盘驱动：

```bash
# 示例：真机双臂 forward_position（勿与菜单 5 的 IK 抢控制器）
ros2 launch openarm_bringup openarm.bimanual.launch.py \
  arm_type:=v10 use_fake_hardware:=false \
  robot_controller:=forward_position_controller launch_rviz:=false

source ~/Medibot_openarm/source_all.sh
conda activate openarm
python data_collection/replay.py
# python data_collection/replay.py --replay-hdf5-path datasets/episode_0.hdf5 --no-replay-base
```

- 启动后终端会列出 `datasets/episode_*.hdf5`，输入列表序号或 episode 编号选择；直接 Enter 用最新
- **schema ≥1.1（当前 1.3）**：`actions` 是实际下发命令，回放直接照发、不做任何平移；新增触觉 observation 不改变回放动作
- **schema 1.0（旧数据）**：`actions` 实为实测 `qpos`，回放只能做 hands_up 锚定近似——实测摆幅被压缩约 0.83、末端落点偏差约 10 cm。只用于临时复现，不要用于验收
- 播放前停在该 episode 的第一帧命令处。按下空格时手臂仍在该姿态；播完或退出再回到 hands_up
- **SPACE**：开始 / 暂停回放  
- **ESC**：退出（默认回 hands_up，不回全零 home）  
- 发布：左右臂 `forward_position`、夹爪 Action、可选 `/cmd_vel`  
- 跳过选择：`--latest` 或 `--replay-hdf5-path datasets/episode_0.hdf5`

## HDF5 字段

| 路径 | 说明 |
|------|------|
| `data/demo_0/timestamp` | 帧时刻（`perf_counter` 单调时钟，仅同一 episode 内可比；墙钟起点见 `meta/wall_clock_start`） |
| `data/demo_0/observations/qpos` | 左右臂 7+夹爪+7+夹爪（16） |
| `data/demo_0/observations/qvel` | 同上速度 |
| `data/demo_0/observations/eef` | 左右末端位姿各 7：`xyz + qxqyqzqw`（14） |
| `data/demo_0/observations/odom` | 底盘里程计 13 维 |
| `data/demo_0/observations/cmd_vel` | 底盘速度命令 6 维 |
| `data/demo_0/observations/images/{head,left_wrist,right_wrist}` | JPEG 图像 |
| `data/demo_0/observations/tactile/right_finger/image` | (N,Lmax) PNG 字节，按帧 padding；属性 encoding=png、color_order=BGR、decoded_shape |
| `data/demo_0/observations/tactile/right_finger/image_lengths` | (N,) 每帧 PNG 有效字节长度 |
| `data/demo_0/observations/tactile/right_finger/force_resultant` | (N,6) SDK 原始六维力，保留返回 dtype 与分量顺序 |
| `meta/tactile/right_finger/{received,available}` | (N,) SDK 返回/编码完成的本机 perf_counter 时刻 |
| `meta/tactile/right_finger/{sdk_timestamp,capture_timestamp}` | (N,) SDK 原始 TimeStamp/CaptureTimeStamp，不与主时钟直接相减 |
| `meta/tactile/right_finger/{age,sample_id,is_new}` | (N,) 触觉年龄、采集样本编号、相对前主帧是否新样本；首帧 is_new=True |
| `meta/tactile/right_finger` 属性 | serial、sdk_version、match_policy、max_age_s |
| `data/demo_0/actions` | **实际下发命令**：臂关节(rad) + 夹爪(m，来自 `/gripper/*/issued`)，列序同 `meta/joint_names`；含回 hands_up / 回 home 段 |
| `data/demo_0/actions_eef` | `FK(actions)` 得到的命令侧末端位姿（14），与 `observations/eef` 同帧同约定，可直接相减得到跟踪 gap |
| `data/demo_0/actions_eef_intent` | IK **目标**的 TCP 位姿（14，world、xyzw）；只在握把跟踪期间有效，无效帧写 `NaN` |
| `data/demo_0/actions_eef_intent_valid` | (N,2) bool，列为 `[左, 右]`；该侧该帧是否存在真实笛卡尔目标 |
| `meta/schema_version` | `1.2`（`1.0` 的 `actions` 实为实测 qpos，见"回放"一节） |
| `meta/cmd_age` | 每帧 4 个通道（左臂/左夹爪/右臂/右夹爪）命令到达距该帧的秒数 |
| `meta/intent_age` | (N,2) 左右 intent 通道的新鲜度；`valid = age < 50 ms` |
| `meta/action_sources` | 各命令通道的话题与单位 |
| `meta/wall_clock_start` | 该 episode 的墙钟起点 |
| `meta/joint_names` | 16 关节列序 |
| `meta/pipeline_version` | 采集链路版本（当前 `1.4`；HDF5 schema 为 `1.3`） |
| `meta/code_version` | 采集时的 git short hash（工作区有改动带 `-dirty`） |

语义要点：`actions` 是"我们要求硬件做什么"，`observations/*` 是"硬件实际做到了什么"，两者之差就是控制器的跟踪误差（实测 park 姿态附近 joint4 约 0.31 rad、末端约 20 cm）。`actions_eef` 与 `observations/eef` 相减即可读出它。

意图层：`actions_eef_intent − actions_eef` = **IK 残差**。intent 只反映"人想让手去哪"，不参与回放。

| 阶段 | `actions_eef_intent` | `valid` |
|------|----------------------|---------|
| 握把跟踪 / engage 混合期 | IK 目标（tcp, world） | True |
| 松开握把 / hold | NaN | False |
| 回 hands_up / 回 home | NaN | False |
| 遥操作没跑 | NaN | False |

## 落盘自检（不通过即拒绝保存）

| 检查 | 判据 |
|------|------|
| 帧数 | ≥ `collection.min_episode_frames`（默认 10） |
| 触觉完整性 | 每个已配置指头与主帧逐项对齐；无故障标记、无未来样本、age≤100ms、PNG 与六维力有效；失败整段不保存 |
| 命令齐全 | `actions` 无 NaN（四个命令通道全程有数据） |
| 防复制 | joint1/4/7 上 `max\|actions − qpos\|` ≥ 0.02 rad（否则说明存的是 qpos 副本） |
| 四元数约定 | 命令侧与实测侧相对转角 < 120°（对 q/−q 符号不敏感） |
| 形状 | `actions` 与 `observations/qpos` 同形；`actions_eef` 无 NaN |
| 命令新鲜度 | `meta/cmd_age`：臂 p95 < 80 ms、夹爪 p95 < 150 ms、任意通道峰值 < 500 ms；超限拒绝保存 |
| 录制连续 | 单帧间隔最大 < 0.5 s（>0.25 s 只告警），防止断档 episode 入盘 |
| intent 帧换算 | 有效帧上 `intent` 与 `actions_eef` 中位差必须 ∈ (0.1 mm, 10 cm)；≈18 cm 说明漏了 link7→tcp 换算，≈0 说明 intent 是 FK 伪造的 |
| intent 四元数 | 有效帧上 intent/命令相对转角 < 30°（`q` 与 `−q` 视为同一姿态） |

### 读取新增字段示例

```python
import cv2
import h5py

with h5py.File("datasets/episode_0.hdf5", "r") as episode:
    demo = episode["data/demo_0"]
    finger = demo["observations/tactile/right_finger"]
    frame_index = 0
    length = int(finger["image_lengths"][frame_index])
    image = cv2.imdecode(finger["image"][frame_index, :length], cv2.IMREAD_COLOR)
    force = finger["force_resultant"][frame_index]
    main_timestamp = demo["timestamp"][frame_index]
```

### 本次验收边界（2026-10-18）

真实 OG000977 + 独立 ROS 域内模拟主流程输入，运行实际采集器 CLI：SPACE/B 录制、90 主帧保存、ESC 退出码 0；另起进程逐帧重开最终 HDF5，PNG 解码像素摘要、SDK 六维力、最新因果匹配、所有时间字段、字段长度全部通过。旧回放加载器可读取新 schema，禁用触觉的旧数采路径也通过。启动缺设备、录制中真实采集流停止、停止保存前突发陈旧三项均打印错误且没有最终/临时 HDF5。测试未向机器人控制域发送命令，**不代表已经完成三台真实相机＋真机运动的联合示教试录**。架构与验收记录见 `docs/xense_collection_plan.md`。
