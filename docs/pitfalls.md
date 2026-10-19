# 踩坑记录

新坑加最上面。格式：症状 → 根因 → 修法/教训 → ref。

## 2026-10-19 深度编码等待误触发限力缺失，夹持后反复停闭合

**症状**：加深度后夹住物体时抽搐。实际gripper615324日志数百次未超力holding，输入ready=0；原采集日志年龄约100..112ms。超5N锁存仅两次，不是力降到阈值下自动解锁。

**根因**：限力复用编码完成的完整图像样本；新增深度压缩增加延迟，把“图像尚未完成”误当“力不可用”。坏帧保持、单帧恢复立即放行又放大了切换。上轮只核对数值保存和启动就绪，虽记录实际19Hz，仍未检查真实负载下保护状态频繁切换。

**修法/教训**：同一次SDK合法新帧先复制独立力缓存，再编码；力保持100ms门，录制原匹配不变。接收端恢复需连续ready200ms，超5N不等恢复立即锁存。边界测试另发现全开位置松扳机与保持目标相等时未清锁，修正为识别全开命令。模拟延迟编码验证力先到/重复和旧力拒绝；实际控制器假硬件验证交替好坏保持、稳定恢复、恢复期超力及松扳机。

**复盘**：错误判断是把“所有数据一起有效”延伸为实时控制也必须等待重编码；本应新增深度时就分别量测力接收与完整样本年龄。必须在图像/深度/窗口实际负载下检查控制输入切换，不能仅靠落盘hash和固定位置测试证明夹取平稳。真实夹持未复验，不宣称已消除所有物理抖动。

**ref**：`docs/xense_force_cache_plan.md`；`/tmp/openarm_force_guard_615324.jsonl`；`datasets/tactile_logs/20261019_144128_029541.jsonl`；`/tmp/force_guard_live_xmuy3z5r`；`/tmp/force_guard_controller_1igfbrpz`。

## 2026-10-19 触觉瞬时超时被当作致命错误，右夹爪永久禁止闭合

**症状**：左手正常，右手按扳机不能闭合。真实采集日志中right_finger在启动约30秒后报 `Tactile acquisition gap exceeded max_age_s`，之后只剩左指采样；夹爪收到持续ready=0并发送保持目标，非超5N触发。

**根因**：reader把一次超过100ms的新鲜度间隔直接抛到线程外退出；本来应暂缓闭合、恢复数据后放行的保护因上游不再读取而永久卡住。先前真实双指只测10帧，漏掉了运行中抖动/恢复路径。

**修法/教训**：新鲜度仍由select按原100ms判定，旧数据不放行；间隔/重复时间戳不杀死reader，继续读取新鲜帧，恢复时记录acquisition_gap。不放宽5N阈值、不屏蔽缺失保护。先以注入220ms延迟复现失败，再验证延迟及冻结时间戳均可恢复、外部采样文件继续增长并释放设备；实际控制器＋假硬件验证缺失保持与恢复闭合。

**ref**：`datasets/tactile_logs/20261019_125918_070391.jsonl`；`/tmp/openarm_force_guard_593483.jsonl`；`/tmp/check_tactile_gap_recovery.py`；`data_collection/tactile.py`。

**复盘**：之前错误地把严格拒绝旧数据等同于永久退出采集，且真实验收只观察启动数帧，未覆盖运行中超时和恢复。应更早检查100ms超时后线程是否仍能产生新帧，而不是仅验证ready=0时夹爪保持。此次补延迟/冻结恢复测试、约31秒逐指真实数据及控制器回归；未用短时真实健康采样冒充真实断流恢复证据。

## WS转接件误把保留边界设在原夹指，而不是末端滑块

**症状**：用户要用WS直接替换夹指，调查和建模却输出了包住原夹指的抱箍；即使数字封闭性、干涉和开口检查通过，结构也不满足目标。

**根因**：没有先明确“保留滑块、拆除原夹指、WS作为新夹指”的承载链；把含多个几何体的URDF finger link当作不可拆的安装对象。方案措辞中的“保留原指”未能暴露双方对“末端”的不同理解，后续验证只在错误边界内自洽。

**修法/教训**：分离DAE中的滑块/紧固件参考，按滑块接口重新取证；隔离旧STL/STEP，禁用旧入口，撤销旧开口限位建议。先画清保留/新增/拆除的部件及安装面，再锁定CAD参数；网格孔位不自动代表可用螺纹孔，必须核实。

**ref**：`docs/xense_hardware/slider_adapter_plan.md`；`docs/xense_hardware/slider_interface_investigation.png`。

---

## CAD 显示三角化会影响默认包络测量

**症状**：同一 WS STEP 在生成显示三角网格前后，默认 BoundingBox 得到的长宽高出现约0.01–0.02 mm差异。

**根因**：默认包络算法可使用已缓存的三角化结果及其离散误差；预览的离散精度不能充当机械接口测量精度。

**修法/教训**：从原始BRep用 `BRepBndLib.AddOptimal(useTriangulation=False,useShapeTolerance=False)` 提取几何包络，单独管理网格显示精度与制造间隙；不要由预览网格倒推精密接口尺寸。

**ref**：`docs/xense_hardware/render_mount_inputs.py`；`docs/xense_hardware/input_geometry_report.json`。

---

## 2026-10-18 旧夹爪目标的迟到应答可越过已经解除的限力锁存

**症状**：限力反馈边界测试中，先有闭合请求、再触发保护并主动张开，旧请求晚到的accepted应答未触发取消。

**根因**：应答回调只看此刻的blocked状态；主动张开已经清除锁存，所以这个快照不能代表旧目标是否仍符合最新意图。缺关节状态分支若无条件取消当前活动目标，也会反复取消安全张开。

**修法/教训**：在应答中核对发送时的固定目标和最新张开意图，取消过时目标；记录活动目标是否为闭合/保持，缺状态时不反复取消张开目标。先有失败复现，再以独立ROS ActionServer实际收到取消、最新目标为张开作为外部证据，不能只检查回调分支。

**ref**：/tmp/check_force_guard_delayed_response.py；/tmp/check_force_guard_delayed_ros.py；/tmp/force_guard_delayed_ros_ro7829zj/result.json；gripper_cmd_node.py::_on_goal_response。

---

## 2026-10-18 停发夹爪命令不等于停止已有闭合动作

**症状**：调查限力反馈接入时发现，仅在超力后跳过send_goal无法撤销已交给位置控制器的闭合目标，不能当作停止夹持。

**根因**：ROS位置Action目标在客户端静默后仍保留于控制器。issued是已发目标，不是此刻实际开口；用它作为保持位置也可能继续向内运动。六维力的后三项是力矩，整体求模同样不能当N阈值。

**修法/教训**：取消活动目标、从新鲜/joint_states取得首次实测位置并固定为保持目标；缺状态则取消并不再闭合。实际ros2_control＋假硬件逐关节终态和目标accepted返回码验证，而非仅看客户端日志。未确认传感器牛顿单位时反馈必须保持关闭，不能将注入数值测试当作标定证明。

**ref**：docs/xense_force_guard_plan.md；/opt/ros/humble/include/gripper_action_controller/gripper_controllers/gripper_action_controller_impl.hpp；/tmp/force_guard_controller_38wwe558/result.json。

---

## 2026-10-18 单指全局缺失标记不能直接复用为双指面板状态

**症状**：双指扩展审查发现，旧窗口把 episode 的全局 missing_reason 用于所有面板颜色，任一指曾缺失就会把健康指也标红；无法据此判断哪根指有问题。

**根因**：单设备时代的 episode 级告警被误当作每设备健康状态。全局健康或“任意一指可用”同样不能代替每设备有效性判定。

**修法/教训**：按配置逻辑名分别缓存曾缺失原因和缺失帧数，窗口与HDF5有效位逐指展示/验证。真实双指注入左指断流：左指35/101有效、右指101/101有效；实际截图左红右绿，B仍保存、摇杆仍丢弃。没有把显示故障改回自动拒存策略。

**ref**：data_collection/tactile_preview.py；data_collection/data_collection.py；/tmp/xense_dual_fault_44dgxb1r/missing.png；/tmp/verify_xense_dual_saved.py。

---

---

## 2026-10-18 复制工作空间的 egg-link 指向旧仓库，源码改动未被启动加载

**症状**：当前仓库已增加夹爪闭合限速，但隔离 ROS Action 服务仍收到一步到 0 的旧命令。

**根因**：source 当前 install 后，实际 Python 模块 __file__ 指向另一个 Medibot_openarm 仓库；当前 install 中 egg-link 残留旧仓库 build 绝对路径。源码静态检查通过不证明运行进程加载了该源码。

**修法/教训**：仅在夹爪启动子进程将当前仓库该包路径置于 PYTHONPATH 首位，保持其他控制组件不变。按同样加载方式重跑真实隔离 Action 服务器，左右各 20 步、约 2.05 秒到闭合，张开直接下发、issued 与服务器收到的位置一致。以后先检查实际导入路径，尤其工作空间被复制/更名时。

**ref**：openarm_ws/scripts/teleop/launch_vr_teleop.sh；/tmp/check_gripper_closing.py；/tmp/gripper_closing_blackbox.json。

---

## 2026-10-18 数采 ESC 在 ROS 回调内 shutdown 导致执行器等待自身

**症状**：新增触觉已真实生成 HDF5，但向实际 CLI 发 ESC 后超过 15 秒仍不退出，触觉线程继续采样，无法正常释放设备。

**根因**：原 `_check_shutdown` 定时回调内调用 `rclpy.shutdown()`；Humble 默认上下文同步调用 global executor.shutdown，执行器等待 outstanding callback 完成，而 outstanding 正是当前 shutdown 回调。最小复现的 faulthandler 栈停在 executor._work_tracker.wait。

**修法/教训**：不改录制按键和主数据节拍，只由键盘设置退出标记，主 spin_once 循环在回调外结束并依次清理设备、节点和上下文。对同一个实际 CLI 重跑 SPACE/B 录制与 ESC 退出，返回码 0，设备可重新打开。保存成功不是退出和资源释放成功的证据。

**ref**：data_collection/data_collection.py:main；/tmp/xense_exit_deadlock_root.log；/tmp/xense_e2e_gtfrxfm3、/tmp/xense_e2e_arxts_ep。

---

## 2026-10-18 触觉深度逐帧归一化造成颜色剧烈跳变

**症状**：真实传感器能正常读帧，深度预览却大幅变色；文件与退出码验收通过仍未发现显示误导。

**根因**：NORM_MINMAX 每帧重设色标，把无接触时约 1e-5 级波动也拉满色谱；先前只验证了预览可生成，没有验证跨帧同色同值的不变量。

**修法/教训**：改为启动时确定的固定色标，显示上下限、保留原始数据；验收应从实际保存的原始深度独立重建颜色，并验证 q 退出、窗口消失和设备可重开。

**ref**：tools/xense_monitor.py、tools/README.md，2026-10-18 用户现场反馈。

---

## 2026-10-18 多命令源 + goal 无频率上限 → 夹爪高频开合

**症状**：夹爪持续做高频开合；电机未发热（排除损坏），驱动日志无异常。

**根因**：测试遗留的 `replay.py` 仍在按 episode 帧发布夹爪值（0.0↔0.044），同时还有多个 bringup / 夹爪节点在跑。夹爪节点的逻辑是"位置变化 >2mm 就立刻发 goal"，没有频率上限，于是命令每次跳变都会触发一个新 goal，接近帧率地反复开合。

**修法/教训**

1. **启动前独占检查**（已在 `replay.py` / `launch_vr_teleop.sh`）：回放启动时统计四个命令话题的发布者，>1 直接拒绝；`replay_base` 时还检查 `/cmd_vel`；VR launch 检测到 replay/另一个 ik_teleop 也拒绝。注意必须先等 ~2s 让 DDS 发现远程发布者再统计，否则会漏报。
2. **goal 频率上限**（已在 `gripper_cmd_node`）：两次 goal 最小间隔 `min_goal_interval_s=0.1`（10Hz）。即使有冲突源，也不会高频开合。实测：2 秒内 18 次（上限 ~21），间隔设 0 时 100 次。
3. 教训：测试进程必须收干净；"变化即发"的外部动作要有速率上限，别假设命令源是单一且稳定的。

**ref**：`replay.py:check_exclusive_command_sources`、`gripper_cmd_node.py`（`min_goal_interval_s`）、2026-10-18 现场故障。

---

## 2026-10-18 夹爪 ActionClient 忙轮询抢 GIL，50 Hz 控制循环偶发迟到 30–180 ms

**症状**

- 数据里 `meta/cmd_age` 的 p95 达 40–60 ms（部分 episode 11–18% 的帧 >30 ms），最大 100+ ms；四个命令通道**同步**变旧。
- 独立测命令话题到达间隔：中位 20 ms 正常，但 p95 80–100 ms、最大 180 ms；同期 `/joint_states` 稳定 10 ms（最大 18 ms），说明系统/DDS 没问题。
- 机器上还有一个 2 天前 `run3D.sh` 启动的 Unity 演示（`RobotLinuxDemo`）占 ~12 个核，rviz2 占 ~4 个核，进一步放大抖动。

**根因**

ik_teleop 进程内的夹爪 ActionClient 会订阅 action status 话题，rclpy 的 executor 因此**忙轮询**（实测 ~100% 一个核）。它与 50 Hz 主控制循环同进程，抢 **GIL**，定时器回调被延迟。判别实验：把该线程的 spin 完全停掉后，命令发布恢复 **50 Hz、最大间隔 23.9 ms、0 次 >30 ms**。

**修法/教训**

- 新增独立进程 `gripper_cmd_node`：订阅 `/gripper/{left,right}/command`（Float32, m），限幅/节流后发 `GripperCommand`，并把**实际发出的位置**回发到 `/gripper/{left,right}/issued`；ik_teleop/回放/推理只发命令话题，进程内不再有任何 ActionClient。
- 采集端记录 issued（实际下发值），语义不变。
- `spin_once(timeout_sec=0) + sleep(5ms)` 这类"小睡"补丁**无效**：`spin_once` 本身仍忙等，线程仍占 ~83% 核；必须把忙轮询移出控制进程。
- 教训：**判断抖动先分清"发布端迟到"还是"采集端阻塞"**——看四个通道是否同步、与帧间隔是否相关、以及独立进程测到的到达间隔；不要只看采集文件里的 age。
- **二阶坑（拆进程后仍复现）**：夹爪节点自己的 50 Hz issued 发布用 rclpy timer，和它自己的 action executor 抢 GIL；且 `send_goal_async` 的 goal/result 未消费，内部状态随时间累积 → issued 发布从 21 ms 渐进劣化到 47–81 ms（右夹爪更差）。修法：**issued 用独立线程固定 `sleep(period)` 发布**（不依赖 executor），并在 goal 回调里 `get_result_async()` 消费结果。修复后 90 秒漂移测试稳定在 21–27 ms。

**ref**：`gripper_cmd_node.py`、`ik_teleop_node.py`、`data_collection.py`（issued 订阅）、2026-10-18 A/B 实测。

---

## 2026-10-17 IK 目标帧是 link7，不是 hand_tcp（差恒定 18 cm）

**症状**：记录"IK 目标位姿"后，`actions_eef_intent` 与 `actions_eef` 之间出现**恒定约 18 cm** 的偏移（方向相同、不随姿态变化），看起来像 IK 永远解不到目标。

**根因**：ik_teleop 的 FrameTask 建立在 `openarm_*_link7` 上，而数据侧的统一末端是 `openarm_*_hand_tcp`。两者之间是 `link7 →(fixed +0.1001 m) hand →(fixed +0.08 m) hand_tcp`，全固定、无旋转 ⇒ 恒定 `(0,0,+0.1801 m)`。

**修法/教训**：发布前乘上 `T_LINK7_TO_TCP`；落盘自检加一条"有效帧上 intent 与 actions_eef 中位差必须 ∈ (0.1 mm, 10 cm)"——≈18 cm 说明漏换算，≈0 说明 intent 是 FK 伪造的。凡涉及两个坐标系/两个 link 的量，先量出它们之间的常量关系，再用一条量级断言把它钉死。

**ref**：`ik_teleop_node.py`（`T_LINK7_TO_TCP`、`_publish_tcp_target`）、`data_collection.py:check_episode`。

---

## 2026-10-17 `actions` 存的是实测 qpos，回放会再叠一次跟踪误差

**症状**

- 用 `replay.py` 回放示教：图上看"跑通了"，但实测摆幅被压缩——joint4 记录 0.985 rad，真机只走 0.816 rad（0.83）；播放结束末端与记录末帧差 10.3 cm（左）/ 7.9 cm（右）。
- 若把 `actions`（= 实测 qpos）直接当命令下发且不做任何平移，整条轨迹会平移约 19–20 cm（纯 FK 交叉验证 19.4 cm，雅可比法 20.1 cm）。
- 迷惑点：脚本回 park 后再测一次 park 姿态，"末态与首帧只差 0.03 rad"看起来像闭环对上了——那是空洞的自洽证据，与轨迹保真度无关。

**根因**

1. `data_collection.py` 把 `actions_eef/actions/actions_base` 都写成观测的逐元素副本：`actions = qpos`（56 个历史 episode 全部逐比特相等）。
2. 控制器对位置命令存在稳态跟踪 gap：joint4 命令 2.0 rad → 实测 1.69 rad（0.31 rad），末端约 20 cm；且 gap 随姿态/负载变化（同一条轨迹内 joint4 的 gap 从 0.12 变到 0.31 rad，非纯重力、也非纯常量，比例压缩特征 0.84、R²≈0.99）。
3. 于是"把实测值当命令发"= 再叠一次 gap；`replay.py` 里的 hands_up 锚定恰好抵消了 t=0 处的 gap（锚定幅度 0.293 rad ≈ 实测 gap 0.310 rad），所以看起来"能跑"，但只抵消常量项、消不掉压缩项。

**修法/教训**

- schema 1.1 起：`actions` = **实际下发命令**（订阅 `/left|right_forward_position_controller/commands` 与 `/gripper/{left,right}/issued`），`actions_eef` = `FK(actions)`，与 `observations/eef` 相减即 gap。
- `replay.py` 按 schema 分派：1.1 直接照发命令、不做平移；1.0 才做锚定近似（并打印警告说明摆幅会压缩）。
- 落盘自检加"防复制"断言：joint1/4/7 上 `max|actions − qpos|` 必须 ≥ 0.02 rad，否则拒绝保存。
- 教训：**"名字承诺的语义"必须由自检保证，不能靠约定**。凡是记录"命令/动作"的字段，都要有一条断言证明它不等于实测；凡是"回放看起来对"，都要用任务空间的外部量（末端落点、摆幅比）验收，而不是用"回到了同一姿态"这种自洽判据。

**ref**：`data_collection/data_collection.py`（`check_episode`、`commands_to_eef`）、`data_collection/replay.py`（`_schema_at_least`）、2026-10-17 实测（episode_23 回放 + placo FK 交叉验证）。

---

## 2026-10-17 沙箱内 `ps`/`pgrep` 看不到宿主进程，导致"服务没在跑"的误判

**症状**：在受限沙箱里执行 `pgrep -af RoboticsServiceProcess`、`ps -eo pid,comm` 返回空，据此判断"XRoboToolkit PC Service 没在运行"；出沙箱后发现该进程已连续运行两天（宿主上真实存在）。

**根因**：沙箱对 `/proc` 的可见范围有限，进程列表被裁剪；`pgrep` 只匹配到自身包装进程。

**教训**：判断"某服务/进程是否在跑"这类宿主状态时，必须在沙箱外执行（或直接查服务自身的日志/端口），不能拿沙箱内的进程列表下结论。

**ref**：2026-10-17 排查 63901 端口时。
