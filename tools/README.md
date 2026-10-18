# 千觉传感器实时监测

在仓库根目录运行（不需要启动 ROS、机械臂或底盘）：

```bash
conda activate vtla_medibot
python tools/xense_monitor.py --list
python tools/xense_monitor.py
# 指定序列号；点击监测窗口使其获得焦点，按 q / Q / Esc 退出；也支持关闭窗口或 Ctrl+C
python tools/xense_monitor.py --serial OG000977
# 无窗口采集 150 帧，保存最终原始数据和预览
python tools/xense_monitor.py --headless --frames 150 --snapshot-dir datasets/xense_check
```

默认每秒最多读取 30 次。左侧是校正触觉图像，右侧是深度伪彩；色标固定为 SDK 原始值 `0～0.3`，运行中不随每帧极值改变。该默认值参考本次观察到的约 0.294 峰值，仅为显示范围，不代表设备量程或物理单位；低于/高于色标范围的值显示为端点颜色，原始数据不裁剪。不加平滑，避免掩盖真实变化。需要调整灵敏度时重新运行 `python tools/xense_monitor.py --depth-range 0 0.1`。窗口顶部显示固定色标及当前实际深度范围、六维合力和实际轮询频率。深度和六维合力保留 SDK 原始单位及顺序，本工具不做未经确认的米/毫米、轴向或力矩换算；无接触时的小量不应直接当成故障。`--fps 15` 可降低轮询负载；显示帧率不是设备独立采样率。

每次启动默认生成 `datasets/xense/<时间戳>/monitor.jsonl`，逐帧保留时间戳、是否新帧、读取耗时、形状、深度范围和六维合力，以及打开/结束/错误/释放事件；opening 事件记录固定 depth_range。`--log 路径` 可指定新文件，拒绝覆盖已有日志。快照包含 `rectify.png`、`preview.png`、`data.npz`（rectify、depth、wrench、sensor_timestamp、serial、depth_range），只保存退出时最后一帧；不是连续图像录像。按 q 结束整个监测进程并释放设备，不是只关闭显示。

## 环境检查结果（2026-10-18）

- 环境：`vtla_medibot`，Python 3.10.20；xensesdk 2.2.1、numpy 2.2.4、opencv-python 4.12.0.88、cypack 0.1.2、pyserial 3.5、pyudev 0.24.5、xense-cyclonedds 0.1.1 已安装。
- USB 真机：`3938:1299`，序列号 `OG000977`；本次枚举 `/dev/video20`，程序使用序列号，不锁定易变的视频编号。
- 实读成功：校正图像 uint8 `(700,400,3)`、深度 float32 `(700,400)`、力场 `(35,20,3)`、六维合力 `(6,)`；SDK 报告使用 RTX 5070 Ti Laptop GPU，驱动 595.91.07。
- 没有安装独立 `onnxruntime` / `onnxruntime-gpu` / torch / conda CUDA 工具包，但当前 SDK 的实际推理路径可运行；不根据旧版 README 盲目补装或改动共享依赖。
- `pip check` 有既存、与本工具无关的告警：`generate-parameter-library-py 0.7.5` 缺少 jinja2、typeguard。未改动虚拟环境。
- 未发现专用 `99-xense.rules`，但当前用户已实际读取 USB 配置及视频。其他账户/重新插拔后若无权限，再按官方文档配置 udev，不需因此用 sudo 跑 Python。

## 数据流与故障行为

`scanSerialNumber → 固定序列号 → Sensor.create → 同次 selectSensorInfo(Rectify, Depth, ForceResultant, TimeStamp) → 校验 → JSONL + 固定色标窗口 → 可选快照 → release`。色标启动时确定，整个循环不变；只裁剪显示颜色，不改变日志/NPZ 原始深度。

2026-10-18 真机验收通过：向真实窗口注入 q 后，进程退出码 0、窗口消失，随后设备可重开读取；从保存的原始深度独立重建固定色标图，与实际预览逐像素一致。默认 0～0.3 和自定义 0～0.1 均验证通过。

只支持一个明确目标：发现多个设备必须用 `--serial`，不静默选择其中一个。不自动降级为仅图像，深度/力不可用、形状异常、非有限值或时间戳连续停滞超过 3 秒都会报错并返回非零；正常结束返回 0。异常路径同样释放已创建的设备。程序不会更改传感器标定、执行复位、控制机器人或自动重连。SDK 原生阻塞调用的超时不由 Python 循环保证；自动化验收建议外层使用 `timeout 60 ...`。

若在受限沙箱中能枚举但不能打开 `/dev/video*`，或 `nvidia-smi` 失败，应先在获授权的真实设备环境复核；本次真机已排除此类沙箱假故障。无桌面时用 `--headless`；Qt/xcb 依赖错误需按官方说明解决，不删除系统插件。

官方来源：用户提供的 XenseRobotics/xensesdk 仓库 README（核对 HEAD `d73909c23843f4e2429db21b7f0b362280248835`）；实际 API 参数以已安装 2.2.1 的运行时签名为准，不能照搬旧文档的 `use_gpu` 参数。
