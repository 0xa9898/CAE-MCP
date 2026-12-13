# CAE-MCP · ANSYS 2023 R1

从 MCP 客户端启动独立的 MAPDL、Mechanical、Fluent 或 Workbench 批处理任务，保留输入文件、日志与结果。不会接管已打开的窗口。

## 三维 VOF · PP 弯槽周期滴水

`ansys231_vof_tank` 接受本地 NX 10 毫米制单实体 PRT 或 STEP。支持与示例相同的等宽、等厚、水平开口槽型。外底 Z=0，封闭端沿 −Y 直行后经 90° 圆弧转向 +X，末端齐底敞开。程序核对 14 个面、四个圆柱面、槽底面积和实体体积，再沿中心线生成贴体六面体网格。其他拓扑、倒角、旋转姿态、排水孔和喷嘴成滴尚未支持。只在本地任务目录处理输入副本。

依赖与下文 VOF、圆管模块相同。PRT 输入另需 NX 10 与 STEP AP214 转换器。重新连接 MCP 后传入以下参数，使用 `ansys231_job` 查询状态。

```json
{
  "geometry": "D:/models/trough.prt",
  "diameterMm": 3,
  "frequencyHz": 5,
  "heightMm": 50,
  "offsetMm": 3.5,
  "contactAngleDeg": 100,
  "initialDepthMm": 0,
  "cellMm": 0.5,
  "dropCount": 2,
  "tailMs": 24
}
```

- 以封闭端内壁为沿程零点，中心线落点由 `offsetMm` 指定。最低点距内底 `heightMm`，按自由落体换算到离底 3 mm 后，按指定周期在空气中置入球形液滴。速度初始化范围比球半径多半个当地网格。忽略入场前空气阻力。可调静态接触角，未模拟固体变形、热传导、动态接触角或表面老化。
- `timeStepUs` 和 `relaxStepUs` 默认分别为 200、500 μs，控制每滴前 20 ms 和余下时段的步长上限。相应采样间隔 `sampleMs` 和 `intervalMs` 为 2、10 ms。每步最多 `iterations` 次内迭代，默认 35。总时长为首末滴入场时间差加 `tailMs`。时间零点为第一滴入场，见 history.csv 中的 timeMs 和 fromReleaseMs。每次补滴前后分别保留一帧。
- `prepareOnly:true` 只输出 tank.step、tank.msh、grid.npz、settings.json、run.jou 和 plan.json，便于先检查步骤数、磁盘和耗时。在空目录中复制 tank.msh 和 run.jou 后用 Fluent 2023 R1 的 3ddp 双精度模式运行。需要全自动出报告时使用 `prepareOnly:false` 重新提交。最多 40 万单元、5000 帧、1.8 亿条场记录及 20 万步。长任务保持 MCP 服务运行。
- 结果含中文 report.html、三视图 tank.mp4、展开云图、history.csv、residuals.csv、results.json。程序用独立 Fluent 会话逐单元核对终态，并在 Workbench 重新打开 fluent.wbpj。移动时保留 fluent_files。CFD 复算请使用同名的 flow.cas.h5 与 flow.dat.h5。
- `firstEndMs` 和 `firstSideMs` 分别记录畅通端外及其余外壁以外存量达到理论单滴体积 1% 的首个采样时刻。null 只表示采样期间未达阈值。区域库存可能回流，不等于累计排水量。若 `reachedCollectorBoundary` 或 `reachedAirBoundary` 为真，需要扩大计算域。监测全部步末残差、采样时质量漂移和单滴置入偏差，上限分别为 0.001、1% 和 5%。验证工程结论前还要做网格、时间步、接触角和边界敏感性检查。

示例为内宽 7 mm、槽深 1.5 mm 的弯槽，以下脚本包含该尺寸专用的断言。空槽前两滴和预置齐平水位是独立初值问题。预置水位结果不能用于计算真实蓄满时刻。

```powershell
.\.venv-cfd\Scripts\python.exe fluent\test_tank.py
npm run smoke:tank -- "D:/models/trough.prt" empty
npm run smoke:tank -- "D:/models/trough.prt" brim
npm run smoke:tank -- "D:/models/trough.prt" plan
```

plan 准备 65 滴的 13 s 长算例，共 29900 步、780 帧，场文件约 5 GB。将 plan 替换成 long 会实际启动长算例，可能占用数小时。首次运行建议先用短算例确认边界是否足够。

## Fluent 瞬态水滴撞板

`ansys231_vof` 计算一颗水滴在静止空气中从静止下落、垂直撞击水平板和铺展的过程。只需 Fluent 2023 R1 和 Workbench，不依赖 NX。按下文配置 Node.js 和 CFD Python 环境。还需要带 libx264 的 FFmpeg（将 ffmpeg.exe 加入 PATH 或将 `CAE_FFMPEG` 设为其完整路径）和微软雅黑、黑体或宋体。

传入 `{}` 即可运行下列默认工况。调用返回任务 ID，用 `ansys231_job` 轮询。首次加载新工具需要重连 MCP 服务。

```json
{
  "diameterMm": 3,
  "gapMm": 20,
  "cellMm": 0.15,
  "nearWallLayers": 4,
  "contactAngleDeg": 90,
  "gravityMS2": 9.81,
  "surfaceTensionNm": 0.0728,
  "timeStepUs": 100,
  "durationMs": 80,
  "frameEvery": 5,
  "maxIterations": 30,
  "massTolerancePercent": 1
}
```

- `gapMm` 从水滴最低点量到板面。二维轴对称、封闭气室、无滑移壁面、静态接触角。采用空气与水的常温恒物性、层流和一阶瞬态，不求解能量方程。适用于正撞，未考虑接触角滞后、蒸发、偏斜和非轴对称飞溅。
- `cellMm` 控制结构网格间距，靠板的前 `nearWallLayers` 层在高度方向二等分，设为 0 可关闭加密。直径至少跨 12 格，初始间隙至少 2 格，并容纳加密区。时间步以微秒输入，计算时长以毫秒输入，须整除。每 `frameEvery` 步采样，保留首末帧。上限为 10 万单元、1 万步、601 帧、800 万条单元采样记录。Fluent 求解超时为 1 小时。
- 每步核对物理时间和三项步末残差，每帧按轴对称环形体积积分水质量和质心。所有步末残差 ≤ 0.001 且采样帧最大水质量相对漂移未超过限值时 `converged` 为真。这不代表网格或时间步已经独立。定量应用前应加密网格、缩小时间步并考察气室大小和材料润湿性。
- `lastDryMs` 与 `firstContactMs` 给出首次润湿的采样区间，未检测到时均为空。以贴壁首排水相体积分数 ≥ 0.5 的最外格外缘估计润湿半径。默认直径读数间隔 0.3 mm。默认算例在本机测得首次润湿区间 63.5–64.0 ms，最大采样润湿直径约 6.9 mm。此为数值示例，未经实验标定。
- 打开 `report.html` 查看中文报告、气液分布、表压与速度云图及 `drop.mp4`。视频每帧对应一次实际采样，按 24 帧/秒播放。查看 `history.csv` 和 `residuals.csv` 复核数据。程序用新 Fluent 会话读回终态并逐单元核对，随后保存和重开 `fluent.wbpj`。移动时保留 `fluent_files`。单独续算可读取 `flow.cas.h5` 和 `flow.dat.h5`。在空目录中使用 `drop.msh` 和 `run.jou` 可从头计算。

```powershell
.\.venv-cfd\Scripts\python.exe fluent\test_drop.py
npm run smoke:vof -- --quick
npm run smoke:vof
```

第一条进行离线测试。后两条分别通过 MCP 运行 2 ms 短算例和 80 ms 全程算例，均需要许可证。

## Fluent 圆管内流自动化

通过 `ansys231_fluent` 在 ANSYS 2023 R1 中计算三维稳态单相内流。工具从 NX 空心管件中提取流体体积，自动封口、划分带近壁层的六面体网格、设置边界和材料、运行 Fluent，最后保存算例、结果、中文 HTML 报告与可编辑的 Workbench 项目。每次运行使用独立任务目录。

**适用几何**　一个等内径圆管壁实体，两端为平面圆环，内缘均为完整圆边。支持直管或带直段的单个平面圆弧弯头。中心线由截面圆和切向恢复，在扫掠前核对壁面面积与封闭流体体积。暂不支持分叉、变径、拆分圆边、多个弯头或外流场。不要将已封闭的流体实体作为管壁输入。

### 安装与试算

先按下方「安装与调用」配置 Node.js 和 ANSYS。另需 Fluent、Workbench 及相应许可证。输入 STEP 时无需 NX。生成示例或导入 PRT 时需要 NX 10、STEP 转换器和 `UGII_BASE_DIR`。新建会话或重连服务加载工具列表。

在仓库根目录运行以下 PowerShell 命令。下面的依赖版本已在 Windows x64、Python 3.15 上验证。也可以将 `CAE_CFD_PYTHON` 指向已安装相同依赖的 python.exe 绝对路径。

~~~powershell
python -m venv .venv-cfd
.\.venv-cfd\Scripts\python.exe -m pip install --only-binary=:all: -r fluent\requirements.txt
npm test
.\.venv-cfd\Scripts\python.exe fluent\test_flow.py
npm run smoke:fluent
~~~

Node 和 Python 测试不占用求解许可证。最后一条命令通过 MCP 生成 NX 示例、执行水流分析并检查工程关联。传入该示例的 PRT 或 STEP 绝对路径可复算更细网格，例如 `npm run smoke:fluent -- "D:/models/elbow.prt"`。此测试的尺寸断言仅适用于示例管件。其他管件请通过 MCP 提交。

### 参数与单位

调用 `ansys231_fluent` 并传入空对象 `{}` 可在 NX 中生成内径 20 mm、外径 24 mm、弯曲半径 40 mm 的 90° 弯管，入口和出口直段分别为 100、200 mm。默认工况为 1 m/s 液态水，温度 293.15 K，出口表压 0 Pa，采用 SST k-ω 湍流模型。使用 [elbow.json](fluent/elbow.json) 运行细网格，或按下例指定自己的几何。

~~~json
{
  "geometry": "D:/models/elbow.step",
  "inletCenterMm": [0,0,0],
  "fluid": "water-liquid",
  "viscous": "sst",
  "velocityMS": 1,
  "pressurePa": 0,
  "temperatureK": 293.15,
  "mesh": {"axialMm":3,"quarterCells":8,"layers":6,"firstLayerMm":0.06,"growth":1.3},
  "maxIterations": 350,
  "residual": 0.0001,
  "massTolerancePercent": 0.1
}
~~~

- `geometry` 支持本机绝对路径的毫米制 NX 单零件 .prt 或 .step、.stp。只对副本操作。入口端面中心与 `inletCenterMm` 的距离不超过 0.01 mm。另一端为出口。输出网格长度单位为 m。
- `fluid` 可以是 water-liquid 或 air，使用 Fluent 材料库中的恒定物性。`viscous` 可选 sst 或 laminar。速度入口垂直于管口，出口指定表压。温度为入口和出口回流温度，管壁无滑移且绝热，忽略重力。SST 入口与出口回流湍流强度取 5%，湍流黏度比取 10。选工况时自行核对单相、不可压缩及恒物性假设。
- `mesh` 整段可省略。若指定，依次给出轴向目标间距、四分之一圆周单元数（4 至 32 的偶数）、近壁层数、首层厚度和增长率。近壁层总厚度须小于内半径的 38%。单次最多 50 万个单元。
- 通过 `ansys231_job` 轮询提交返回的 `id`。查看 `logs["progress.txt"]` 和结果中的 `converged`。任务完成后仍可能未收敛。所有方程残差必须达到阈值，能量阈值不高于 1e-6，质量不平衡百分比为进出口有符号质量流量之和的绝对值除以入口流量再乘 100。还会检查网格体积和入口质量流量。
- `pressureDropPa` 是入口和出口面积平均静表压之差，包含两段直管及弯头。流线图由 Fluent 三维节点速度插值积分后投影生成。遇回流或出界时截断。计算前请核对几何、网格和物理假设，计算后检查残差、质量守恒、近壁 y⁺ 和网格敏感性。

### 文件和复核

- `pipe.step`、`fluid.step`、`pipe.msh` 分别为原管壁、提取的流体域和网格。自动建模另存 `elbow.prt`。
- Fluent 可通过 Read → Case & Data 打开 `flow.cas.h5` 及同名 `flow.dat.h5`。Workbench 项目 `fluent.wbpj` 的 Setup 引用算例，Solution 将已有结果关联为初始数据。项目会重开核对引用。请保留整个 `fluent_files` 文件夹。更改 CAD 后重新提交生成新项目。
- `report.html` 同目录保留四张 PNG、`results.json`、`settings.json`、`residuals.csv` 及 `field.csv`。后两者为残差历史和 Fluent 节点场。任务目录还包含 Fluent 的 .trn 日志和实际运行的 `run.jou`。
- 本机示例实测默认网格 50,752 单元，静压差约 350.28 Pa。细网格 120,120 单元，静压差约 347.25 Pa。压差相对细网格变化约 0.87%。两档结果用于复现与数值敏感性比较，不能替代实验验证。

## 可编辑的 Mechanical 求解项目

新建 MCP 会话或重连 `ansys231` 服务后，确认能发现下面三个工具。它们使用项目随附的固定日志和 JSON 参数，无需开放自定义脚本。每次计算都会创建独立目录，原 STEP 和上一版项目保持不变。

| 工具 | 使用方法 |
|---|---|
| `ansys231_geometry` | 提交 `geometry` 指向本机 STEP 绝对路径。在不求解的情况下读取实体、面、边、类型、几何中心和包围盒。MCP 返回首个实体前 40 个面和边的预览，完整清单见 `geometry.json` |
| `ansys231_mechanical` | 提交 `geometry`、`setup` 和 `mesh`，可附 `material`、`contacts`。创建并求解静力、约束模态或稳态热项目 |
| `ansys231_repeat` | 传入之前成功求解的任务 `id`，按需整段替换 `geometry`、`setup`、`mesh`、`material`、`contacts`，重新创建独立项目。读取原任务的输入参数，不包含在 Mechanical 中手工追加的修改 |

用 `ansys231_job` 轮询任务 ID，进度见 `logs["progress.txt"]`。保留整个目录，打开 `analysis.wbpj` 并双击 Model 可修改 Mechanical 模型树。工程的 STEP 副本位于 `analysis_files/user_files`。在浏览器打开 `report.html` 可查看中文报告和最终网格的 PNG 云图。可从 `study.json`、`geometry.json`、`scopes.json` 和 `results.json` 核对输入、几何、实际选择的实体编号和各档原始结果。求解器的详细日志路径在 `result.solverLog`。

### 四孔安装板静力分析

把 [plate-study.json](plate-study.json) 的路径换成对应的 STEP，完整传给 `ansys231_mechanical`。示例使用 200 × 100 × 15 mm 安装板，原点为板的左下底角，左侧 X 最小平面全固定。顶面中心 (100, 50, 15) mm 施加 −Z 方向 1000 N 可变形远程力，影响半径 5 mm。按 6、4、3、2.5 mm 依次划分全局网格。返回最大总变形、最大等效应力和固定端反力。每个力的 `forceN` 为全局 XYZ 分量，省略 `remote` 时施加选定几何上的总力。仅支持一个固定支撑对象，可一次选择多个面。

### 约束模态与稳态热

下例为两个独立的完整请求，几何沿用同一安装板。模态示例在左下孔壁加密。约束模态可提取 1 至 30 阶频率，最多输出前三阶振型图。热分析示例采用假设的各向同性材料与恒温边界，返回温度范围和最大总热流密度。

~~~json
{
  "geometry":"D:/connect CAD/MountingPlate/MountingPlate.stp",
  "setup":{"type":"modal","fixed":{"by":"side","side":"Xmin"},"modes":4},
  "mesh":{"sizesMm":[5],"local":[
    {"scope":{"by":"center","surface":"cylinder","centerMm":[15,15,7.5]},"sizeMm":2.5}
  ]}
}
~~~

~~~json
{
  "geometry":"D:/connect CAD/MountingPlate/MountingPlate.stp",
  "setup":{"type":"thermal","temperatures":[
    {"scope":{"by":"side","side":"Xmin"},"celsius":20},
    {"scope":{"by":"side","side":"Xmax"},"celsius":100}
  ]},
  "material":{"youngMPa":70000,"poisson":0.33,"densityKgM3":2700,"conductivityWmK":155},
  "mesh":{"sizesMm":[5]}
}
~~~

### 选取、材料和复算规则

- 输入为三维实体。长度单位 mm、力 N、应力 MPa、频率 Hz、温度 °C、热流密度 W/mm²。默认沿用 Workbench 分配的材料，名称见 `result.bodies`。自定义材料对所有实体统一赋值，热分析还需导热系数 W/(m·K)。
- `by=side` 匹配模型全局包围盒的某个极值平面，支持 Xmin、Xmax、Ymin、Ymax、Zmin、Zmax。`by=center` 按面心匹配，`surface` 为 plane、cylinder 或 any，默认容差 0.01 mm。两种方法都要求唯一匹配。显式编号格式为 `{"by":"faces","ids":[33]}` 或 `{"by":"edges","ids":[12,13]}`。从几何清单取编号，圆柱面可能对应孔壁或外壁，请核对位置和范围。
- 多实体需提供明确的绑定接触对，例如 `"contacts":[{"type":"bonded","source":{"by":"faces","ids":[11]},"target":{"by":"faces","ids":[27]}}]`。使用实际面编号。检查各实体之间的连接和接触状态，当前只处理绑定接触。
- NX 修改尺寸导出新的 STEP 后，可以调用 `ansys231_repeat` 更换几何。几何变化时，含面或边编号的参数段须重填，含远程力的 `setup` 须重填并核对作用点。侧面和面心会在新几何上重新匹配。不要假设旧编号在新几何中仍有效。
- `mesh.sizesMm` 允许 1 至 4 个严格递减的尺寸，局部尺寸在各档保持不变。每档网格生成后检查单元数量，超过 50 万停止求解。项目树保留最后一档，前面各档数值存入 JSON。静力总反力与外力的残差超过总载荷幅值之和的 0.5% 时任务失败。
- `mesh.tolerancePercent` 默认 5。最后两档单元数必须增加，且所有比较量的变化率都在容差内，才会返回 `lastPairWithinTolerance=true`。单档返回 null。该检查反映网格敏感性，不能证明局部应力、接触或振型已经收敛。按频率次序比较模态，未做振型跟踪。材料、约束、载荷作用区和网格质量需另行复核。
- 当前 Mechanical 接口覆盖线性静力、约束模态、定温稳态热。瞬态、谐响应、随机振动、屈曲、疲劳、耦合和非线性接触尚未接入。稳态圆管内流请使用上方 Fluent 接口。

### 实机回归

`npm run smoke:mechanical -- "D:/connect CAD/MountingPlate/MountingPlate.stp"` 依次运行三类求解。还可在路径后指定 static、modal 或 thermal 单独验证。双实体测试使用 X 方向串联的两个 40 × 20 × 10 mm 长方体，整体从原点延伸至 X=80 mm，在 X=40 mm 处贴合。运行 `node contact-check.mjs "D:/models/pair.stp"` 验证几何查询、绑定接触与端面总力。

## 其他工作流程

**计算矩形直杆**　可以说「用 MAPDL 计算 100 × 10 × 10 mm 的直杆，一端固定，另一端轴向拉力 1000 N，弹性模量 200000 MPa，泊松比 0，核对平均轴向位移。」

`ansys231_bar` 的示例参数如下。

~~~json
{"length":100,"width":10,"height":10,"force":1000,"young":200000,"poisson":0,"direction":"X","mesh":2.5}
~~~

直杆沿 X 轴，宽度沿 Y，高度沿 Z。采用 SOLID185、线弹性静力分析、X=0 全固定。X 方向力换算为均布端面压力，Y 或 Z 方向力平分到末端节点。力可带正负号，单位为 N。长度及网格尺寸为 mm，弹性模量为 MPa。默认方向 Z、模量 210000、泊松比 0.3、网格尺寸为较小截面边长的四分之一。预估上限为 15 万单元，采用两核 SMP。

结果包含载荷方向的末端节点平均位移、单元数、末端节点数及 .rst 路径。此算例用于验证流程。用于实际分析前应核对模型假设、约束、单位与网格收敛。

**从 STEP 新建 Workbench 项目**　将 [CAD-MCP](https://github.com/0xa9898/CAD-MCP) 的 STEP 绝对路径传给 `ansys231_project` 的 `geometry`。可选 `analysis` 为 `Static Structural`（默认）、`Modal` 或 `Steady-State Thermal`。服务复制几何、关联 Geometry 单元并保存项目。请保留整个目录，包括 .wbpj、analysis_files 和 geometry.stp。该工具不自动划分网格、施加载荷或求解，直杆工具独立建模。

如需使用已有脚本，设置 `ANSYS_TRUSTED_SCRIPTS` 后开放 `ansys231_script`。参数 `name` 为目录内 .dat 或 .wbjn 文件名，主文件名只用英文字母、数字、下划线或短横线。

## 安装与调用

在 Windows 上安装 Node.js 22.12 或更高版本及已授权的 ANSYS 2023 R1。先从能正常启动该软件的 PowerShell 进入项目目录，再运行以下命令。服务使用标准输入输出，不监听网络端口。

~~~powershell
npm ci --ignore-scripts
npm test
$node = (Get-Command node.exe).Source
$entry = (Resolve-Path .\server.js).Path
codex mcp add ansys231 --env "AWP_ROOT231=$env:AWP_ROOT231" --env "ANSYS231_DIR=$env:ANSYS231_DIR" -- $node $entry
codex mcp get ansys231
~~~

在新会话中调用 `ansys231_info` 确认程序路径。其他 MCP 客户端将 command 设为 node.exe 的绝对路径，args 设为仅包含 server.js 绝对路径的数组，传入相同的安装环境变量。各程序的许可证由本机管理。卸载注册用 `codex mcp remove ansys231`。

## 任务与文件

- 提交后使用 `ansys231_job` 查询返回的 `id`。建议间隔数秒轮询，直到状态为 `completed` 或 `failed`。成功时查看 `result` 和 `dir`，失败时检查目录中的日志。程序是否存在由 info 检查，许可证在运行时验证。
- 每个服务进程同时执行一个任务。保持客户端连接至任务结束。异常中断可能留下 `unknown` 状态或独立运行的子进程，重试前检查原任务。没有自动超时或清理机制。
- 默认输出到项目内的 `jobs/<UUID>/`，可通过 `MCP_JOB_DIR` 指定单独的本地绝对路径。推荐短路径。任务目录已加入 .gitignore，请按需备份或清理。客户端可收到路径、结果和部分日志，避免在敏感项目中暴露这些信息。
- 仅处理来源可信的本地文件。默认关闭自定义脚本。启用后脚本具有当前用户权限，任务目录不提供安全隔离。只使用经过审查、不可由不可信用户写入的独立目录。脚本可从环境变量 `MCP_RUN_DIR` 获取当前任务目录。脚本任务只检查进程退出码，仍需核实输出。


## 验证

`npm test` 用真实 MCP 客户端检查握手、工具发现与输入校验，无需许可证。`npm run smoke` 启动求解器，用上面的轴向算例验证 FL/(EA) = 0.005 mm，允许相对误差 0.01%。运行 `npm run smoke -- "D:\models\part.stp"` 还会测试 Workbench 静力项目创建。许可证环境变量如未自动继承，可在 MCP 客户端的 env 中配置。
