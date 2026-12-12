# CAE-MCP · ANSYS 2023 R1

从 MCP 客户端启动独立的 MAPDL 或 Workbench 批处理任务，保留输入文件、日志与结果。不会接管已打开的窗口。

## 两种工作流程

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
