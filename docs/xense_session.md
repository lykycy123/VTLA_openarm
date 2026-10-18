# 千觉监测工作交接

- 当前状态：按用户确认只将右手右指图像和六维力并入原数采，保持三相机触发、perf_counter 主时间轴和 B/SPACE/ESC；触觉缺失打印错误、整段拒存。代码、配置、HDF5 schema 1.3 / pipeline 1.4、用户指南和变更记录已同步。软件接入已通过真实 SDK + 隔离 ROS 输入验收，不等于已进行真机运动联合示教。
- 验收产物：/tmp/xense_fixed_e0modw0u（GUI/重开日志、PNG、NPZ）；原版 90 帧无窗口和 300 帧窗口采集也已通过，新鲜设备时间戳约 30 Hz。
- 接入调查产物：/tmp/xense_collection_preflight_8ylhuuev/result.json（真实采样、调度和压缩）；/tmp/xense_offline_probe_wtibpw0y（运行配置、live/offline.npz）；独立进程重开逐帧/逐字段验收通过，所有采集进程均已结束、设备已释放。
- 交付验收产物：/tmp/xense_e2e_gtfrxfm3（SPACE、90主帧）、/tmp/xense_e2e_arxts_ep（原B键、90主帧）、/tmp/xense_e2e_1717jogr（关闭触觉兼容），均 CLI 正常退出 0；PNG逐像素、力值、因果匹配、时钟/长度已独立重开验证。/tmp/xense_fault_accept_720vtyx4 的三个故障场景均无最终/临时 HDF5。实际硬件未被用于机器人运动，测试只用私有 ROS 域 173。
- 下一步：按原菜单13或原数采命令使用；无需另开监测脚本。接入第二指时在本地 sensors 映射添加真实设备并做双指真机验收。可选现场三台真实相机/真机运动联合试录尚未执行，不是此次模拟主源验收结论。
- 待确认项：无；用户已锁定数据内容、右手右指和缺失整段拒存。本机真实序列号配置在被忽略的 data_collection/tactile.local.yaml，可入库范围仅去敏模板；没有执行 git commit。
- 环境事实：Python /home/dreams/anaconda3/envs/vtla_medibot/bin/python；SDK 2.2.1；设备序列号 OG000977；GPU RTX 5070 Ti Laptop。沙箱内视频/GPU 不可访问，不能据此断言驱动坏了。已有无关 pip check 缺失项见 tools/README.md。
- 工作树已有其他未提交修改，未回退或修改那些功能。
