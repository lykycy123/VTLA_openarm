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

### 数采触觉实时窗口

沿用菜单 **13** 或原采集命令启动，启用触觉时默认自动打开实时窗口，无需另开 `tools/xense_monitor.py`（不要让两个进程争用传感器）。窗口复用采集线程缓存，不另读设备；约10Hz刷新显示，主帧匹配不变，触觉fps为读取频率上限，实际频率受SDK和无损编码耗时影响。

- 左右并排显示右手左指/右指；每指包含 **Rectify原图＋Depth深度伪彩图**、六维力（前三力N，后三力矩保留SDK单位）、最新接收年龄、主帧数和最近主帧匹配的触觉样本。每指独立显示缺失帧数及是否曾缺失，不将一指故障算到另一指。
- 深度单位mm，显示固定色标、色条及实际min/max，不逐帧自动归一化。默认 `tactile.depth_range_mm: [0.0, 0.3]`，可改成固定较小范围以看细节；范围外像素仅显示截断，**保存值不截断、不量化、不归一化**。无接触时数值很小、画面接近纯色不代表未采集。调整配置后重启采集器生效。
- 绿色 `TACTILE OK` 表示当前完整样本年龄≤100ms；超过100ms仅黄色 `DELAYED (sample retained)`，仍显示和录制最近完成样本，不写空。无样本、SDK错误或连续 `stream_timeout_s`（默认1秒）没有新完整样本才红色 `MISSING / STREAM STOPPED`。断流按编码完成时刻available判断；received年龄仍完整保留。曾缺失历史用文字/计数保留，恢复后不再永久标红。
- 录制期间曾缺失会显示 `Episode missing: YES - B saves / stick discards`，终端同时打印错误；恢复后保留本段曾缺失提示，但不作废、不停止主帧记录。新段清除提示。
- 窗口获得焦点时，**SPACE** 开始/停止并保存，**ESC** 或窗口关闭按钮请求退出整个采集器并按原流程尝试保存，随后统一释放设备和窗口。终端 SPACE/ESC、手柄 B 保存、右摇杆按下丢弃保持不变；触觉缺失不决定是否保存。

没有桌面或不需要窗口时，将 `data_collection/config.yaml` 的 `tactile.preview` 设为 `false`；仅关闭显示，不关闭触觉采集与缺失告警：

```yaml
tactile:
  enabled: true
  preview: false
  depth_range_mm: [0.0, 0.3]
  devices_file: data_collection/tactile.local.yaml
  fps: 30.0
  max_age_s: 0.1
```

有桌面时用默认 `preview: true`。该窗口遵循主数采的 ESC 退出约定，不使用独立监测脚本的 q。

### 右夹爪触觉限力反馈（5N，已配置启用）

用户于2026-10-18确认设备力单位为 N，本机配置已启用5N阈值。ForceResultant 前三项为力、后三项为力矩；这里只使用前三项，不依赖力矩单位。软件已通过实际ROS控制器＋假硬件验收，真机带载效果尚未验收。实施与验收见 `docs/xense_force_guard_plan.md`。

当前配置如下；正常退出/重启遥操作的 `gripper_cmd_node` 与采集器，让两个进程都加载当前代码。修改文件不会自动更新已运行进程：

```yaml
tactile:
  force_guard:
    enabled: true
    force_unit: N
    limit_n: 5.0
```

- 每指取前三维力模，再取两指较大值；任一指严格大于5N时停止闭合并保持当时开口，不自动张开。只有操作者张开才复位。不对六维整体求模，不相加对向力。切向力也计入，属于较保守的单侧接触合力阈值，不是双指合力和。
- 短时采样间隔超过100ms或时间戳暂时不更新时，旧数据仍判缺失并暂缓闭合，但不终止采集线程；新鲜数据恢复后解除缺失限制（已经触发的超5N锁存仍须松开扳机）。若右夹爪一直不能闭合，检查触觉窗口与 `tactile_logs` 的逐指错误，不要通过关闭保护绕过故障。升级此修复后需正常退出并重启采集器，已经退出的旧采集线程不会自行复活。
- 限制在原夹爪命令出口实现，不增加第二个 `/gripper/right/command` 发布者；取消已有闭合目标并下发首次检测时的实际关节位置作为固定保持目标。后续循环不重算漂移目标，测量下降不会自动恢复闭合；主动松开扳机/张开才解除超力锁存。
- 如果旧目标的应答晚于新的张开请求，右侧回调取消该过时目标，不让它覆盖张开意图。反馈topic没有订阅者时终端明确提示“保护未生效”，须先加载新版夹爪节点；该告警本身不代表机器人已停止。
- 采集进程运行即启用，等待B/保存期间也生效，不只在录制时启用，以免停止录制时突然继续夹紧。左夹爪、原渐进闭合速度、B保存/右摇杆丢弃、HDF5格式不变。
- 限力反馈使用独立的力缓存：同一SDK读取返回、校验及时间戳推进后，先更新六维力/接收时间，再编码图像和深度；不新增设备读取入口、不等待当前帧编码。力新鲜度仍为100ms，重复时间戳不刷新年龄。录制/HDF5仍匹配编码完成的完整样本，因此窗口或episode可能显示图像样本缺失，而独立力反馈仍新鲜，两者不矛盾。
- 任一指力缓存缺失或反馈消息超时250ms时立即暂缓闭合，仍允许张开；恢复需两指ready连续至少200ms（夹爪节点参数 `guard_recovery_s=0.2`），中间坏帧/消息超时重新计时，避免一帧好数据就重启闭合。恢复等待期间超过5N也立即锁存；仅力下降不能复位，松扳机张开才复位，已全开时松扳机也能复位。没有新鲜关节位置时取消活动目标且不发进一步闭合目标。**缺失仍不自动拒存**。
- 退出采集器尝试停用反馈；若已超力锁存则仍须主动张开。非正常退出/停用消息丢失时订阅端按超时限制闭合，重启采集器恢复消息或正常重启夹爪节点才能恢复正常会话。默认未启用/未收到反馈时原行为完全不变。
- 诊断：原 `tactile_logs/*.jsonl` 保存逐次反馈及逐指 `force_age_s`，夹爪端 `/tmp/openarm_force_guard_<PID>.jsonl` 保存输入、closing_ready/healthy_since、状态转换和动作接受/取消返回码。真实位置控制器＋假硬件测试通过；**尚未验证真机接触的5N限力**。这是软件停闭合，不是硬件力矩保护，采样/通信/制动延迟会有过冲，不能保证接触峰值不超过5N。

升级力缓存/恢复防抖后，须正常重启采集器与遥操作夹爪节点，两端都加载新代码。此修改消除当前帧等待编码的延迟，但同一reader仍串行编码后再读下一次SDK；若整轮读取持续超过100ms，保护仍会保持，不能靠本修改保证所有硬件负载下都无抖动。设计与验收见 `docs/xense_force_cache_plan.md`。

夹爪闭合目标现由独立命令节点渐进下发：默认左右夹爪从全开到闭合约 1 秒（closing_speed_m_s=0.044），张开不减速；数采仍记录 `/gripper/*/issued` 的逐步下发位置。已有进程需正常退出后重新启动遥操作才能生效，不改变本采集器的时间轴、按键或数据字段。5N限力保持逻辑不变；加快闭合不代表能保证接触峰值不超过5N。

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

### 并入原流程的右手双指触觉

录制操作、三相机配对、关节/底盘/动作含义不变；每个原主帧为每指追加触觉校正图像（无损PNG，BGR）、**原始浮点深度Depth（mm）**与六维力 `ForceResultant`（SDK原始值/顺序，不重排或换算）。逻辑名 `right_finger` 保留表示**右手右指**，`right_left_finger` 表示**右手左指**。同一次SDK调用获得三种输出，共用时间戳、sample_id、valid；不保存局部力场或显示伪彩图。不要同时运行独立 `tools/xense_monitor.py`，以免争用同一设备。

本地 `tactile.local.yaml` 已配置两指，新机器从 `.example` 复制并填写各自真实 serial。不要互换指名/序列号；识别基于序列号，不依赖插拔后变化的 `/dev/videoN`。两组数据路径分别是 `observations/tactile/right_left_finger` 与 `observations/tactile/right_finger`，对应的 `meta/tactile/` 也按同名分组。

- 后台持续读取触觉，PNG及深度无损zlib编码不在主回调执行；每个传感器缓存约一秒的有限样本。仍由三相机配对触发主帧，使用原有回调入口的 `perf_counter()`。
- 主帧取该时刻之前最新的、已完成编码的触觉样本。不等下一帧、不取未来数据；同一触觉样本可能被相邻主帧复用，`sample_id/is_new` 如实标记，不伪造新采样。
- `max_age_s` 默认0.1秒，仅用于力保护和完整样本显示延迟，不再是录制拒绝门。每主帧取最近已完成样本，允许超过100ms或复用，但received/available/age/sample_id/is_new如实记录，禁止使用未来帧。另存SDK两类时间戳供审计，不直接与主单调时钟相减。
- `stream_timeout_s: 1.0` 是录制端防止无限复用旧图的断流门：连续1秒无新完整样本、未就绪或SDK异常才记缺失，valid=false；超过100ms但数据仍在更新不记缺失。配置必须大于max_age_s。B/SPACE仍保存、右摇杆丢弃，原主流程质量校验仍生效；SDK致命异常需排查并重启采集器。独立限力缓存仍严格100ms，恢复200ms，不随录制端放宽。
- schema1.5/pipeline1.6新增depth，保留1.4的逐主帧valid：缺失帧false，PNG长度0、深度/六维力/时间字段NaN、sample_id=-1、is_new=false。整段该指缺失且无法知道尺寸时，图像decoded_shape=(0,0,0)、depth形状(N,0,0)、all_missing=true；不能把空尺寸当采到了深度。读取/训练时必须先检查valid。旧episode（如episode_119）没有depth，不修改、不伪造补写。schema1.3没有valid且只允许完整触觉。
- 右摇杆丢弃、B/SPACE 开始/停止和 ESC 退出沿用原流程；ESC 正常释放触觉设备。此处不是独立监测脚本，不增加 q 快捷键。
- 诊断位于输出目录 `tactile_logs/*.jsonl`：SDK 调用输出、读/编码耗时、时间戳、像素摘要、逐主帧匹配及缺失告警。图像和数值仍在主 episode HDF5，不另建触觉 episode。
- 如确需恢复纯原始数采，配置 `tactile.enabled: false`；旧配置未包含 tactile 时也不启用，无需导入 SDK。启用后缺失显式记录，不静默伪造数据。

当前已启用右手两个传感器；每个设备独立采集、缓存、匹配与标记缺失，一个故障不丢弃其他设备的有效帧，也不跳过主帧。schema1.5只追加depth，不重命名旧组或创建独立episode。窗口约10Hz，采集上限仍为每指30Hz；不是两指硬件曝光级同步，额外深度编码可能降低实际采样频率，sample_id/is_new如实标记复用。

图像按当前样本约 220KB/帧，30Hz 约 0.4GB/分钟/指，仅为估算；编码后的整段仍随原 EpisodeBuffer 存内存，保存时打包还有临时内存开销，长 episode 请留足空间。没有为这次接入重组原数采的存储架构。

深度以SDK原浮点dtype无损压缩缓存，落盘为gzip+shuffle数值数组，逐帧写入，不把整段深度先堆叠成大数组。当前设备700×400 float32未压缩约1.12MB/帧/指，压缩率依接触和噪声而变；仍会增加内存/磁盘及保存耗时，请控制episode长度。设计与验收见 `docs/xense_depth_plan.md`。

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
- **schema ≥1.1（当前 1.5）**：`actions` 是实际下发命令，回放直接照发、不做任何平移；新增触觉 observation 不改变回放动作
- **schema 1.0（旧数据）**：`actions` 实为实测 `qpos`，回放只能做 hands_up 锚定近似——实测摆幅被压缩约 0.83、末端落点偏差约 10 cm。只用于临时复现，不要用于验收
- 播放前停在该 episode 的第一帧命令处。按下空格时手臂仍在该姿态；播完或退出再回到 hands_up
- **SPACE**：开始 / 暂停回放  
- **ESC**：退出（默认回 hands_up，不回全零 home）  
- 发布：左右臂 `forward_position`、夹爪 Action、可选 `/cmd_vel`  
- 跳过选择：`--latest` 或 `--replay-hdf5-path datasets/episode_0.hdf5`

## HDF5 字段

pipeline1.7保持schema1.5字段，新增meta/tactile各指的stream_timeout_s属性；valid表示按录制匹配规则可用，不承诺100ms同步。训练时如需更严格时差，可按age筛选。此调整需重启采集器，不自动更新正在运行的窗口；无需为此重启夹爪节点。

下表以原右指 `right_finger` 为例；新增左指在相同层级的 `right_left_finger` 有完全相同字段。必须逐指检查 valid，不能用“有任意一指有效”代替全部设备的有效性判定。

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
| `data/demo_0/observations/tactile/right_finger/depth` | (N,H,W) SDK原浮点深度，当前float32；units=mm，gzip+shuffle无损；缺失帧NaN，整段缺失为(N,0,0)且all_missing=true |
| `data/demo_0/observations/tactile/right_finger/valid` | (N,) 触觉有效位，false 表示缺失且不影响主流程保存 |
| `data/demo_0/observations/tactile/right_finger/force_resultant` | (N,6) SDK 原始六维力与分量顺序，缺失行 NaN |
| `meta/tactile/right_finger/{received,available}` | (N,) SDK 返回/编码完成的本机 perf_counter 时刻 |
| `meta/tactile/right_finger/{sdk_timestamp,capture_timestamp}` | (N,) SDK 原始 TimeStamp/CaptureTimeStamp，不与主时钟直接相减 |
| `meta/tactile/right_finger/{age,sample_id,is_new}` | (N,) 触觉年龄、采集样本编号、相对前主帧是否新样本；首帧 is_new=True |
| `meta/tactile/right_finger` 属性 | serial、sdk_version、match_policy、max_age_s、stream_timeout_s |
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
| `meta/pipeline_version` | 采集链路版本（当前 `1.5`；HDF5 schema 为 `1.4`） |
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
    frame_index = 0
    for name in ("right_left_finger", "right_finger"):
        finger = demo[f"observations/tactile/{name}"]
        if not bool(finger["valid"][frame_index]):
            print(f"{name}: 该主帧触觉缺失")
            continue
        length = int(finger["image_lengths"][frame_index])
        image = cv2.imdecode(finger["image"][frame_index, :length], cv2.IMREAD_COLOR)
        force = finger["force_resultant"][frame_index]
        main_timestamp = demo["timestamp"][frame_index]
```

### 本次验收边界（2026-10-18）

右手双指真实 SDK＋隔离 ROS 域模拟主流程输入，实际 CLI 窗口 SPACE 开始、ESC 保存退出：96 主帧，两指 valid 全部为 true。独立进程逐指逐帧核对设备身份、PNG 原像素摘要、六维力与最新因果匹配；旧回放加载器读取通过。单独停止左指读取，另一段101主帧中左指35帧有效/66帧缺失、右指101帧全部有效；实际 Joy B 保存成功，下一段右摇杆按下丢弃，没有多余最终/临时文件。实际截图左红右绿，未将故障聚合误算到健康指。

独立监测脚本双指各60帧实读及逐指快照验证通过，固定深度色标可从原数据逐像素重建；实际窗口 q 退出码0、窗口消失，两个传感器均重新打开读取成功。测试未向机器人控制域发送命令，**不代表三台真实相机＋真机运动联合示教验收**。架构与验收记录见 `docs/xense_collection_plan.md` 与 `docs/xense_session.md`。此前“缺失整段拒存”的验收是已被用户废止的旧策略，不再适用。
