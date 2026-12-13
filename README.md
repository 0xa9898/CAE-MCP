# CAE-MCP · ANSYS 2023 R1

从 MCP 客户端启动独立的 MAPDL 或 Workbench 批处理任务，保留输入文件、日志与结果。不会接管已打开的窗口。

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
- 当前求解接口覆盖线性静力、约束模态、定温稳态热。瞬态、谐响应、随机振动、屈曲、疲劳、耦合、非线性接触和 CFD 尚未接入。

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
