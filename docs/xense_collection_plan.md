# 千觉触觉并入数采：调查与实施计划

> 当前决策已更新：触觉缺失只告警，不拒绝录制/保存，不阻断主帧；B 保存、右摇杆按下丢弃。schema 1.4 用 valid 显式标记缺失。以下原“整段拒存”及窗口拒存锁存内容仅是历史方案和当时验收，已被用户新决策取代。当前数据流与验收见 [实施计划](tactile_missing_policy_plan.md) 和 [交接](xense_session.md)。

## 当前右手双指数据流与验收

- 配置：right_left_finger=右手左指、right_finger=原右手右指，保留旧字段。真实序列号仅在被忽略的本地配置，仓库提供双指占位模板。
- 数据流：每设备 SDK 线程/有界缓存 → 各自 latest available<=主帧匹配 → 同一 EpisodeBuffer 的逐指 valid/PNG/六维力/时间数组 → 同一 HDF5。缺失为 None、存为显式无效行，schema 1.4 / pipeline 1.5 不变。
- UI：主线程只读缓存，左右并排，每指独立实时状态、曾缺失原因和缺失帧数，不用全局曾缺失决定所有面板的颜色。原主相机时间轴与录制控制不变。
- 已通过真实双SDK＋隔离ROS＋CLI窗口录制/退出与独立文件重开，96主帧两指全部有效。注入左指停止后101帧中左35有效/66缺失、右101有效，B保存/摇杆丢弃通过。独立监测双指图像/固定色标/六维力和q退出、两设备重开通过。见交接中的产物路径；未驱动机器人，未做真实三相机联合运动试录。

详见 [双指实施计划](xense_dual_finger_plan.md)。下面单指调查与拒存记录为历史，不代表当前策略。

## 数采实时显示增量（2026-10-18）

- 数据流：原 SDK 线程 → 有限缓存 → 主相机回调匹配/入 episode；新增的主线程 `TactilePreview` 只经 `snapshot()` 读取同一缓存并解码 PNG，约 10 Hz 绘制。无第二个设备句柄、无独立录制线程，不改变 HDF5 schema 或时间戳语义。
- 状态：窗口展示实时新鲜度与 episode 缺失锁存两种不同信息；当前恢复不撤销本段故障，停止拒存结果保留到下段开始。完整性判定仍由原健康检查、主帧匹配及停止边界复查负责，不由 GUI 刷新频率决定。
- 生命周期：CLI 主循环创建/更新窗口；SPACE 委托原 toggle_recording，ESC/窗口关闭委托 request_shutdown，统一经过主流程保存或拒存与设备清理。窗口在设备/节点释放后关闭。`tactile.preview: false` 保留无窗口路径。
- 当前验证：语法、离线实际 PNG 绘制、正常/过期/拒存颜色及按键/关闭事件委托已检查；离线测试不证明桌面窗口或设备释放。真实 SDK＋GUI＋隔离 ROS 验收因权限审核两次超时未执行，不能沿用下面旧版无此窗口的验收作为新窗口验收。

状态：已按用户确认内容实现并通过下述软件接入验收；未执行真机运动联合示教。日期：2026-10-18。以下调查阶段候选仅作取舍记录，交付范围以“已锁定决策”和“实现与验收结果”为准，不再有待用户选择项。

## 已锁定决策与实施顺序

- 用户确认只采 Rectify 图像和 ForceResultant 六维力；设备安装在右手右指，逻辑名 right_finger，当前本机设备 OG000977。未来双指通过显式增加设备配置接入，不自动猜测手侧。
- 触觉缺失/过期/读错时打印错误，当前整段 episode 作废；禁止通过跳帧、填零或恢复后继续保存掩盖缺失。启动前触觉未就绪时拒绝开始录制。
- 保持原主时间轴及 B/SPACE/ESC 控制。实现独立线程采集、1 秒有界缓存；主回调按 available_perf_counter <= 主帧时间选择最近已完成样本，并用接收时刻检查年龄（默认最多 100ms）。只做软件因果对齐，不宣称曝光同步。
- 图像使用无损 PNG，六维力保留 SDK 原始数组，不保存深度/力场/伪彩，不自动重新标定。PNG 编码在工作线程，不占用主回调。
- HDF5 schema 1.3 / pipeline 1.4：observations/tactile/right_finger/image、image_lengths、force_resultant；meta/tactile/right_finger 保存 receive/available/SDK/capture 时间戳、age、sample_id/is_new、设备与 SDK 信息。全部第一维与主帧 N 一致。
- 新增本地设备配置 tactile.local.yaml（gitignore）和去敏 example；公共配置只给功能/同步参数。菜单仅数采分支切换到已验证的 vtla_medibot，不迁移 VR/控制进程。
- 顺序：先写触觉适配/缓存与严格错误状态，再接入 EpisodeBuffer/回调/启动退出和入口，随后临时脚本做针对性校验、真实传感器有限帧测量与隔离 ROS 全路径 HDF5 验收，最后同步文档。
- 验收必须同时包含：真实 SDK 读取；每帧因果匹配/年龄和 PNG/六维力可解码；最终 HDF5 独立进程重开；触觉故障后的整个 episode 无最终/临时文件；设备释放后能重开。隔离输入不能发向真机命令话题，模拟主流程不冒充全真机试录。

## 接入前链路与保持不变量

- data_collection/data_collection.py：三路 CompressedImage 经 ApproximateTimeSynchronizer 配对（queue_size=10、slop=0.05s），触发 _on_images_synced。
- 主帧时间是在该回调入口读取的 time.perf_counter()，不是任何相机的 header.stamp 或物理曝光时间；control_hz 是保留参数，真正节拍由配对回调决定。
- 回调快照读取最近关节、命令、底盘、intent；读取最新 TF。命令缺失/陈旧、TF 缺失会跳过整帧。
- EpisodeBuffer 在内存存整段数据，三路相机保留 JPEG 字节；停止时 FK、自检、写临时 HDF5，再 os.replace 成最终 episode。不能直接追加整段原始触觉图像/深度而不评估内存。
- 接入前 schema=1.2、pipeline=1.3；接入后仅增量升级为 schema=1.3、pipeline=1.4。回放仍读取 actions/base/timestamp，新增 observation 不改变已有动作含义。
- 菜单数采分支原激活 openarm，实际缺少 xensesdk；已仅将该分支改为 vtla_medibot。source source_all.sh 后已实际导入数采并加载 FK（18 个 URDF 关节），未迁移 VR/控制进程。

## SDK 与真实设备取证

官方来源：XenseRobotics/xensesdk 的 main/README.md 与官方 xensesdk-cn.readthedocs.io 文档；安装版本的实际签名优先，旧 README 的 use_gpu 参数不适用于当前签名。

OG000977 真机同次 selectSensorInfo 实读 20 次：

| 输出 | 实际形状/类型 | 单帧未压缩大小 |
|---|---|---|
| Rectify | (700,400,3), uint8，BGR | 840,000 B |
| Depth | (700,400), float32 | 1,120,000 B |
| Force | (35,20,3), float64 | 16,800 B |
| ForceResultant | (6,), float32 | 24 B |

- 同时读取以上输出和 TimeStamp/CaptureTimeStamp，耗时 p50 6.23ms、p95 7.68ms，首次 23.04ms；这只是本次 20 次的小样本，不当作延迟上限。
- 实测两种 SDK 时间戳都是约 1792310391 秒的墙钟量级；perf_counter 约 428870 秒，不能直接相减。CaptureTimeStamp 的严格曝光定义尚未核实，不宣称硬件同步精度。
- README 标注 Rectify 为 BGR、Depth 单位 mm；力/力矩轴序与单位未充分说明，原样保存及记录 SDK 版本，不臆造单位或换算。
- 所有上述数据按 30Hz 原样存约 59.3MB/s，即每分钟约 3.56GB/传感器，尚未计 Python 拷贝、列表及保存时 stack 的额外内存。压缩率必须用真实帧测量。
- 当前 ROS 只读图发现测试没有发现所选的三路相机/命令/joint_states 话题；不启动机器人、不假称完成实机全链路数采验收。

## 接入候选与推荐

1. **主回调直接调用 SDK**：改动少，但每帧额外阻塞约数毫秒，设备异常可能卡住主流程，不推荐。
2. **独立采集执行单元 + 有界时间缓存（推荐）**：传感器持续取样，主相机回调不等待触觉，只按主帧时刻选取已完成的最新触觉样本；多一层生命周期/缓存管理，需要实测执行隔离与内存开销。
3. **独立 ROS 触觉发布节点**：可跨主机部署、故障隔离好，但要增加话题/消息协议、时间同步和大数组序列化开销；当前单机单传感器并不需要先引入整套协议。

本次不改变主时间戳定义，也不引入“硬同步/软同步”多个运行分支。若用户目标实际上是曝光级同步，那是上游时间基准的另一项决策，应先讨论，不以增加 mode 掩盖差异。

## 实测补充：压缩、调度与离线重建

### 执行隔离小样本

2026-10-18 实际 OG000977，主侧用绝对 deadline 的 30Hz 定时探针，baseline/后台线程/后台进程各运行 4 秒、120 次 tick；采集端每次读取四类输出，约 30Hz。**没有并行运行三路真实相机、ROS 回调或编码负载，以下不能当作全链路性能承诺。**

| 测试 | 主探针迟到 p95 / max | SDK 读取 p50 / p95 / max |
|---|---|---|
| baseline | 0.082 / 0.099 ms | 不读取 |
| SDK 后台线程 | 0.088 / 0.096 ms | 6.80 / 13.39 / 18.58 ms |
| SDK 后台进程 | 0.085 / 0.090 ms | 9.00 / 21.22 / 50.01 ms |

结论：本次 SDK 读操作未复现先前 ActionClient 的严重 GIL 争抢；不能仅因“原生 SDK”就预设必须拆进程，也不能以该短测证明长时间稳定。线程是可进一步实测的最小实现候选；单次进程慢读不能归因于进程模型。

### 实际帧存储

对上述真实采集中的 6 帧做逐帧编码（不是随机/全零模拟数据），原始数据每帧 1,976,824 B：

| 方法 | 大小与开销 | 代价 |
|---|---|---|
| 图像 PNG level 3 | 平均 218,560 B/帧；编码约 19.14 ms/帧 | 无损，但编码余量小，不能放进主回调 |
| 图像 JPEG quality 95 | 平均 42,828 B/帧；编码约 0.43 ms/帧 | 有损，不可默认为与 SDK 原始图完全一致 |
| 深度 zlib level 1 | 平均 957,474 B/帧；编码约 20.52 ms/帧 | 无损但本样本压缩收益低，不适合和 PNG 串行挤入 33ms |
| 数值 HDF5 LZF + shuffle | 6 帧文件 4,780,868 B；写入约 4.67 ms/帧 | 含元数据开销；仍需有界缓冲和磁盘吞吐验收 |
| 全部四类数组 HDF5 LZF + shuffle | 6 帧文件 7,745,391 B；写入约 10.34 ms/帧 | 含元数据开销；较简单的全无损候选 |

以样本外推 30Hz：PNG 图像 + 数值 LZF 约 1.83GB/分钟，全数组 LZF 约 2.32GB/分钟。**仅为当前小样本估算，不是最大容量界限，接触形变和噪声可能改变压缩率。** 独立进程重开所有 LZF 数据集，逐字段逐帧确认 dtype/shape/数值一致；6 张 PNG 独立重读与原始图逐像素一致。产物：/tmp/xense_collection_preflight_8ylhuuev/result.json、original.npz、numeric_lzf.h5、full_lzf.h5、png3_*.png。

### 官方离线重建路径已在当前版本实证

官方数据采集指南描述 exportRuntimeConfig + createSolver：保存校正图像和运行配置，事后重建深度/力。实际 SDK 2.2.1 已核对：

- OG000977 生成 runtime_OG000977 文件，843,473 B；Sensor.createSolver(runtime_path) 可用。
- 同一张实际 Rectify 图像作为 rectify_image 输入，重建 Depth/Force/ForceResultant，三者与在线读取结果逐元素完全相同（最大绝对差均为 0）。
- live.npz、offline.npz 和配置已生成，另起进程从文件独立重开，逐字段核对相等。产物：/tmp/xense_offline_probe_wtibpw0y。
- **范围限制：只验证了一帧与当前运行配置，未验证接触变化、长序列、重新标定或跨版本重建。** 不能据此承诺任意未来 SDK/硬件输出都可无差复原。
- 这是可以让“实时保存大量派生数组”不再必要的上游选择；若采用，必须保证图像无损、配置与每段数据绑定、记录 SDK 版本，并增加多帧重建验收。不能默默用 JPEG 代替无损输入后还承诺重建等价。

## 已实现的数据与同步契约

- 主轴仍为 data/demo_0/timestamp；所有触觉字段第一维 N 必须与主帧逐项一致，不另建独立 episode 时间轴。
- 对每个主帧 t，从有界缓存中确定性选取 receive_perf_counter <= t 的最新已完成样本，不选择未来样本，不在主循环临时读取并冒充 t 时刻的数据。
- 每帧记录 received/available（本机 perf_counter）、age=t-received、SDK TimeStamp/CaptureTimeStamp、新帧/重复样本标志；接收年龄不等于物理曝光时间差。只有编码已完成的样本可以被主帧使用。
- observations/tactile/right_finger 保存无损 PNG 和 ForceResultant；meta/tactile/right_finger 记录采样时刻及设备/SDK/策略元数据。设备对应用户确认的右手右指。
- 推荐只保留原始校正图像和所选数值，不保存伪彩预览，也不向训练数据加滤波/归一化。压缩必须明确是否有损，数值不做单位变换。
- 触觉启用时属于必需模态：启动无样本拒绝录制，任何录制故障锁存当前 episode 作废，恢复数据不撤销作废，停止前再次检查；不跳帧救活残段、不填零。现有无触觉配置继续可用，不依赖 SDK 导入。

## 调查阶段的采集内容候选（用户已选 1）

1. Rectify + ForceResultant：存储最轻，适合图像触觉与合力训练，但缺深度和局部力分布。
2. Rectify + Depth + Force + ForceResultant（推荐）：保留视觉、形变、局部接触与合力，训练信息完整，但须落实压缩/磁盘缓冲，不能直接把全部原始帧堆内存。
3. 全部 SDK 输出：可保留标记点/网格等，但高度冗余、吞吐与格式负担大，没有明确训练需求时不推荐。
4. **无损 Rectify + 运行配置 + 在线六维合力，深度/局部力场离线生成**：当前单帧实证重建相同，能显著减少录制数据量；但多帧/重标定/跨版本重建仍需验证，训练前多一道处理。如果深度/局部力场不要求录制时就存在，可优先讨论这一上游选择，而不是同时实现两条长期分支。

## 实施步骤与外部验收门

1. 用户确认采集内容、安装位置、缺失处理策略，锁定 schema 增量、配置字段和容量预算。
2. 实测后台采集对主帧节拍的影响和真实帧压缩吞吐；据此确定执行隔离、压缩和有界缓冲，不凭假设选线程/进程或无界内存堆积。
3. 实现 SDK 采集适配层/缓存/生命周期、主帧对齐、EpisodeBuffer/HDF5 扩展；同步数采入口环境，保持原有动作/相机数据语义不变。
4. 验证每个传感器每个主帧：因果选择、age 非负且不超阈值、形状和有限值、错误/断流可观测、退出可重开、无触觉兼容。
5. 真触觉 + 隔离 ROS 输入的端到端 episode 保存，自独立进程重开最终 HDF5，逐帧核对时间索引、设备身份、原始值、JPEG/数值可解码性及返回码；模拟输入不向真机控制话题发布。完整真机主流程未运行时如实标记未验证，不能用模拟测试冒称真机全链路。
6. 若现场全链路输入可用，再运行真实主数采落盘并独立验收。更新 README、用户指南、架构/计划、CHANGELOG 和会话记录。

## 实现与验收结果

- 核心文件：data_collection/tactile.py 为 SDK 采集/有限缓存/诊断；data_collection.py 仅扩展原 EpisodeBuffer、原相机回调、录制门和资源释放。没有新的录制入口、独立触觉 episode、动作通道或相机同步协议。
- 每个线程约缓存一秒的压缩样本。原 EpisodeBuffer 仍存整段编码后的图像；没有将既有存储重构为流式磁盘。无损 PNG 本次约 220KB/帧，约 0.4GB/分钟/指；长段仍须预留内存和保存时打包空间。
- 真实 OG000977 + ROS_DOMAIN_ID=173 / ROS_LOCALHOST_ONLY=1 的隔离 ROS 源；模拟三相机/Joints/命令/TF，仅验证软件主链路，不进入真实机器人控制域。
- 实际 CLI：SPACE 开始/停止、90 帧主流程和 ESC 退出成功，退出码 0。独立进程重开最终 episode，逐帧检查 PNG 原像素 SHA256、SDK 六维力、严格 latest available<=主帧匹配、年龄/时钟与各字段形状；全部 PASS。主帧间隔 p50 33.39ms、p95 34.22ms、max 34.56ms；触觉接收年龄 p50 25.91ms、p95 55.14ms、max 60.34ms。产物 /tmp/xense_e2e_gtfrxfm3。
- 原右手 B 通过 Joy 话题开始/停止、同样保存 90 帧并 ESC 退出；独立验证同上全部 PASS。主帧间隔 p95 34.39ms、max 34.92ms；触觉年龄 max 54.68ms。产物 /tmp/xense_e2e_arxts_ep。
- 关闭触觉的旧路径保存 90 帧、无 tactile observation、ESC 退出 0，产物 /tmp/xense_e2e_1717jogr；ReplayEpisode 读取新 schema=1.3 成功，无任何回放命令发送。
- 故障门逐场景 PASS：启动缺设备拒绝录制；录制 30 帧后停止真实 SDK 采集流，随后打印错误并拒存整段；保存前停止真实采集且故意不运行健康定时器，停止边界仍拒存整段。独立检查三场景均无最终/临时 HDF5，产物 /tmp/xense_fault_accept_720vtyx4/result.json。连续各场景会真实重开设备，证明此前已释放。
- 验证脚本留在 /tmp/xense_integration_accept.py、/tmp/xense_verify_saved.py、/tmp/xense_fault_accept.py；本仓库没有既有测试框架，未新增框架或测试目录。脚本依赖实际硬件，不能用其模拟主源结果冒充全实机联合示教。
- 验收发现并修复退出死锁：原 ROS 定时回调内 shutdown 等待自身；最小 faulthandler 栈证据 /tmp/xense_exit_deadlock_root.log。现仅由主循环在回调外响应退出与清理，原 ESC 语义不变；见 docs/pitfalls.md。
- 真实本机设备配置已在 gitignore 文件 tactile.local.yaml，仓库只提供去敏 example；未安装/升级依赖、未提交 git、未启动机器人运动。双指硬件未接入，不能宣称已完成多设备实机验证。
