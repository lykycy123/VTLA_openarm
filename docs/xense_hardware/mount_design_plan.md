# OpenArm V10 / WS 触觉传感器安装件设计调查与实施计划

> **已作废**：用户澄清要滑块直连WS，拆掉原夹指，不是原夹指抱箍。本文仅存档，不代表当前方案。有效需求与下一步见 `slider_adapter_plan.md`，旧数字PASS不证明新接口适配。

## 当前状态

用户已确认A方案：保留原夹指、分体抱箍＋传感器座，按同一夹爪双指各一颗WS设计。已生成左右四个主体零件及两块公差试片的STL/STEP，数字试装首轮通过；正在补充独立VTK重读和最终预览。交付等级锁定为尺寸试装原型，不声称实物适配或承载通过。

## 输入与实测几何

- URDF 入口：`openarm_ws/src/arm/openarm_description/urdf/robot/v10.urdf.xacro`。
- 夹爪定义：`openarm_ws/src/arm/openarm_description/urdf/ee/openarm_hand.xacro`。
- 夹指真实 visual 源：`openarm_ws/src/arm/openarm_description/meshes/ee/openarm_hand/visual/finger.dae`。不要用旁边的 `visual/finger.stl` 代替：URDF 不引用它，而且几何不同。
- 夹指 visual mesh 的坐标需结合 `config/hand/openarm_hand/kinematics_link.yaml` 的偏移；右指还需施加 Y 镜像。不要把 CAD 源文件全局坐标直接作为关节局部坐标。
- 两滑动关节的单指行程均为 0–44 mm；左右关节安装原点为 Y=±6 mm、Z=15 mm。这不是触觉面实际开口，实际开口必须经完整变换和装配计算。
- STEP 长度单位明确为 mm，OpenCascade 读取为两个实体：主体及小片。主体总体包络 X=−6.5000001…46.3000125、Y=−0.0001261…22.0147019、Z=−13.5000348…13.5000349 mm，即约 **52.800 × 22.015 × 27.000 mm**。
- 主体可识别两组共轴圆柱孔面：半径 1.6 mm，轴向为 STEP −Y；轴线位于 X=−3.25 mm，Z=+5.0012465 / −4.9987535 mm，中心距 **10.000 mm**，对应孔壁 Y=0.2…2.0 mm。只能据此认定几何上存在两个 Ø3.2 孔，不能据此认定螺纹、允许紧固扭矩、螺钉长度或产品额定安装承载。
- STEP +Y 一侧有平面和小片结构，不能仅凭形状把所有 +Y 表面都认定为有效感知胶面；胶面边界、出线方向及线缆弯曲空间需确认。
- 现有夹指 DAE 与 collision STL 不相同，且原始 visual 网格不是封闭 CAD 实体。只能用于真实外形参考和保守检查，不能用 collision 近似体反推精密安装接口。

## 方案与待定决策

| 方案 | 改动与优点 | 代价 / 前提 |
| --- | --- | --- |
| A 保留原指，分体抱箍 + 传感器安装座 | 可逆、不依赖未确认的原指螺纹，推荐首版 | 增厚、侵占开口；抱箍接触截面和防滑必须检查 |
| B 拆下原指尖，替换式传感器指尖 | 更紧凑、减少悬臂与开口损失 | 需要确认可拆界面、孔距/螺纹与原件结构；不能从简化网格猜测 |
| C 胶贴或绑带式试装 | 快速检查位置与走线 | 不适合作为可靠承载或力控标定安装接口，不推荐正式使用 |

已选择A。使用 `mount_parameters.json` 锁定截面、间隙、安装位置和孔阵列，`build_mount.py`负责生成，`verify_mount.py`独立重读生成物，`render_mount.py`从导出模型渲染。保留参数化建模以便之后按已确认接口改为 B，不交付多套互相矛盾的结构。

## 实施与验收顺序

1. 锁定结构方案、安装目标和必要的实物接口信息。未知参数明确标为待核实，不伪造制造公差。
2. 在数据文件中锁定参数、坐标变换及打印间隙，以 CadQuery 参数化生成装配件；尽量仅夹持刚性壳体，不遮挡感知面、不挤压线缆。
3. 导出独立零件 STL（mm）与 STEP，并生成由真实几何投影的 PNG 尺寸图、装配图、爆炸图和 BOM；不使用生成式图片作为尺寸证据。不输出未经打印机配置的 G-code。
4. 逐件独立重读导出的 STL 与 STEP，核对返回码、实体有效性、正体积、封闭性、连通性、尺寸及 STL/STEP 包络一致性。
5. 对左右每指分别做安装与传感器干涉检查，检查两个极限和运动过程；明确哪些检查受原 mesh 近似和未建模线缆限制。保留机器可读验收 JSON。
6. 提供打印朝向、公差试片、紧固件装配顺序，以及新接触面下的开口限制/TCP/碰撞模型调整要求。未经许可不改现有机器人运动配置。
7. 同步说明、README、CHANGELOG；记录未完成的实物试装和带载测试，不将数字装配通过称为真机安全通过。

## 环境与交接

- 隔离 CAD 环境：`/tmp/openarm-xense-cad-venv`，CadQuery 2.6.1、cadquery-ocp 7.8.1.1.post1、trimesh 4.12.2、matplotlib 3.10.8。未修改机器人 conda 环境。
- 临时几何调查图：`/tmp/ws_inspect.png`、`/tmp/openarm_finger_inspect.png`，仅调查图，非交付装配预览。
- 可复现输入几何图：`design_input_preview.png`；参数报告：`input_geometry_report.json`；从仓库根目录执行 `MPLCONFIGDIR=/tmp/mpl-cad /tmp/openarm-xense-cad-venv/bin/python docs/xense_hardware/render_mount_inputs.py` 重新生成。尺寸用不依赖三角化的 BRep 精确包络提取，避免显示网格改变测量结果。这是输入参考，不是结构件效果图。
- 工作树已有多项无关未提交修改，未回退、提交或修改这些功能。
- 下一步：完成最终数字验收并查看预览，交付原型包。后续必须实物试片/试装、确认厂家允许的传感器固定方式和走线；没有实体设备安装条件，不声称打印或带载已经通过。
