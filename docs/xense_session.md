# 千觉监测工作交接

## 当前：右手双指已接入与实读验收（2026-10-18）

- 本地配置新增右手左指 right_left_finger=OG000981；保留右手右指 right_finger=OG000977。枚举确认两个设备，新设备实际图像/深度/六维力实读成功；序列号映射文件仍被gitignore，模板仅占位。
- 数据采集沿用原主流程和schema1.4/pipeline1.5，逐指独立缓存/匹配/valid。新增每指曾缺失原因和缺失帧数，窗口左/右面板明确物理指，不将一指缺失扩散到另一指。触觉缺失仅告警，B/SPACE保存、右摇杆丢弃、ESC保存退出不变。
- tools/xense_monitor.py默认加载本地映射、两指并排图像/固定色标深度/六维力；--serial可重复并覆盖映射，--devices-file可指定映射。一指错误仍显示其他指，q/ESC/关闭释放所有设备，多指快照按逻辑名分目录。不与数采同时争用设备。
- 真SDK＋隔离ROS域173＋实际CLI窗口SPACE/ESC验收退出0：/tmp/xense_e2e_2l60zpoj，96主帧，两指96/96有效。/tmp/verify_xense_dual_saved.py独立重开逐指验证PNG像素摘要、SDK力值、因果匹配和身份；ReplayEpisode读取通过。
- 真双指＋左指停止读取＋实际Joy输入验收：/tmp/xense_dual_fault_44dgxb1r，101主帧，左指35有效/66缺失、右指101有效；缺失位置为空PNG/NaN/哨兵值。实际截图左红右绿，B保存、下一段摇杆丢弃、ESC清理通过。独立验证退出0，无额外/临时文件。
- 独立监测各60帧与快照：/tmp/xense_dual_headless_20261018，每指PNG与原图相等、固定色标可逐像素重建、力/身份/释放分别通过。最终版真窗口q退出与两设备重开：/tmp/xense_dual_monitor_gui_dxkln346，退出0、窗口消失、两个设备均重新打开/读取/释放；启动耗时不再计入帧率，真实截图两指约30Hz。
- 测试修正记录：故障测试最初第二次B短于原300ms去抖被忽略，已延长测试按键间隔；直接节点测试Qt destroy后进程退出前的窗口检查不等同CLI终态，改由后续独立进程核对前一进程退出后的窗口消失。均未修改原控制语义来迎合测试。
- 语法/离线显示/单指兼容文件保存检查通过。此前GUI权限阻塞已获准解决；未启动机器人运动，仍未进行三真实相机＋真机运动联合示教。当前无阻塞，下一步按原菜单13使用；独立查看则conda activate vtla_medibot后运行python tools/xense_monitor.py。
- 保留其他已有修改，未安装依赖、未提交Git、未启动长期占设备进程。实施/数据流见docs/xense_dual_finger_plan.md和docs/xense_collection_plan.md。

## 当前：触觉缺失仅告警，由主流程决定保存（2026-10-18）

- 用户已明确覆盖旧决策：不再因触觉缺失自动作废。B/SPACE 保存，右摇杆按下丢弃，原主流程质量校验和 ESC 保存退出不变。下方旧的“整段拒存”记录仅代表历史状态。
- 已移除触觉启动门、主帧阻断和保存拒绝门；逐传感器独立匹配。窗口显示当前/本段曾缺失，但不出现 INVALID/REJECTED。缺失行 valid=false、空PNG、NaN力/时间、sample_id=-1，不伪造旧帧；schema 1.4 / pipeline 1.5。全缺失也可保存，decoded_shape=(0,0,0)。
- 实施计划 docs/tactile_missing_policy_plan.md；/tmp/check_tactile_optional_save.py 用历史真实episode构造正常/部分缺失/全部缺失，经实际 B处理器与保存代码生成文件，右摇杆处理器不生成文件；多设备选择故障隔离和启动无触觉门通过。独立子进程 /tmp/verify_tactile_optional.py 重开每个文件逐主帧断言 valid、空PNG/NaN/哨兵值、原actions/时间完全一致，退出0。产物 /tmp/tactile_optional_acceptance。
- 以上是离线文件/处理器验收，不是真手柄输入或真窗口验收。真实GUI/设备联合验收仍受此前权限审核超时限制，未重新尝试。下一步获准后补真实窗口与缺失显示/保存退出联合验收；不驱动机器人。

## 最新：数采内置触觉实时窗口（2026-10-18，待真实窗口验收）

- 已实现：data_collection/tactile_preview.py 在主线程复用缓存显示图像、六维力、接收年龄、主帧匹配及缺失锁存/上段结果；默认 tactile.preview=true，约10Hz。窗口 SPACE/ESC/关闭走原主流程，未增加采集入口、未改变存储格式；原终端/手柄控制保留。
- 已同步 README、数采指南、架构计划和 CHANGELOG；未提交代码，保留已有夹爪等修改。
- 验证：项目环境 py_compile、diff --check；/tmp/check_tactile_preview_offline.py 检查真实历史 PNG 的离线绘制、正常/过期/恢复后拒存颜色及 SPACE/ESC/关闭委托。/tmp/tactile_preview_offline/{healthy,missing}.png 是离线画布，不是真窗口截图。
- 阻塞：真实设备/桌面联合验收的升级权限审核两次 TIMEOUT，命令均未执行。未证明窗口生命周期、实机性能和新增窗口下设备释放，不宣称完整交付；不反复重试权限申请。
- 下一步：获准后运行 /tmp/xense_integration_accept.py gui（source source_all.sh，vtla_medibot，隔离ROS域173，仅模拟主源、真实触觉、不驱动机器人），核对实际窗口截图、SPACE录制、ESC保存退出、退出码/窗口消失/设备重开，并独立重开HDF5。补充实际缺失红色/整段拒存及窗口关闭验收。

## 最新：夹爪闭合减速（2026-10-18）

- 已按用户确认将左右夹爪闭合目标斜率限制为 0.022m/s（全行程约2秒），张开不减速；参数 closing_speed_m_s。保持原主数采和 issued 语义。
- 已验证独立 ROS 域174的真实 Action 服务：左右各20次渐进闭合、约2.05秒，张开首目标直接全开、延迟约99ms，issued 与收到的目标一致；进程测试结束。产物 /tmp/gripper_closing_blackbox.json。
- 修正夹爪启动子进程导入路径：本机复制的 install egg-link 指向旧仓库，现明确加载当前源码；其他控制组件未改。语法与 git diff --check 通过。
- 下一步：用户正常结束已有遥操作/数采后重新启动菜单12/13；没有擅自重启或驱动现场真夹爪。软件目标斜率不是硬件速度/夹持力保障，真实接触闭合速度尚未现场实测。

## 触觉采集交付状态

- 当前状态：按用户确认只将右手右指图像和六维力并入原数采，保持三相机触发、perf_counter 主时间轴和 B/SPACE/ESC；触觉缺失打印错误、整段拒存。代码、配置、HDF5 schema 1.3 / pipeline 1.4、用户指南和变更记录已同步。软件接入已通过真实 SDK + 隔离 ROS 输入验收，不等于已进行真机运动联合示教。
- 验收产物：/tmp/xense_fixed_e0modw0u（GUI/重开日志、PNG、NPZ）；原版 90 帧无窗口和 300 帧窗口采集也已通过，新鲜设备时间戳约 30 Hz。
- 接入调查产物：/tmp/xense_collection_preflight_8ylhuuev/result.json（真实采样、调度和压缩）；/tmp/xense_offline_probe_wtibpw0y（运行配置、live/offline.npz）；独立进程重开逐帧/逐字段验收通过，所有采集进程均已结束、设备已释放。
- 交付验收产物：/tmp/xense_e2e_gtfrxfm3（SPACE、90主帧）、/tmp/xense_e2e_arxts_ep（原B键、90主帧）、/tmp/xense_e2e_1717jogr（关闭触觉兼容），均 CLI 正常退出 0；PNG逐像素、力值、因果匹配、时钟/长度已独立重开验证。/tmp/xense_fault_accept_720vtyx4 的三个故障场景均无最终/临时 HDF5。实际硬件未被用于机器人运动，测试只用私有 ROS 域 173。
- 下一步：按原菜单13或原数采命令使用；无需另开监测脚本。接入第二指时在本地 sensors 映射添加真实设备并做双指真机验收。可选现场三台真实相机/真机运动联合试录尚未执行，不是此次模拟主源验收结论。
- 待确认项：无；用户已锁定数据内容、右手右指和缺失整段拒存。本机真实序列号配置在被忽略的 data_collection/tactile.local.yaml，可入库范围仅去敏模板；没有执行 git commit。
- 环境事实：Python /home/dreams/anaconda3/envs/vtla_medibot/bin/python；SDK 2.2.1；设备序列号 OG000977；GPU RTX 5070 Ti Laptop。沙箱内视频/GPU 不可访问，不能据此断言驱动坏了。已有无关 pip check 缺失项见 tools/README.md。
- 工作树已有其他未提交修改，未回退或修改那些功能。
