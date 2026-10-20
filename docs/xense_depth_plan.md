# 双指触觉深度采集与实时显示

状态：2026-10-19实现及非运动真实双指验收完成。未修改现有episode，不驱动真机器人。

## 目标与不变量

最新录制语义：pipeline1.7仍使用schema1.5；超过100ms的完整样本允许录制并保留年龄，连续1秒无新完成样本或设备错误才判缺失。窗口以DELAYED区别MISSING，不影响独立力100ms保护。见docs/xense_force_cache_plan.md。

同一次SDK调用读取Rectify、Depth、ForceResultant及时间戳，共用原因果匹配及valid；新增深度不改变主帧时间轴、5N限制或B保存/右摇杆丢弃/ESC退出。旧episode不修改，不能补算成真实深度。

## 存储取舍

1. 原始浮点数组常驻episode：实现简单，但双指30Hz增加大量内存。
2. 推荐：SDK深度原dtype无损压缩缓存，保存时逐帧解压写入HDF5 depth[N,H,W]（gzip+shuffle），保持精度、避免整段堆叠。
3. uint16/PNG量化：较省空间，但丢精度并引入比例协议，不选。

新增schema1.5/pipeline1.6。每指depth保存SDK数值、单位mm及dtype；无效主帧填NaN，整段该指全缺失且无尺寸依据时用(N,0,0)、all_missing=true，禁止编造尺寸。窗口每指并排原图和深度伪彩，默认固定0..0.3mm色标，明确标范围、最小/最大值；色标不影响存储。

## 实施与验收

1. 真设备核对Depth形状、dtype、有限性以及与Rectify同尺寸；确认API单位。
2. 扩展不可变sample和采集调用、日志摘要；保存前核对depth字节/形状，保持缺失只告警。
3. 实时窗口增加固定色标深度；缺失时不伪装为新鲜画面，按原主流程退出。
4. 真实双指读数→episode保存→独立进程重开逐指逐帧比对原始深度，核对缺失NaN与valid、B保存/摇杆丢弃；窗口实际截图及ESC/资源释放验证。未驱动真机器人。
5. 更新用户指南、README、CHANGELOG和交接。旧浏览器可忽略新增字段，旧HDF5仍可读。

## 验收结果

- 真实SDK探测：两指Depth均700×400、float32、全有限；同次调用Rectify/Depth/ForceResultant成功，独立监测快照 `/tmp/xense_depth_probe`。单位依据官方API的Depth说明（mm）。
- 真实窗口＋隔离ROS测试主流：`/tmp/xense_dual_fault_gui_accept.py` 返回0，产物 `/tmp/xense_dual_fault_qpnobvl7`。101主帧右指101有效，主动停止左采集后左35有效/66缺失；B保存成功，右摇杆丢弃不增加文件，ESC请求退出，SDK释放两设备。实际截图 `missing.png` 左红右绿，每指有原图/固定色标Depth/min/max及色条。
- 独立进程重开实际生成HDF5：每个有效主帧深度float32、shape=(700,400)、SHA256与采集时原始Depth字节一致；每个缺失主帧深度全NaN，valid/原图/六维力/时间戳匹配不变。原回放加载器可读schema1.5。
- `/tmp/check_tactile_optional_save.py`＋独立重开返回0：健康、混合缺失、全程缺失均能B保存，右摇杆无文件；合成含负值深度逐值无损，缺失NaN，整段全缺失depth=(N,0,0)、all_missing=true。
- `/tmp/check_depth_preview_fixed.py` 返回0：逐指原图不变、0..0.3mm固定色标逐像素一致，替换一指深度不改变另一指色标，不做逐帧自动拉伸。`/tmp/depth_preview_fixed.png`。
- 退出后真实双指重开/读取/释放均成功，`/tmp/xense_depth_reopen.jsonl`。长测最终返回0，`/tmp/force_guard_live_e371gwy9`，约47秒左右各901/906采样、订阅者1385帧ready；逐指无致命error且有released。实际采样约19Hz，编码深度中位约930KiB/帧/指，30Hz为上限而非达成频率。测试退出初次因测试脚本关闭节点后继续spin触发closed journal，修正测试为移出executor后close，生产退出流程未改。
- 5N纯力/逐指max与配置检查、220ms延迟及冻结时间戳恢复、无效色标配置拒绝、py_compile和git diff --check均通过。没有通过关闭保护或增大100ms新鲜度来掩盖负载。
# 2026-10-20 当前策略更新

用户要求数采不再保存深度图。schema1.6/pipeline1.8已移除depth写入和保存前深度校验；深度缓存仅用于实时窗口。本文此前的深度落盘设计属于历史，不作为当前输出约定；当前字段见data_collection/README.md。
