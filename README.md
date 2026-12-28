# FD-RUA 科研进度看板

这是 GitHub Pages 的公开站点源码。页面展示任务名称、负责人、状态、回合计数，以及 GitHub 账号、PR 和评审活动。GitHub 私有项目链接仍按原仓库权限访问。原始回合轨迹、模型输出、PR 正文、评审内容和凭证留在原数据源。

## 本机预览

在站点仓库根目录运行 `python -m http.server 8000`，打开 `http://localhost:8000`。页面每分钟重新读取 `data/status.json`。本机数据距最后记录超过 75 分钟时，正在采集的状态显示为「等待本机更新」。

## Dot 接入

在 Windows 上用已登录 GitHub 的账号运行。采集器使用 Git Credential Manager，或者从进程环境读取 `FD_RUA_GITHUB_TOKEN`。读取私有项目需要 Contents 和 Pull requests 读取权限。当前 GitHub 活动覆盖最近更新的 30 个 PR、其中前 12 个 PR 的评审以及主分支近期提交。看板任务状态来自项目 main 分支。T14/T15 在合并验收前叠加本机采集状态。

从站点仓库根目录运行以下命令。将路径替换为本机实际目录。

~~~powershell
./scripts/publish.ps1 -RunRoot '\\wsl.localhost\Ubuntu-24.04\home\administrator\fd-rua-t14-run\paper-01\experiments\runs\formal' -Allocation 'C:\Users\Administrator\Desktop\科研\ros+rua\paper-01\experiments\protocols\t13-v1\allocation.csv'
~~~

本机定时任务每小时调用一次。每次运行会读取最新实验批次和 GitHub 记录，只提交公开快照，再由 Pages 工作流部署。同步失败时保留上次发布内容。发布账号需要站点仓库写入权限。若 Dot 仅负责采集，可直接调用 `python scripts/sync.py --run-root <目录> --allocation <文件>`，再由独立发布流程提交 `data/status.json`。

## 数据格式

`data/status.json` 使用版本 1。顶层包括采集时间 `updated`、任务 `tasks`、本机批次 `local` 和协作活动 `github`。回合进度按冻结排期前缀聚合，包含失败。较早的批次按独立记录展示。任务栏的计划详情来自 `data/follow-up.json`，动态状态由项目看板快照覆盖。实验结果与判分仍以私有项目中的验收材料为准。
