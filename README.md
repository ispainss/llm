# 校园报修归并与工单生成系统

## 目录与环境

提交根目录包含两份 Word 和本 README；全部运行源码在 `code/`。需要 Windows 10/11、Python 3.10+、Node.js 20+ 与 npm、MySQL 8；浏览器端到端测试另需本机 Chrome。示例均为模拟数据。

## 数据准备

- **新库：**启动 MySQL，在 Navicat 或 MySQL 客户端执行 `code/database/setup.sql`，创建 `campus_repair_nlp`，写入 12 条模拟报修及 2 张示例工单。执行用户须具备建库建表和写入权限。
- **已有旧库：**选中 `campus_repair_nlp` 后执行 `code/database/migrate_work_order_priority.sql`，新增工单优先级列并回填已有记录。升级无需重跑初始化脚本；新版 `setup.sql` 会更新固定演示 ID 的记录，不应拿它代替迁移。
- 页面可用样例见 `code/samples/repair_examples.json`。例如输入「图书馆二楼东侧饮水机按键后无法出水」，提取后可把建议的「普通」改为「高」。

## 配置与启动

从提交根目录运行以下命令（PowerShell）。如果已经有 `.env`，不要覆盖：

```powershell
Set-Location .\code
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

编辑 `code/.env`，配置自己的 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_USER`、`MYSQL_PASSWORD` 和 `MYSQL_DATABASE`。默认保留空的 `OPENAI_API_KEY`，无需外部模型即可验收。可选模型配置见《外部 API 与模型配置说明》。不要提交 `.env`。

**一键启动：**在 PyCharm 打开 `code`，运行 `start_project.py`。脚本负责准备 Python 环境和缺失的前端依赖，并启动两个服务；它不会启动 MySQL 或执行 SQL 迁移。

**手动启动：**分别在两个 PowerShell 窗口从 `code` 执行：

```powershell
Set-Location .\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --env-file ..\.env --host 127.0.0.1 --port 8000
```

```powershell
Set-Location .\frontend
npm ci
npm run dev
```

打开 [前端](http://127.0.0.1:5173)，查看 [API 文档](http://127.0.0.1:8000/docs)。若页面报数据库错误，分别检查 [健康接口](http://127.0.0.1:8000/api/health) 和 [工单列表接口](http://127.0.0.1:8000/api/work-orders)：健康接口正常而列表失败时，先确认旧库是否迁移了 `work_orders.priority`。

## 多故障报修与模型配置

- 可录入未预设的楼栋、房间及同一地点的多项故障。每项可核对原文、编辑或增删，最多 12 项。建议将涉及不同地点的报修分别提交。
- 可使用模拟输入「学生反馈融云楼302电脑有几台主机按钮失灵 开不了机 然后后排灯泡不亮 投影机接触有问题」。核对房间 302 与三项故障，手动选择最终优先级。
- 检索使用核对后的故障清单逐项匹配。报修人选择是否关联历史记录。保存后房间与完整清单可在工单正文核对，现有数据库表可以继续使用。
- 可选千问辅助提取、拟写标题和摘要。启用时，外部服务接收提取阶段的报修原文，以及生成阶段已核对的地点、优先级和故障。提取和生成均可回退到本地。页面“仅本地处理”或接口参数 `"use_model": false` 可跳过外部请求。模型密钥只填写在本机 `code/.env`。

## 电脑与手机共用预览

在 `code` 下首次按“一键启动”准备依赖，并停止其运行。然后在 PyCharm 的 PowerShell 终端执行：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\start_mobile.ps1"
```

电脑和手机接入同一个可互访的网络，在各自浏览器打开终端显示的 `Open on your phone:` 地址。保持终端及 MySQL 运行。脚本读取 Windows 的 `WLAN` IPv4，前端监听 `5173` 并代理 API，后端仍在本机 `8000`。两台设备共用此实例。若提示端口占用，先停止正在运行的 `start_project.py` 或旧预览。

## 测试与现场验收

在 `code` 下执行；先按上节安装依赖：

```powershell
python -m unittest discover -s tests -v
Push-Location backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Pop-Location
Push-Location frontend
npm test
npm run build
Pop-Location
```

人工验收：输入样例 → 提取、核对逐项故障并调整优先级 → 检索并选择是否关联 → 生成、编辑并保存草稿 → 在工单列表核对编号和优先级 → 提交受理、开始处理、标记完成 → 用状态和优先级筛选。待受理工单也可取消。

隔离千问验收可从 code 运行 `.\backend\.venv\Scripts\python.exe .\tools\verify_qwen_workflow.py`，使用本机模拟网关和临时 SQLite。

可选自动验收：启动两个服务后，在 `code/frontend` 执行 `npm run e2e`。脚本使用 Chrome，并会向所连接的数据库写入一条测试报修和工单；请使用演示数据库。旧库迁移与验收请都使用备份或演示环境。

本项目面向课程演示，未实现账户、角色授权或应急调度。不要对公网开放；紧急情况应同时联系值班人员。
