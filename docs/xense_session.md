# 千觉监测工作交接

## 当前调整：不再保存深度图（2026-10-20）

- 用户要求数采不保存深度；已移除HDF5 depth写入及保存前深度解码校验，schema1.6/pipeline1.8。两指仍保存PNG、六维力、valid及时间元数据；实时深度显示和缓存保留，不改力保护/B保存/摇杆丢弃，不修改旧文件。
- 验证：提取实际EpisodeBuffer保存方法写入临时HDF5并关闭重开，逐指验证无depth、图像字节/六维力一致、缺失行valid=false及NaN/sample_id=-1；样本不带任何depth字段仍通过保存校验。语法与diff检查通过，临时测试文件自动清理。未连接SDK、未操作机器人、未重启现场。
- 保存线程与菜单0退出协调缺陷仍待单独修复；移除深度落盘不等于已解决退出打断保存。当前力反馈目标按用户要求暂停。

## 当前调整：触觉录制沿用主流程（2026-10-19）

- 用户授权录制不再套力保护100ms门。select/append/落盘审计统一为最近available≤主帧，年龄可超100ms并复用，保留age/sample_id/is_new；连续1秒无新完整样本或SDK错误才缺失，stream_timeout_s=1.0。窗口100ms以上黄字DELAYED(sample retained)，真正断流/无样本/错误红字MISSING。力缓存100ms/200ms恢复/5N及夹爪节点不改。
- pipeline1.7/schema1.5，新增stream_timeout_s元数据；旧episode不修改。新规则无需重启遥操作，只需正常重启采集器，现场未自动重启/未发送运动。
- 已验：250ms旧完整样本允许select，独立力仍拒绝，>1秒无新available和SDK错误均拒绝；实际B处理保存健康/混合/全缺失episode、右摇杆无文件，独立进程重开逐帧图像/深度/力及主时间轴通过。测试有效样本received/available人为减200ms证明不是仅改窗口。产物datasets/.recording_policy_acceptance（非真实示教）；150ms黄字和停流红字渲染断言通过，截图delayed_preview.png。当前用户正在遥操，未争用SDK/打开第二窗口。
- 环境阻塞事实：/根分区100%满导致普通sandbox无法启动，诊断/编辑经批准提权；/home仍有空间，测试产物仅写datasets/.recording_policy_acceptance，未删任何文件。

## 当前修复：夹持后抽搐（2026-10-19）

- 用户退出程序后授权最小方案①。根因从实际615324夹爪日志和144128触觉日志确认：完整编码样本跨100ms导致反复ready=0/恢复，不是5N降回阈值解除锁定。
- 已改：每指合法SDK新帧先复制ForceSample(六维力/received)，再编码图像深度；反馈用select_force_optional，保持100ms门，重复帧不刷新。主帧/窗口/HDF5仍使用完整样本。接收端guard_recovery_s=.2，坏帧/消息超时重置稳定计时，恢复期超5N仍立即锁存，松扳机允许张开。先失败测试发现已全开时松扳机不能清锁，补全开命令判定。1秒闭合、左手、退出和B/摇杆不改。
- 验收返回0：编码阻塞力先可用/过期拒绝；实际ROS控制器＋假硬件好坏交替保持/200ms恢复/等待期超力锁存/张开复位，产物 `/tmp/force_guard_controller_1igfbrpz`。真实双指深度＋窗口约900次各指采样，`/tmp/force_guard_live_xmuy3z5r`稳定阶段1403反馈无力缺失，逐指力年龄P95约52ms，最大82/84ms；完整样本24次缺失事件不再等同力缺失。两指SDK释放完成，无真机运动。保存/丢弃及独立重开、延迟目标/超时恢复/语法/diff通过。完整说明 `docs/xense_force_cache_plan.md`。
- 下一步：用户正常重启遥操作与采集器，两端加载新代码。现场夹持平稳性未测试，不宣称所有抖动根治；reader仍串行编码/读取，若极端负载持续超过100ms需继续调查，不能先放宽安全阈值。未自动重启现场，不修改用户设备或运动真机器人。

## 当前新增：双指深度采集与实时窗口（2026-10-19）

- 用户要求原图＋六维力之外新增深度保存和数采实时显示。已实现同次SDK读取Depth/Rectify/ForceResultant＋原时间戳；sample深度原dtype无损zlib缓存，schema1.5/pipeline1.6每指新增depth[N,H,W]（mm，gzip+shuffle、逐帧写入）。缺失NaN、valid=false；整段该指全缺失无尺寸依据时(N,0,0)/all_missing=true。保持B保存/右摇杆丢弃/ESC与5N逻辑，不改旧episode119。
- 窗口逐指原图＋深度并排，默认depth_range_mm=[0,0.3]，固定色标/色条和min/max；设置只影响显示，负值及范围外原始深度照存。主帧匹配与sample_id/is_new不变。内存/磁盘增加，真实持续采样约19Hz（30Hz为上限），额外编码耗时不能冒称30Hz已达成。
- 验收PASS且返回0：真实双指＋窗口＋隔离ROS主流，产物 `/tmp/xense_dual_fault_qpnobvl7`，101主帧右指101有效、左指故意停止后35有效/66缺失；独立重开逐有效帧深度hash一致/缺失NaN，B保存、右摇杆不落盘、ESC/释放和重开设备均通过。约47秒持续双指采样901/906次、反馈ready1385帧，产物 `/tmp/force_guard_live_e371gwy9`。固定色标逐像素检查、健康/混合/全缺失保存回归、超时恢复、力计算/配置与语法/diff均通过。详细证据见 `docs/xense_depth_plan.md`。
- 下一步：正常重启采集器生效，沿用菜单13/原命令。不自动重启现场遥操作、不驱动真机器人；旧HDF5不含深度，需新采episode才能查看数值。新增depth可被旧浏览器忽略，本次未扩展离线浏览器的深度显示。

## 当前调整：闭合2秒改1秒（2026-10-19）

- 用户要求全行程闭合由约2秒改为约1秒；仅将gripper_cmd_node默认closing_speed_m_s从0.022改为0.044，左右均生效。张开、5N锁存/保持位置、采集/退出流程不改。
- 隔离ROS Action服务外部实收目标验收返回0：左右各10步，分别1.0236/1.0243秒；张开仍直接到最终目标，issued与实收目标一致，产物 `/tmp/gripper_closing_blackbox.json`。实际ros2_control＋假硬件限力回归返回0，超限/缺失/超时保持、松扳机张开及恢复闭合通过，产物 `/tmp/force_guard_controller_81v9jbq0`。py_compile/diff检查通过，未驱动真机器人。
- 需正常重启遥操作夹爪节点加载默认值，不自动重启现场。较快闭合可能增加接触力超调，不能声称物理峰值≤5N。用户另报按0退出抖动，已核对历史但尚未定位，待区分机械臂/夹爪及回home/关驱动阶段，不擅改退出运动策略。

## 当前修复：右扳机不能闭合（2026-10-19）

- 根因已从真实日志确认：right_finger约30秒时一次间隔超过100ms，reader抛异常永久退出；后续右夹爪持续收到ready=0，保持全开。不是超5N自动张开，也不是左/右扳机映射问题。
- 最小修改仅reader对新鲜度处理：间隔超限/重复时间戳不终止线程，select仍拒绝旧数据，恢复新鲜帧后可解除缺失限制；超5N锁存及松扳机张开不变。真实SDK异常/非法数据依旧报错，不做盲目重连。
- 先失败后通过：`/tmp/check_tactile_gap_recovery.py`注入220ms读取延迟及冻结时间戳，原代码FAIL，修复后PASS；断流时拒绝旧帧，恢复后外部JSONL采样继续、线程存活、release完成，产物 `/tmp/tactile_gap_recovery_9cbwb9ic`。
- 验收完成：实际ROS控制器＋假硬件缺失保持/恢复闭合/超5N保持/松扳机张开/左侧不变回归返回0，产物 `/tmp/force_guard_controller_umbejy4l`。真实双指连续约31秒采样924/903帧（脚本退出前统计922/900），独立ROS订阅者938帧ready、退出停用消息均通过；逐指无error、释放两只设备，产物 `/tmp/force_guard_live_neqdhpjm/result.json`。此次真实采样未出现超过100ms间隔，恢复边界证据来自延迟注入测试，不冒称真实掉线已复现。
- 下一步：用户正常退出并重启采集器加载修复，旧进程已死亡reader不会原地复活；若仍出现持续缺失按具体错误调查硬件/SDK。现场进程未自动重启，未驱动真机器人，右扳机真实运动效果未验证。5N保护不关闭，不放宽100ms新鲜度，不改左手/episode策略。

## 当前结构件设计：滑块直连WS（安装接口待确认）

- 已读取本仓库 URDF/Xacro、实际夹指 DAE 与用户提供的 `docs/xense_hardware/WS传感器模型.stp`；主体约52.800×22.015×27.000 mm，端部两孔几何为Ø3.2、中心距10.000 mm，不据此推定螺纹或紧固扭矩。
- 关键事实：URDF引用 `visual/finger.dae`，不能用旁边形状不同的 `visual/finger.stl`；collision STL也不等于精密接口。未擅自修改机器人或夹爪配置、未运动硬件。
- 用户明确纠正：拆掉原夹指，保留末端滑块，让WS直接作为夹指，设计滑块—WS转接件。此前抱箍是错误结构边界，不是当前交付。
- 旧产物已移至 `docs/xense_hardware/superseded_clamp_A1_DO_NOT_PRINT/`，三个旧生成/验收/渲染入口已禁用，README/CHANGELOG已纠正。旧数字PASS、q≥21mm和开口公式全部撤销，不适用于新方案；机器人控制配置从未改动。
- 从DAE第一个geometry分离滑块主体和紧固件：XY包络约20×30mm，四处紧固特征约15×10mm，主体顶平面局部Z≈4.4995mm。网格不能确认该面是否为拆指后可用安装面、螺纹或允许牙深。图 `slider_interface_investigation.png`；有效计划 `slider_adapter_plan.md`。
- 下一步需滑块安装面实物近照/尺寸及螺纹牙深，或准确型号/厂家CAD，才能锁定直接转接件孔型。不猜孔型发布可装配件。CAD隔离环境仍为 `/tmp/openarm-xense-cad-venv`；未安装实体、未驱动机器人。

## 当前目标：右夹爪5N停止闭合（2026-10-18，单位已确认/配置启用）

- 最新状态：用户确认力单位为N，配置已启用 `force_guard.enabled=true`、`force_unit=N`、`limit_n=5.0`。用户明确超限后应保持当前夹取位置，不自动张开；现有代码即此逻辑，只有操作者发出张开命令才复位。下方关闭/单位阻塞描述为历史调查记录，不代表当前配置。尚未擅自重启现场遥操作或驱动真夹爪，真实带载尚未验收。
- 本次回归：实际ROS GripperActionController＋GenericSystem再次通过，超5N保持0.033m、缺失保持0.0286m、超时保持0.0242m；力下降不释放锁存，操作者张开才复位，左侧不变。进程返回0，产物 `/tmp/force_guard_controller_54zrxouf`。配置/力计算校验通过，当前已配置启用5N。
- 真实双指无运动链路PASS：采集器加载当前启用配置，两指各10/16个独立采样，独立ROS订阅者收到10帧ready反馈和退出停用消息，脚本返回0。产物 `/tmp/force_guard_live_2euxo5lq/result.json`，日志 `/tmp/check_force_guard_live_units.log`。启动期间一指尚未ready曾告警，随后两指均就绪；未启动真机器人控制器，不能当作真机5N接触验证。下一步：操作者在安全状态下正常重启遥操作/采集器，现场监督带载验证；不要自动重启或无人试夹。

### 此前调查记录（单位确认前）

- 用户要求：数采时右手夹持力>5N停止闭合，其他不变，最小修改。已完成软件链路，尚未达成已启用真机5N保护；第三次阻塞核对后目标标记blocked，不能标complete。
- 根因调查：只停发新目标不会停止控制器中已有闭合目标。本机Humble GripperActionController取消回调会读取实际位置并保持，新的位置目标可取代旧目标。实际实现取消旧动作＋首次实测关节位置锁定保持；无新鲜位置时取消活动动作、不发继续闭合。ForceResultant前三力后三力矩已从官方example_local.py核实，但官方README/API/Studio说明和手册均未说明牛顿单位，不能猜N。
- 实现：data_collection/tactile.py配置校验和纯力计算；data_collection.py复用缓存30Hz发 `/gripper/right/tactile_guard`，协议[enabled,ready,max_force_N,limit_N]，退出发停用。gripper_cmd_node订阅该输入和原joint_states，仅右侧增加超力锁存、固定保持/张开复位、250ms看门狗。缺失只告警/可保存政策不变，但启用反馈后缺失暂缓闭合。左侧/2秒渐闭/数据格式和原B/摇杆/ESC不变。
- 当前配置：tactile.force_guard.enabled=false、force_unit=UNVERIFIED、limit_n=5.0。仅确认本设备前三力单位确为N后才允许改force_unit=N并启用；若单位不同，需要明确换算，不能盲设N。尚未重启/驱动现场遥操作或真夹爪。
- 已验证：/tmp/check_force_guard_payload.py力/力矩分离、逐指max不求和、=5与>5、缺失、未确认单位拒启用；/tmp/check_force_guard_publisher.py真实ROS订阅核对采集器timer的边界输出和退出停用，产物/tmp/force_guard_publisher_umq74qhk。
- 外部终态：/tmp/check_force_guard_controller.py在独立ROS域176启动实际ros2_control GripperActionController＋mock_components/GenericSystem，真实关节位置超限后固定，力下降不松锁、张开复位、缺失/超时停闭合且允许张开，左侧继续到底；实际保持动作返回accepted=true。产物/tmp/force_guard_controller_38wwe558/result.json（超限保持0.033m，缺失0.0286m，超时0.0242m）。这是模拟硬件终态，不是真实接触力验证。
- 原闭合回归：/tmp/check_gripper_closing.py左右均20步约2.04秒、张开约95ms、issued与实际发出目标一致。缺失episode保存/摇杆丢弃文件回归与py_compile/diff检查通过。
- 第二目标回合进展：先写/tmp/check_force_guard_delayed_response.py复现迟到旧目标未取消（FAIL），再补右侧目标应答中的新旧张开意图核对；无新鲜关节状态时不反复取消安全张开目标。独立ROS域178的/tmp/check_force_guard_delayed_ros.py实际ActionServer收到迟到旧目标的取消，最新目标仍为张开；产物/tmp/force_guard_delayed_ros_ro7829zj，进程退出0（测试服务器在客户端退出时有清理告警，不是真机测试）。最终真实控制器＋假硬件重跑通过：/tmp/force_guard_controller_vhboosxn/result.json，保持/缺失/超时位置分别0.033/0.0286/0.0242m，保持目标accepted=true、左侧不变。
- 采集器新增反馈topic无订阅者时的明确告警，提示保护未生效/需加载新版夹爪节点，避免仅代码改好但旧进程仍在运行的静默失效。语法/diff检查通过，部署配置仍关闭。
- 阻塞（第三次核对，2026-10-18）：此前连续目标回合的单位阻塞仍未解除；本次再次核对配置仍为关闭/UNVERIFIED，控制器假硬件及迟到目标取消的外部验收产物存在，diff检查通过。尚无厂商/标定说明确认两只ForceResultant前三力单位为N或提供换算。不能将测试注入的5.01当作真设备牛顿校准，也不能擅自驱动夹爪接触验证。无新的安全可执行步骤，目标标记blocked，等待单位/换算依据；不是功能完成。解除后启用配置，进行真实双指到反馈topic的隔离检查，并在用户可监督安全条件下验实际夹持。实施计划docs/xense_force_guard_plan.md，用户指南同步。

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
