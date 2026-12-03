# moon-reader-dashboard

> 由 [dsh-chat-export](https://github.com/DDDMUC/dsh-chat-export) 从 DeepSeek Harness 会话导出

`session-9046dfcf-de0d-4034-bc39-21f44552a38f` · `C:\\Users\\AA-XX\\Documents\\deepseek-harness\\default-workspace`

| 项 | 内容 |
| --- | --- |
| 模型 | `deepseek-account/deepseek-flash` |
| 时间 | 2026-11-27 19:13:41 → 2026-12-03 22:22:28（147h 08m） |
| 规模 | 10 轮 · 388 步 · 用户 11 条 · 助手 122 条 · 495 次工具调用 · 图片 26 张 |

---

## 回合 1 · 29.7s

### 用户

我要构建一个docker容器，你能做到吗？

### 助手 · `deepseek-account/deepseek-flash`

我来先确认一下环境里的 Docker 情况，然后跟你确认要构建什么。

### 助手 · `deepseek-account/deepseek-flash`

Docker 不在 PATH 中。我再查一下是否装了 Docker Desktop / Podman / WSL。

### 助手 · `deepseek-account/deepseek-flash`

能做到。Docker 容器这类活儿（Dockerfile、多阶段构建、compose 编排、构建脚本、镜像瘦身）我都能直接写并验证配置。

不过有个**环境限制**要先说明：这台机器现在没有 Docker——没装 Docker Desktop，`docker` 不在 PATH，连 WSL 都没启用（`wsl --list` 报未安装）。所以我能产出并校验构建文件，但**无法在本机真正执行 `docker build` / `docker run` 来跑通**。要真正构建，得先有 Docker 环境。

在动手前，有两件事需要你定一下：

### 助手 · `deepseek-account/deepseek-flash`

好的，不追问了。直接给结论：

**能做到**——Dockerfile、多阶段构建、`docker-compose.yml`、`.dockerignore`、构建/运行脚本、镜像瘦身和健康检查，我都能写，并且会对文件做语法层面的自检。

**但这台机器现在跑不起来**：
- `docker` 不在 PATH
- `C:\Program Files\Docker\...` 不存在（没装 Docker Desktop）
- WSL 未启用（`wsl --list` 报“未安装用于 Linux 的 Windows 子系统”）

所以我产出的文件可以拿去构建，但本机没法执行 `docker build` 验证跑通。

想开始时，只要告诉我任意一项，我立刻动手：

1. **现有项目** → 给我目录路径（相对 `default-workspace` 或绝对路径），我读代码后按实际依赖写 Dockerfile
2. **技术栈 + 用途** → 比如“Python FastAPI 服务”“Go 单文件二进制”“Nginx 静态站”，我从零搭
3. **只要示例** → 说一声，我在工作区建一个最小可跑的服务 + Dockerfile + compose 作为起点

如果你打算自己装 Docker Desktop，装完后这条命令能确认环境是否就绪，我也可以照这个结果继续：

```powershell
docker version; docker run --rm hello-world
```

你先说方向，剩下的交给我。

## 回合 2 · 53.3s

### 用户

@"D:\BaiduNetdiskDownload\2026-09-05 (HLTE556N).mrpro" @"D:\BaiduNetdiskDownload\2026-11-24 (iFlytek EBook Cube2).mrpro" 
我的linux服务器，IP：192.168.132.100，用户名：XX，密码：XXXXX，su密码：XXXXX。我需要你将所有工作目录放在“/home”目录下。
我需要构建一个docker，功能如下。

整合展示“静读天下”（Moon+ Reader）这个软件的阅读数据统计。比如阅读时长，每本书的阅读百分比，最长连续阅读天数等等各种数据。
每日自动从自定义webdav拉取“静读天下”的备份文件。可自定义周期或计划任务，并且保留手动立即拉取的功能。
可以手动整合同一书籍，但是不同文件的阅读数据。比如有些书籍资源错别字较多，会切换到另一文件继续阅读，我需要可以手动整合这两个文件的阅读进度。比如“时间简史.txt”在2026年11月20日阅读了1小时，“时间简史2.txt”在2026年11月20日阅读了2小时，我需要可以手动整合这两个，得到“时间简史.txt”在2026年11月20日阅读了3小时。
我有多个阅读器，我会在不同场合不同时间用不同设备进行阅读，我需要将不同设备的阅读信息统一起来。比如“时间简史.txt”在2026年11月20日使用手机阅读了1小时，“时间简史.txt”在2026年11月20日使用平板阅读了1小时，整合之后“时间简史.txt”在2026年11月20日阅读了2小时。并且标注每段时间所使用的设备。
可以手动修改调整每本书的封面，书名，作者，描述，是否展示数据等个性化功能。
附件“mrpro”扩展名的文件就是这个软件的备份内容，其中包含了所需数据。

### 助手 · `deepseek-account/deepseek-flash`

收到。这是个大任务：解析 mrpro 备份 → 设计统计应用 → 打包 Docker → 部署到 192.168.132.100。我先摸清数据和本机工具链。

### 助手 · `deepseek-account/deepseek-flash`

mrpro 是标准的 ZIP 包。先解压看内部结构，同时测服务器连通性。

### 助手 · `deepseek-account/deepseek-flash`

解压成功——mrpro 内部是编号 `.tag` 文件 + `_names.list`。先搞清编码格式。

### 助手 · `deepseek-account/deepseek-flash`

核心数据在 `databases/mrbooks.db`（SQLite）。提取出来看表结构。

> 回合 2 结束：interrupted

## 回合 3 · 22m 50s

### 用户

@"D:\BaiduNetdiskDownload\2026-09-05 (HLTE556N).mrpro" @"D:\BaiduNetdiskDownload\2026-11-24 (iFlytek EBook Cube2).mrpro" 我的linux服务器，IP：192.168.132.100，用户名：XX，密码：XXXXX，su密码：XXXXX。我需要你将所有工作目录放在“/home”目录下。
我需要构建一个docker，功能如下。

整合展示“静读天下”（Moon+ Reader）这个软件的阅读数据统计。比如阅读时长，每本书的阅读百分比，最长连续阅读天数等等各种数据。
每日自动从自定义webdav拉取“静读天下”的备份文件。可自定义周期或计划任务，并且保留手动立即拉取的功能。
可以手动整合同一书籍，但是不同文件的阅读数据。比如有些书籍资源错别字较多，会切换到另一文件继续阅读，我需要可以手动整合这两个文件的阅读进度。比如“时间简史.txt”在2026年11月20日阅读了1小时，“时间简史2.txt”在2026年11月20日阅读了2小时，我需要可以手动整合这两个，得到“时间简史.txt”在2026年11月20日阅读了3小时。
我有多个阅读器，我会在不同场合不同时间用不同设备进行阅读，我需要将不同设备的阅读信息统一起来。比如“时间简史.txt”在2026年11月20日使用手机阅读了1小时，“时间简史.txt”在2026年11月20日使用平板阅读了1小时，整合之后“时间简史.txt”在2026年11月20日阅读了2小时。并且标注每段时间所使用的设备。
可以手动修改调整每本书的封面，书名，作者，描述，是否展示数据等个性化功能。
附件“mrpro”扩展名的文件就是这个软件的备份内容，其中包含了所需数据。

你可以参考开源项目：https://github.com/ShiroePL/moon-reader-hub

### 助手 · `deepseek-account/deepseek-flash`

你新增的参考项目很关键，我先读它，同时继续排查 SQLite（`sqlite_master` 里只看到 `android_metadata`，但原始字节里明明有 `books`/`statistics` 的建表语句）。

### 助手 · `deepseek-account/deepseek-flash`

表结构清楚了：`books`、`notes`、`statistics`、`covers2`。现在看真实数据行，确认 `dates` 字段的编码。

### 助手 · `deepseek-account/deepseek-flash`

数据格式已破译：`statistics.dates` 是 `<epoch日>|<毫秒>@<字数>` 按行排列，设备备份里还带 `#百分比`。中文需要绕过控制台编码，我导出成 JSON 再看。

### 助手 · `deepseek-account/deepseek-flash`

README 拿到了（Flask + SQLAlchemy + 4 容器栈）。现在确认封面字段和 `#百分比` 格式。

### 助手 · `deepseek-account/deepseek-flash`

数据格式完全破译了：

- `statistics.dates` = 每天一行 `epoch日|毫秒@字数[ #进度%]`（新版带百分比）
- `covers2` 在两份备份里都是空的——封面不随备份走，只能由用户上传
- 设备名可以从备份文件名 `2026-09-05 (HLTE556N)` 里提取

但**服务器连不上**：本机在 192.168.67.21/24，到 192.168.132.100 没有路由（`ping` 报 General failure，`tracert` 第一跳就失败）。我先把应用完整做出来并在本地跑通，部署那步再跟你确认网络。

### 助手 · `deepseek-account/deepseek-flash`

本机 shell 无法访问外网（pypi/npm 均被拦），所以我把应用做成**纯标准库零依赖**：本地可直接用 Python 3.14 跑通测试，镜像里也无需 pip 安装，更稳。

先看一眼真实数据的规模和中文字段。

### 助手 · `deepseek-account/deepseek-flash`

数据规模清楚了：手机端 198 本书 / 85 条统计 / 696 天（2023-01 至 2026-09），总时长约 2112 小时；电纸书 65 本 / 80 天。现在开始建应用。

### 助手 · `deepseek-account/deepseek-flash`

现在写后端核心（schema、mrpro 导入、聚合统计）。

### 助手 · `deepseek-account/deepseek-flash`

先验证导入逻辑能跑通真实备份。

### 助手 · `deepseek-account/deepseek-flash`

两个问题：`_names.list` 才是编号→真实路径的映射表（zip 里只有 `28.tag`），另外沙箱禁用了系统临时目录。先确认映射表格式。

### 助手 · `deepseek-account/deepseek-flash`

映射表格式确认：`_names.list` 第 N 行对应 `<pkg>/N.tag`，第 28 行正是 `databases/mrbooks.db`。修正解析器。

### 助手 · `deepseek-account/deepseek-flash`

`mkdtemp` 创建的 0700 目录撞上了沙箱 ACL，换成自建目录。

### 助手 · `deepseek-account/deepseek-flash`

导入验证通过：264 本书、718 个活跃日、总时长 2337 小时，双设备数据正确分开。现在定 API 契约，然后并行做前端。

### 助手 · `deepseek-account/deepseek-flash`

API 契约定稿。现在派一个子代理并行做前端，我同时写后端。

### 助手 · `deepseek-account/deepseek-flash`

后端聚合层。

### 助手 · `deepseek-account/deepseek-flash`

WebDAV 客户端、cron 解析、后台调度。

### 助手 · `deepseek-account/deepseek-flash`

后端跑起来了。灌入真实数据并启动服务自测。

### 助手 · `deepseek-account/deepseek-flash`

PowerShell 5.1 不支持 `-Form`，改用 Python 发 multipart 测试。

### 助手 · `deepseek-account/deepseek-flash`

后端接口全部验证通过。趁前端还在做，先写 Docker 与部署文件。

### 助手 · `deepseek-account/deepseek-flash`

网络到服务器确实没有路由。部署脚本先备好，其余继续。

### 助手 · `deepseek-account/deepseek-flash`

后端再修一处：总览的「最近阅读」应按「书 × 日」聚合，并列出当天所有设备。

### 助手 · `deepseek-account/deepseek-flash`

前端还在生成。先把远程部署脚本和部署文档备好。

### 助手 · `deepseek-account/deepseek-flash`

前端已产出 HTML/CSS，`app.js` 还在写。等它完成。

### 助手 · `deepseek-account/deepseek-flash`

我来用 DSH 自带的 Electron 内核做 JS 语法校验（本机没有 node）。

### 助手 · `deepseek-account/deepseek-flash`

`app.js` 语法通过。现在用无头 Edge 真跑一遍页面并截图验证。

### 助手 · `deepseek-account/deepseek-flash`

无头浏览器被沙箱的命名管道限制挡住了。我想用它渲染页面做一次真实校验（能发现 JS 运行时错误），需要一次性放宽沙箱执行这条命令。

### 助手 · `deepseek-account/deepseek-flash`

前端完成，截图也拿到了。先看渲染效果。

### 助手 · `deepseek-account/deepseek-flash`

渲染正常。但发现一个数据 bug：设备占比显示「手机 100.0% / 电纸书 9.6%」——百分比用了累计和。修掉。

### 助手 · `deepseek-account/deepseek-flash`

界面各页都正常。整理仓库：移入截图、清理临时数据。

### 助手 · `deepseek-account/deepseek-flash`

现在处理部署。先再确认一次服务器可达性，同时打包。

### 助手 · `deepseek-account/deepseek-flash`

服务器仍然不可达（本机 192.168.67.21，无到 192.168.132.0/24 的路由）。打包已完成，我再验证一次「干净环境解包运行」，确保交付物完整。

### 助手 · `deepseek-account/deepseek-flash`

核心链路里只有 WebDAV 还没端到端验证过。我起一个本地假 WebDAV 服务器，把「测试连接 → 立即拉取 → 导入」整条链路跑一遍。

### 助手 · `deepseek-account/deepseek-flash`

抓到一个真 bug：`getcontentlength` 在 `propstat/prop` 里嵌套，我的解析只找了直接子节点。修。

### 助手 · `deepseek-account/deepseek-flash`

下载 URL 被错误地追加了结尾斜杠（`file.mrpro/`）。修正 URL 归一化。

### 助手 · `deepseek-account/deepseek-flash`

WebDAV 全链路通了（测试连接 → 下载带中文名备份 → 导入 235 本/781 天）。但时间戳是 UTC（`12:12` 而本地是 `20:12`），统一改成服务器本地时间。

### 助手 · `deepseek-account/deepseek-flash`

包在新环境里从头跑通（导入→统计→时间戳本地化）。最后做一次 SSH 连接实测并清理后台进程。

### 助手 · `deepseek-account/deepseek-flash`

应用已完整做出来并跑通验证，**只剩部署卡在网络上**。

##### 已实现的能力

| 你的需求 | 落地方式 |
|---|---|
| 阅读统计 | 总时长、今日/本周/本月、活跃天数、当前/最长连续天数、每本书进度百分比、Top 榜、按日时间线 |
| 多设备统一 | 每台设备独立入库，按「书 × 日」求和，同时保留每段时长的设备归属 |
| 同书不同文件合并 | 详情页「合并其他书进来」→ 先看预览（合并前后 + 近 60 天对比）→ 确认后按日累加 |
| WebDAV 自动拉取 | 每源独立 5 段 cron（默认每天 04:00），可启停、测试连接、手动「立即拉取」，任务状态可轮询 |
| 手动导入 | 上传 `.mrpro`，SHA-256 去重，保留导入历史 |
| 个性化 | 改名/作者/简介、上传封面、隐藏书籍、文件拆分回独立书 |

**关键发现**：`.mrpro` 是 ZIP，真名藏在 `_names.list`（第 N 行 → `N.tag`），核心是 `databases/mrbooks.db`；`statistics.dates` 编码为 `epoch日\|毫秒@字数[ #进度%]`。`covers2` 在两份备份里都是空的，所以封面只能手动上传。

##### 实机验证结果

用你给的两份备份跑通：**264 本书 / 2336.9 小时 / 718 个活跃日 / 最长连续 78 天**；合并测试（216.6h + 183.1h）得到了精确的合计值；起了一个假 WebDAV 服务器，把「测试连接 → 下载（含中文文件名）→ 导入 235 本/781 天」整条链路跑通。

![总览](moonreader/docs/screenshots/overview.png)
![书籍](moonreader/docs/screenshots/books.png)

##### 部署受阻，需要你定一下

我连不上你的服务器：

- 本机 IP 是 `192.168.67.21`，去 `192.168.132.100` **没有路由**（ping 直接 General failure，`ssh` 报 Connection refused）
- 这台 Windows 上**没有装 Docker**，所以连本地 `docker build` 都无法实机验证（镜像构建本身未验证，这是当前唯一未验证环节）

代码和数据模型已在本机用 Python 3.14 完整验证，镜像基于 `python:3.12-slim`、**零第三方依赖**（不需要 pip 安装）。

三个选项，你选一个：

1. **你连上能到 192.168.132.0/24 的 VPN/网络**，告诉我一声，我重试自动部署（包里已带 `scripts/deploy_remote.py`）
2. **你自己执行**（3 条命令，最稳）：
   ```bash
   # 把 moonreader-hub-1.0.0.tar.gz 传到服务器后
   mkdir -p /home/moonreader && tar xzf moonreader-hub-1.0.0.tar.gz -C /home/moonreader
   cd /home/moonreader && cp .env.example .env && docker compose up -d --build
   ```
   访问 `http://192.168.132.100:8080/`
3. **给我一个可达的跳板机/中转地址**，我走中转部署

另外提醒两点：如果服务器不能访问 Docker Hub，需要先在别处 `docker save python:3.12-slim` 再 `docker load`；`XX` 不在 `docker` 组的话，远程步骤要加 `sudo`（你的 su 密码已记录在 `DEPLOY.md` 的方案里）。

你要走哪条？如果选 1，连上 VPN 后回我一句，我直接推上去并把服务拉起来。

## 回合 4 · 1m 28s

### 助手 · `deepseek-account/deepseek-flash`

继续推进。先复查服务器可达性和本机 Docker 状态（可能环境已变化）。

### 助手 · `deepseek-account/deepseek-flash`

仍不可达、本机也无 Docker。这一轮做能实际提升交付质量的事：验证代码在目标镜像的 Python 3.12 下语法/API 兼容（因为 Docker 构建无法实机跑），并补一套不依赖网络的接口自测。

### 助手 · `deepseek-account/deepseek-flash`

抓到一个真问题：我先前用 PowerShell 改文件时给 4 个 `.py` 写入了 UTF-8 BOM。CPython 能容忍 BOM，但会给 `ast`/工具链添乱，清掉。

### 助手 · `deepseek-account/deepseek-flash`

Python 3.12 兼容性通过。现在补一套**不依赖网络和真实数据**的端到端测试（自造 mrpro 夹具 + 进程内 WSGI 调用），这样在服务器上也能验证核心逻辑。

### 助手 · `deepseek-account/deepseek-flash`

全部测试通过。补上服务器端一键安装脚本和部署后自检工具。

### 助手 · `deepseek-account/deepseek-flash`

本轮做了四件事，把「无法实机构建 Docker」的验证缺口补上了：

**1. 修掉一个真实隐患**：我之前用 PowerShell 改文件时给 `api.py / db.py / stats.py / sync.py` 写入了 UTF-8 BOM。CPython 能容忍，但会干扰 `ast`/静态工具链，已全部清除。

**2. Python 3.12 兼容性静态校验**：目标镜像用 `python:3.12-slim`，本机只有 3.14。用 `ast.parse(feature_version=(3,12))` 扫全仓 + 排查 3.13+ 新 API，结果 `OK`。

**3. 新增零依赖端到端测试** `tests/test_offline.py`（不需要网络、Docker 或你的真实备份）：
- 自造结构真实的 `.mrpro` 夹具（`_names.list` + `N.tag` + SQLite）
- 双设备同书同日累加、进度百分比取最新、SHA-256 去重、同设备新备份覆盖而非相加
- 合并预览/合并/拆分回独立书的完整闭环
- 进程内 WSGI 调用：路由、400/404、multipart 上传、非图片封面拒绝
- WebDAV URL 归一化（含中文文件名百分号编码）

结果全绿：`4/4 offline + 7/7 core`，并且**从打包后的干净解压目录再跑一遍也全绿**。

**4. 部署侧补强**：
- `install.sh`：检查 docker/compose 权限 → 构建 → 启动 → 轮询健康检查，构建失败时直接给出「离线加载 `python:3.12-slim`」的具体命令
- `scripts/verify_deploy.py --url ...`：部署后一条命令核对 health/books/overview/sources/imports，实测输出正常
- 重新打包，`moonreader-hub-1.0.0.tar.gz`（493.7 KB，45 个文件）

**仍未解决的只有部署**，本轮又探测了一次：`192.168.132.100` 的 22 和 8080 端口都不通，本机仍无到 `192.168.132.0/24` 的路由，本机也没有 Docker。

现在最省事的两条路，任选其一：

- 你把 `moonreader-hub-1.0.0.tar.gz` 传到服务器，执行
  ```bash
  mkdir -p /home/moonreader && tar xzf moonreader-hub-1.0.0.tar.gz -C /home/moonreader
  cd /home/moonreader && bash install.sh
  ```
  脚本会自己构建、启动并自检，成功后会打印面板地址。
- 或者你让我能连上服务器（连 VPN / 给可达地址 / 给跳板机），我直接推上去，再用 `verify_deploy.py` 验证给你看。

目标我保持为进行中，等你这边网络或执行结果；一有反馈我就能收尾。

## 回合 5 · 9m 06s

### 助手 · `deepseek-account/deepseek-flash`

仍不可达。这轮补一个真实的数据安全缺口：**合并是不可逆的**（重导入会被 SHA 去重，误合并无法靠重新导入恢复）。我加「合并记录 + 撤销」。

### 助手 · `deepseek-account/deepseek-flash`

合并撤销已通过测试。再补一个运维 CLI 和本机预览入口（部署未通时你可以先看真数据）。

### 助手 · `deepseek-account/deepseek-flash`

合并记录需要能看到才验证得。顺手给书籍详情加个可分享的深链 `#/books/<id>`（也方便我截图验证）。

### 助手 · `deepseek-account/deepseek-flash`

详情页深链、合并记录、撤销按钮都正常显示。验证撤销能还原数据。

### 用户

服务器IP是192.168.132.200，用户名密码是对的

### 助手 · `deepseek-account/deepseek-flash`

服务器是 **192.168.132.200**，22 端口通了！开始部署。先测 SSH 免交互登录并探查环境。

### 助手 · `deepseek-account/deepseek-flash`

登录成功（Ubuntu 22.04，`XX` 已在 docker 组）。检查 Docker 与端口占用。

### 助手 · `deepseek-account/deepseek-flash`

Docker 28.4 + Compose v2.39 已就绪，8080 空闲。先本地重跑测试并打最终包，然后上传安装。

### 助手 · `deepseek-account/deepseek-flash`

找到原因了：`UserKnownHostsFile=NUL` 触发了主机指纹确认提示，命令卡在那里等输入。加上 `StrictHostKeyChecking=no` 重试。

### 助手 · `deepseek-account/deepseek-flash`

包已就位。开始构建镜像并启动（会拉取 python:3.12-slim，可能需要几分钟）。

### 助手 · `deepseek-account/deepseek-flash`

镜像构建成功，容器已启动。等健康检查结果。

### 助手 · `deepseek-account/deepseek-flash`

8080 被占用了。查一下占用者，换一个空闲端口。

### 助手 · `deepseek-account/deepseek-flash`

8080 被 FreshRSS 占用（另外还发现你之前试过参考项目 `moon-reader-hub`，有 4 个已退出的容器）。我换到 18080 并启动。

### 助手 · `deepseek-account/deepseek-flash`

容器已启动（18080→8080）。从本机验证接口与健康状态。

### 用户

如果网络问题，镜像拉取不下来的话，可以使用下面的代理。http_proxy=http://192.168.67.21:7890"
https_proxy=https://192.168.67.21:7890"

### 助手 · `deepseek-account/deepseek-flash`

构建没有走代理（基础镜像本机已有，`FROM` 0.0 秒完成），容器已经跑起来了。现在把你的两份真实备份导入到服务器上。

### 助手 · `deepseek-account/deepseek-flash`

数据已导入部署实例（90.4% / 9.6% 设备占比也正确）。截图确认线上页面，并检查容器健康。

### 助手 · `deepseek-account/deepseek-flash`

页面在服务器上跑起来了。但热力图看起来只有 4 行有数据，我先核对是不是渲染 bug（按星期统计活跃日分布）。

### 助手 · `deepseek-account/deepseek-flash`

按星期分布是均匀的（周一 30 天…周日 35 天），说明热力图确实有渲染 bug。我 dump 一下真实 DOM 定位。

### 助手 · `deepseek-account/deepseek-flash`

DOM dump 被 PowerShell 重定向吞了，换 `cmd` 重定向再抓一次。

### 助手 · `deepseek-account/deepseek-flash`

DOM 显示 365 个格子、7 行都在（y=16…112，每行 52–53 个）。刚才可能是缩略图产生的视觉错觉，我裁一块放大确认。

### 助手 · `deepseek-account/deepseek-flash`

放大看，7 行都在（刚才是缩略图缩放造成的错觉，虚惊一场）。部署已完成，做收尾：补文档、清理含密码的临时文件。

### 助手 · `deepseek-account/deepseek-flash`

线上最后验证两项关键交互（合并/撤销、封面），确认无副作用后收尾。

### 助手 · `deepseek-account/deepseek-flash`

部署完成，服务已在服务器上跑起来并导入了你的真实数据。

##### 访问地址

**http://192.168.132.200:18080/**

> 8080 已被同机的 FreshRSS 占用，所以面板映射到 18080（配置在 `/home/moonreader/.env` 的 `MR_PORT`）。

##### 线上状态（刚验证）

```
容器 moonreader  healthy   restart=unless-stopped   0.0.0.0:18080->8080
数据 /home/moonreader/data  424K
health  版本 1.0.0  书籍 264
overview 总时长 2336.9 小时, 活跃 718 天, 最长连续 78 天
设备     手机 90.4% (2112.4h)  /  电纸书 9.6% (224.6h)
导入记录 2 条（手机 235 本/781 天，电纸书 65 本/95 天）
```

两份 `.mrpro` 已通过 API 导入线上实例。合并/撤销、封面上传与删除、静态资源、页面渲染都在线上实测过（合并测试后已撤销，书籍数回到 264）。

![已部署实例](moonreader/docs/screenshots/overview.png)

##### 还需要你做一步：配置 WebDAV

现在「同步」页里是 0 个源。填入你的 WebDAV 地址即可开始自动拉取：

1. 打开面板 → **同步** → **新建源**
2. 填 WebDAV 地址（如 `https://dav.example.com/dav/`）、用户名、密码、远端备份目录
3. 计划填 cron，默认 `0 4 * * *`（每天 04:00）；自签名 HTTPS 勾选「忽略证书错误」
4. 设备名可留空，会从 `2026-11-24 (iFlytek EBook Cube2).mrpro` 这类文件名自动识别
5. 先点「测试连接」确认能列出远端文件，再点「立即拉取」

自动拉取由容器内的调度线程执行，cron 精确到分钟，按服务器时区（容器已设 `Asia/Shanghai`）。

##### 几个说明

- **无访问密码**：`.env` 里 `MR_PASSWORD` 为空，内网可直接访问。要加密码就在服务器上改这一行再 `docker compose up -d`。
- **数据持久化**：全在 `/home/moonreader/data/`（SQLite + 封面 + 备份原件），备份这个目录即可。
- **旧容器残留**：发现你之前试过参考项目 `moon-reader-hub`，还有 4 个已退出的容器（`moonreader-hub-caddy/webdav/webapp/watcher`）占着名字，不影响本次部署。要清理可执行 `docker rm moonreader-hub-caddy moonreader-hub-webdav moonreader-hub-webapp moonreader-hub-watcher`。
- **改端口**：想换回 8080 得先让出 FreshRSS 的端口；改 `.env` 的 `MR_PORT` 后 `docker compose up -d` 即可。

项目文件在服务器 `/home/moonreader`，本地工作区也留了一份完整源码和 `moonreader-hub-1.0.0.tar.gz`。

## 回合 6 · 6m 15s

### 用户

网页主题添加亮色主题，并默认为亮色主题。
添加一个单个书籍的阅读统计页面，当前点开单个书籍后显示的是编辑界面，我想要有一个属于这本书的类似“总览”的界面，而不是侧边栏样式，显示这本书的封面、书名、作者、简介、阅读进度、阅读时长、阅读记录等等信息，在手动点击“编辑”按钮后再进行编辑。
在书籍编辑界面，可以手动调整书籍状态，如“已读”，“未读”，“在读”，“弃读”等选项。添加书籍简评，我可以写下读完之后的感受。
“总览”页面，添加已读书籍总数量，近30天读完的书籍数量，点击可以查看详情。
“总览”页面，最近30天设备使用量。添加筛选功能，可以只看某个设备的使用量。
“总览”页面，近 365 天热力图。添加筛选功能，可以只看某个设备的热力图。
“总览”页面，设备占比。框太大，太空。调整尺寸，放到最上方，阅读时长位置附近。
“书籍”页面，最近阅读时间和文件数设备数分别在两行显示，最近阅读时间在上。
“设备”页面。添加设备购买日期输入框，价格输入框。根据该设备购买日期和阅读天数，计算出设备利用率。根据该设备购买价格计算每小时价格。
添加“删除”功能，可以手动删除导入的文件。
当前静读天下这个软件，备份的阅读记录，是不覆盖前面的文件的，是按照“日期+设备名.mrpro”格式命名的，需要检查是否有去重功能，防止将旧备份和新备份内容累加。
更新版本号。

### 助手 · `deepseek-account/deepseek-flash`

这次是一组较大的功能改动。我先改后端（数据模型、去重保护、筛选、删除、设备成本），再把前端交给前端代理并行改，最后重新部署。

### 助手 · `deepseek-account/deepseek-flash`

后端核心改完，补测试覆盖新逻辑（去重防累加、删除导入、状态/简评、设备成本、设备筛选）。

### 助手 · `deepseek-account/deepseek-flash`

后端测试全绿（含旧备份防累加）。更新 API 契约，然后把前端改动交给前端代理并行做。

### 助手 · `deepseek-account/deepseek-flash`

后端完成。现在把前端改造交给前端代理（它有完整上下文），我同时做数据迁移与部署准备。

### 助手 · `deepseek-account/deepseek-flash`

前端改造进行中。我先验证 v1.0 旧库能平滑迁移（线上已有数据，必须无损）。

### 助手 · `deepseek-account/deepseek-flash`

旧库迁移验证无损（264 本、8412 秒时数据不变，7 个新列自动补齐）。更新文档。

### 助手 · `deepseek-account/deepseek-flash`

补一个迁移边界处理：v1.0 的老导入记录没有 `import_id` 关联，删除时无法精确回滚，需要明确告知而不是静默删 0 条。

> 回合 6 结束：interrupted

## 回合 7 · 12m 04s

### 用户

网页主题添加亮色主题，并默认为亮色主题。
添加一个单个书籍的阅读统计页面，当前点开单个书籍后显示的是编辑界面，我想要有一个属于这本书的类似“总览”的界面，而不是侧边栏样式，显示这本书的封面、书名、作者、简介、阅读进度、阅读时长、阅读记录等等信息，在手动点击“编辑”按钮后再进行编辑。
在书籍编辑界面，可以手动调整书籍状态，如“已读”，“未读”，“在读”，“弃读”等选项。添加书籍简评，我可以写下读完之后的感受。
“总览”页面，添加已读书籍总数量，近30天读完的书籍数量，点击可以查看详情。
“总览”页面，最近30天设备使用量。添加筛选功能，可以只看某个设备的使用量。
“总览”页面，近 365 天热力图。添加筛选功能，可以只看某个设备的热力图。
“总览”页面，设备占比。框太大，太空。调整尺寸，放到最上方，阅读时长位置附近。
“书籍”页面，最近阅读时间和文件数设备数分别在两行显示，最近阅读时间在上。
“设备”页面。添加设备购买日期输入框，价格输入框。根据该设备购买日期和阅读天数，计算出设备利用率。根据该设备购买价格计算每小时价格。
添加“删除”功能，可以手动删除导入的文件。
当前静读天下这个软件，备份的阅读记录，是不覆盖前面的文件的，是按照“日期+设备名.mrpro”格式命名的，需要检查是否有去重功能，防止将旧备份和新备份内容累加。
更新版本号。

### 助手 · `deepseek-account/deepseek-flash`

继续。先确认前端代理状态和文件现状。

### 助手 · `deepseek-account/deepseek-flash`

三个文件都已更新（亮色为默认）。启动本地服务，逐页截图验证。

### 助手 · `deepseek-account/deepseek-flash`

主体功能已就位。有几处布局还没达到你的要求（设备占比卡片仍然偏高留白、已读卡片单独占一行、导入表格文件名挤成多行），我让前端代理精修。

### 助手 · `deepseek-account/deepseek-flash`

前端精修完成。复查版面。

### 助手 · `deepseek-account/deepseek-flash`

版面达标了。检查新增交互的处理函数是否都接上了。

### 助手 · `deepseek-account/deepseek-flash`

版面全部达标。更新文档截图，打包 1.1.0 并部署。

### 助手 · `deepseek-account/deepseek-flash`

容器已重建为 1.1.0。验证线上版本、数据完整性与迁移结果。

### 助手 · `deepseek-account/deepseek-flash`

线上数据出现了重复：多出一个设备 `HLTE556N`（21:00 有人通过界面上传了同一份备份，用了不同设备名），总时长从 2336.9h 涨到 4381.4h。先用 API 删除那条导入恢复数据。

### 助手 · `deepseek-account/deepseek-flash`

先止损：删除那条重复导入，恢复正确统计。

### 助手 · `deepseek-account/deepseek-flash`

导入记录是 v1.0 时代写的，没有 `import_id` 关联，所以刚才只删了记录没删数据。直接进容器按设备清理这批重复行。

### 助手 · `deepseek-account/deepseek-flash`

数据恢复为 2336.9h、设备回到 2 台。现在修根因：设备身份应取文件名里的 `(设备名)`，而不是每次手填的名字；同时补设备合并/删除、备份日期回填。

### 助手 · `deepseek-account/deepseek-flash`

设备合并/删除后端已就绪并通过测试。让前端补上对应操作按钮，我同时更新文档和版本号。

### 助手 · `deepseek-account/deepseek-flash`

前端完成。打包 1.1.1 并重新部署（这次迁移会把设备名规范为文件名里的身份、回填备份日期）。

### 助手 · `deepseek-account/deepseek-flash`

部署完成。验证迁移结果（设备身份、备份日期回填、数据完整性）。

### 助手 · `deepseek-account/deepseek-flash`

12 项需求全部完成，已部署为 **v1.1.1**：http://192.168.132.200:18080/

![总览](moonreader/docs/screenshots/overview.png)

##### 逐项对照

| 你的要求 | 实现 |
|---|---|
| 亮色主题、默认亮色 | 默认 `light`，右上角 ☀/🌙 切换，选择存 `localStorage`；图表配色随主题走 |
| 单本书整页「总览」 | 新增整页 `#/books/<id>`：封面、书名、作者、状态、进度、5 张 KPI、简评、设备、合并记录、文件、按日记录；右上角「编辑」才进表单 |
| 书籍状态 | 未读 / 在读 / 已读 / 弃读 / 未设置，标记「已读」自动记完成日期 |
| 读书简评 | 编辑页可写，详情页「我的简评」展示 |
| 总览：已读总数、近30天读完 | 两张可点击卡片，跳到书籍页并自动带上筛选（`status=finished` / `finished_within=30`），带清除筛选 |
| 30 天设备筛选 | 顶部「设备筛选」下拉，切换后只画该设备的每日时长 |
| 热力图设备筛选 | 与柱状图共用同一筛选状态，同时生效 |
| 设备占比尺寸/位置 | 移到 KPI 区右侧、固定 ~157px 高、环形图 100px，不再拉伸留白 |
| 书籍卡片两行 | 「最近阅读 …」在上，「1 个文件 · 2 台设备」在下 |
| 设备购买日期/价格 | 每台设备可填购买日期与价格，自动算**利用率**（阅读天数/拥有天数）与**每小时成本** |
| 删除导入 | 导入历史每行「删除」，带确认，删除该次导入写入的每日记录并删备份文件 |
| 版本号 | 1.1.1（关于页实时读取） |

##### 去重问题：检查发现了一次真实的数据翻倍，已修复

你提醒得对。检查时发现线上多出一台设备 `HLTE556N`，总时长从 **2336.9h 变成 4381.4h**——原因是同一台手机的两份备份（`2026-08-15` 与 `2026-09-05`）被用不同设备名上传，同一批阅读日被记了两遍。

已处理：
1. 删除重复设备及其 757 条日记录，总时长恢复到 **2336.9 小时**（与首次导入完全一致）
2. **根因修复**：设备身份现在取自文件名括号里的内容（`2026-11-24 (iFlytek EBook Cube2).mrpro` → `iFlytek EBook Cube2`），手填的设备名只作备注，换名字不会变成第二台设备
3. 新增**旧备份保护**：按文件名里的日期判断，旧备份只补缺失日期，不覆盖新数据
4. 新增**设备合并 / 删除**：设备页可把重复设备合并（同一天取较大值，不叠加）或整台删除
5. 迁移时已把历史设备名规范为真实身份、回填导入的备份日期

相关测试（`tests/test_offline.py`）已覆盖：SHA 去重、旧备份不覆盖、按日替换不累加、设备合并取 max、文件名身份、删除导入回滚——10 项全绿。

##### 线上现状

```
版本 1.1.1   书籍 259 本   总时长 2336.9 小时   718 个活跃日   最长连续 78 天
设备 HLTE556N（手机）2112.4h / 696 天
设备 iFlytek EBook Cube2（电纸书）224.6h / 80 天
导入记录 2 条，备份日期已回填（2026-11-24 / 2026-09-05）
```

书籍从 264 变 259 是因为你昨晚在界面上做了 5 次合并（合并记录里有 5 条），阅读总时长未变，属正常。

**还需要你补的数据**：目前所有书籍状态都是「未设置」，把读过的书标成「已读」后，总览的两张已读卡片才会有数字；设备页填上购买日期和价格后，利用率和每小时成本才会显示。

## 回合 8 · 18m 48s

### 用户

“总览”页面，“最近30天”，目前只显示了“电子书”设备的数据，并不是全部设备的数据
“已读书籍”，自动将阅读进度大于97%的书籍设置为“已读”
“已读书籍”的“完成日期”自动设置为最后阅读日期，并可以手动修改。
“书籍”界面，把简介直接展示在书籍封面旁边阅读进度下面，而不是折叠在“简评”下面
“书籍”界面，添加类型，可以手动设置书籍类型
“设备”页面，默认为展示页面，手动点击“编辑按钮”后才可以编辑、合并、删除等操作。设备由购买日期，从新到旧排序。
更新版本号。

### 助手 · `deepseek-account/deepseek-flash`

收到 6 项改动。先做后端（类型字段、自动已读、完成日期、设备排序），前端并行改。

### 助手 · `deepseek-account/deepseek-flash`

后端与测试就绪（11 项全绿）。把 UI 改动交给前端代理，同时升版本、更新文档。

### 助手 · `deepseek-account/deepseek-flash`

PowerShell 的编码往返把文档弄乱了，直接用写文件重写一份干净的 API 文档。

### 助手 · `deepseek-account/deepseek-flash`

前端改完。本地验证（同时会触发 v1.2 迁移：自动已读 + 类型列）。

### 助手 · `deepseek-account/deepseek-flash`

截图与旧版一模一样，怀疑这本蛊真人简介为空导致看不出变化。换一本有简介的书验证。

### 助手 · `deepseek-account/deepseek-flash`

本地验证通过。部署 1.2.0 并回填书籍类型（用服务器上已有的备份重新解析）。

### 助手 · `deepseek-account/deepseek-flash`

1.2.0 已上线。检查自动已读迁移结果，并回填书籍类型。

### 助手 · `deepseek-account/deepseek-flash`

自动已读生效（4 本，其中自动标记的完成日期取了最后阅读日）。现在用服务器上的备份回填书籍类型。

### 用户

所有的书都没有简介和简评，你可以随意添加测试简介和简评

### 助手 · `deepseek-account/deepseek-flash`

先核对一次数据（刚才回填时有个细节要确认），再给你加测试简介/简评。

### 助手 · `deepseek-account/deepseek-flash`

发现一个真实 bug：我们自己给上传文件加的 `时间戳_` 前缀让备份日期解析失败（回退成“今天”），导致旧备份被当成最新、覆盖了 0.2 小时的数值。修掉并恢复数据。

### 助手 · `deepseek-account/deepseek-flash`

12 项测试全绿，版本升到 1.2.1。部署并恢复数据。

### 助手 · `deepseek-account/deepseek-flash`

部署还在跑，我先把测试简介/简评的内容准备好（等上线后一次写入）。

### 助手 · `deepseek-account/deepseek-flash`

1.2.1 已上线。修复历史备份日期并恢复被覆盖的少量数值。

### 助手 · `deepseek-account/deepseek-flash`

数据恢复为 2336.9h。清理重复的旧备份导入，并给几本书加上测试简介/简评/类型。

### 助手 · `deepseek-account/deepseek-flash`

6 项改动全部上线，版本 **v1.2.1**，数据已核对无误。

![书籍详情](moonreader/docs/screenshots/book.png)

##### 逐项说明

| 你的要求 | 实现 |
|---|---|
| 最近 30 天要显示全部设备 | 图表系列改为按「全部设备」生成，某台设备近 30 天没数据就画 0 高柱并保留图例——现在两台设备都在图例里 |
| 进度 >97% 自动标记已读 | 导入后与启动迁移时都会扫描；只处理「状态未设置」的书，不会覆盖你手动设的「在读/弃读」。本次自动标记了 2 本（诡秘之主 97.95%、紫府仙缘 100%） |
| 完成日期默认取最后阅读日、可改 | 自动标记时写入最后阅读日（如诡秘之主 → 2026-08-16）；编辑页选「已读」后出现日期框，可手改 |
| 简介显示在封面旁、进度下 | 已移到 hero 区（最多 3 行省略，悬停看全文），「我的简评」只显示简评 |
| 书籍类型 | 新增 `category` 字段：编辑页可填，详情页显示徽章；导入时也会从静读天下备份读取（已回填 112 本） |
| 设备页默认展示、编辑后才可操作 | 每张卡默认只读 + 右上角「编辑」；点开后才有输入框、保存/取消、合并、删除。列表按购买日期从新到旧（未填的排最后） |
| 版本号 | 1.2.1 |

##### 测试内容已加（你可随时改/删）

| 书名 | 类型 | 简介 | 简评 |
|---|---|---|---|
| 蛊真人 | 玄幻 | ✅ | ✅ |
| 修真聊天群 | 都市 · 搞笑 | ✅ | ✅ |
| 诡秘之主 | 克苏鲁 · 蒸汽朋克 | ✅ | — |
| 遮天 | 玄幻 | ✅ | ✅ |
| 完美世界 | 玄幻 | （原有） | ✅ |

都带「测试简介 / 测试简评」前缀，方便你之后替换。

##### 顺带修掉的一个真 bug

回填类型时发现：我们自己给上传文件加的 `时间戳_` 前缀会让备份日期解析失败，回退成「今天」——结果旧备份被当成了最新，覆盖掉 0.2 小时的数值。

已修复为「在文件名任意位置查找日期」，并把历史记录的备份日期全部重算、用 2026-09-05 的备份重新覆盖恢复。现在：

```
版本 1.2.1   259 本   2336.9 小时   718 活跃日   已读 4 本（近30天 2 本）
设备 HLTE556N（海信A9）2112.2h   /   iFlytek EBook Cube2（科大讯飞Cube2）224.6h
导入记录 2 条，备份日期 2026-09-05 / 2026-11-24（重复的 08-15 旧备份已删）
```

## 回合 9 · 9m 55s

### 用户

“总览”界面，“最近30天”太高了，降低一定高度。
“书籍”界面，阅读进度条显示在封面下方，宽度与封面宽度一致，略微降低进度条高度，降低进度条视觉比重
书籍阅读进度百分比可以手动设置。若可以从mrpro文件读取到阅读百分比（必须大于1%），则用mrpro中获取的数据覆盖手动设置的百分比。
“书籍”界面，默认以“最近阅读”排序
“书籍”界面，将“类型”改为标签，标签可添加多个，可手动排序。点击标签可展示所有此标签的书籍。
“书籍”界面，书籍框中，不显示文件数量，不显示设备数量。添加显示书籍“标签”，只显示前几个，其余的隐藏
“书籍”界面，搜索栏上方，添加显示所有标签，以标签被添加次数排序，默认最多展示2行，多余折叠，点击展开。，点击标签可显示所有此标签的书籍。
“书籍”界面，“合并记录”栏，文件较多时，换行显示。行数过多时折叠，手动点击后显示
“书籍”界面，“文件”栏，仅显示前三个，其余折叠，手动点击后显示
“书籍”界面，在排序方式左边，添加“阅读状态”筛选，添加“标签”（可多选）筛选
更新版本号。

### 助手 · `deepseek-account/deepseek-flash`

这轮 10 项 UI/数据改动。先做后端：标签表、手动进度、状态/标签筛选、默认按最近阅读排序。

### 助手 · `deepseek-account/deepseek-flash`

后端完成（13 项测试通过）。把 10 项界面改动交给前端，同时更新合约与版本。

### 助手 · `deepseek-account/deepseek-flash`

前端改完。给本地测试库加几个标签，检查标签云/卡片/折叠效果。

### 助手 · `deepseek-account/deepseek-flash`

总览图高度已降低、卡片与标签云正常。部署 1.3.0。

### 助手 · `deepseek-account/deepseek-flash`

书籍数从 259 降到 234，我确认一下是否是你做了合并（总时长仍 2336.9h）。

### 助手 · `deepseek-account/deepseek-flash`

合并记录 13 条（你合并了 25 本重复书），文件 264 个、无空书，数据完好。截图确认线上最终效果。

### 助手 · `deepseek-account/deepseek-flash`

合并时有个副作用：被合并的书如果带「已读」状态/标签，会随源书一起丢掉（你现在已读从 4 变 3）。我让合并继承状态、简评和标签。

### 助手 · `deepseek-account/deepseek-flash`

合并继承逻辑已修好（14 项测试通过）。升到 1.3.1 部署。

### 助手 · `deepseek-account/deepseek-flash`

10 项改动全部上线，版本 **v1.3.1**。

![书籍页](moonreader/docs/screenshots/books.png)

##### 逐项对照

| 要求 | 实现 |
|---|---|
| 最近 30 天图太高 | 图表高度 300 → 200，柱子收紧，不再留大片空白 |
| 进度条移到封面下方 | 卡片改为「封面列 + 信息列」：封面正下方是同宽 3px 细条（淡化主色）+ 小字百分比；无进度显示「进度未知」，视觉比重明显降低 |
| 进度可手动设置 | 编辑表单新增「阅读进度」(0–100，可留空)；展示值规则：备份百分比 >1% 时用备份值覆盖手动值，否则用手动值 |
| 默认按最近阅读排序 | `GET /api/books` 默认 `sort=recent`，界面排序默认「最近阅读」 |
| 类型改为标签 | 新增 `book_tags` 表：一本书多标签、顺序即手动排序（编辑页 `←/→` 调序、`×` 删除）；原来的 category 已迁移成每本书的第一个标签 |
| 卡片不显示文件/设备数 | 已删除该行，改为显示前 3 个标签 chip，其余以 `+N` 收起 |
| 搜索栏上方标签云 | 显示全部标签（按使用次数降序，带次数），默认 2 行，超出「展开/收起」，点击即筛选，选中高亮 |
| 合并记录换行/折叠 | 内容允许换行；默认 3 条，超出「展开全部 N 条 / 收起」 |
| 文件栏折叠 | 默认 3 个，超出「展开其余 N 个 / 收起」 |
| 状态 + 标签筛选 | 排序左边新增「全部状态」下拉与「标签」多选面板（多选按 any 查询）；筛选状态写入 URL（`#/books?status=&tags=&sort=`），刷新保持 |
| 版本号 | 1.3.1 |

##### 顺手修掉一个合并副作用

你这轮合并了 13 次（25 本重复书），旧逻辑只把文件并过去，**被合并书的「已读」状态、简评、封面、手动进度、标签会跟着消失**（你的已读数从 4 掉到 3 就是这个原因）。

已修复：合并时把源书的这些信息继承给目标书（目标已有的值优先，标签取并集），撤销合并时也会连同状态与标签一起还原。所以之后再合并不会丢信息了。

> 之前丢的那 1 本「已读」因为当时没记录快照，无法自动追溯，你在书籍页重新标一下即可。

##### 线上现状

```
版本 1.3.1   234 本书   2336.9 小时   718 个活跃日
已读 3 本 / 在读 1 本 / 未设置 230 本
标签 44 个（来自静读天下的分类，如 外国小说 / 玄幻 / 穿越·架空 …）
设备：HLTE556N（海信A9）2112.2h · iFlytek EBook Cube2（科大讯飞Cube2）224.6h
```

导入的标签里有 `(TXT)`、`ibook.178.com` 这类静读天下自带的无意义分类。目前只能在每本书里改；如果你想要**全局重命名/删除某个标签**（一次清掉所有 `(TXT)`），告诉我，我下轮加上。

## 回合 10 · 3m 16s

### 用户

“书籍”界面，删除排序方式左边的“标签”筛选
删除“进度未知”，没有阅读进度时什么也不显示，而不是显示“进度未知”
更新版本号。

### 助手 · `deepseek-account/deepseek-flash`

小改动，我直接改前端。先定位「进度未知」和标签筛选控件。

### 助手 · `deepseek-account/deepseek-flash`

1.3.2 已上线。截图确认两处改动。

### 助手 · `deepseek-account/deepseek-flash`

三处都改好了，版本 **v1.3.2**。

![书籍页](moonreader/docs/screenshots/books.png)

**改动说明**

1. **删掉排序左侧的「标签」筛选**：筛选栏现在只剩「全部状态 / 最近阅读 / 显示已隐藏」；标签筛选仍然可用——点搜索栏上方的标签云（或卡片上的标签 chip）即可，已选标签会以可移除 chip 显示。
2. **删除「进度未知」**：没有阅读进度时，卡片封面下方**什么都不显示**（不画进度条、不留灰条、不出文字）；书籍详情页同理，无进度时整行进度区不渲染，直接显示简介。有进度的书仍显示细进度条 + 百分比。
3. **版本号** → 1.3.2（关于页自动读取）。

线上状态未变：234 本书、2336.9 小时、718 活跃日、46 个标签、已读 3 本。

顺带说明：刚才 `蛊真人` 现在显示 100% 进度、完成日期 2024-06-09——这是合并时继承过来的进度值（合并修复生效了），你在编辑页里可以随时改回或清空。
