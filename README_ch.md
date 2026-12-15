<div align="center">

# NeneBot

<img src="assets/nene.gif" width="300" alt="Ayachi Nene">

<p>
  <b>轻量、可自托管的角色聊天引擎</b><br>
  参考角色：《魔女的夜宴》中的绫地宁宁
</p>

<p>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB.svg?style=flat-square&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Node.js-20.19%2B-339933.svg?style=flat-square&logo=node.js&logoColor=white" alt="Node.js">
  <img src="https://img.shields.io/badge/FastAPI-009688.svg?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Vue-3-4FC08D.svg?style=flat-square&logo=vuedotjs&logoColor=white" alt="Vue">
  <img src="https://img.shields.io/badge/FAISS-1877F2.svg?style=flat-square&logo=meta&logoColor=white" alt="FAISS">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPLv3-green.svg?style=flat-square" alt="License"></a>
</p>

[**English**](README.md) · [快速开始](#快速开始) · [HTTP API](#http-api) · [自定义角色](#自定义角色) · [路线图](docs/ROADMAP.md)

</div>

---

NeneBot 让模型用角色本人的口吻说话。你需要提供角色设定卡，台词样本可选。每收到一条消息，NeneBot 会：

1. 用 `BAAI/bge-small-zh-v1.5` 把消息向量化；
2. 用 FAISS 找出最接近的样本台词；
3. 按意图重排，再交给 LLM 作为语气参考。

它运行在你自己的电脑或服务器上，LLM 可以自由选择。

参考角色是《魔女的夜宴》中的绫地宁宁。[路线图](docs/ROADMAP.md)的下一个里程碑是让角色无需改代码即可替换。

> [!NOTE]
> 本仓库不包含游戏的剧本、台词、立绘或背景。开箱即用时，NeneBot 只根据角色设定卡回复。如何加入你有权使用的台词样本和美术素材，见 [data/README.md](data/README.md)。

## 功能

- **可切换的 LLM**：本地 [Ollama](https://ollama.com)、Claude、DeepSeek 或任意 OpenAI 兼容接口，由 `LLM_PROVIDER` 选择。
- **检索台词样本**：对你提供的台词样本做余弦相似度检索和意图感知重排；首次启动时自动构建索引。没有样本时不会加载向量模型。
- **流式输出**：基于 SSE，回复边生成边显示。
- **多轮记忆**：按会话保存，可存内存或 Redis。
- **回复语言**跟随用户（中文、英文、日文），也可以按要求切换。
- **网页界面**（Vue 3 + Vite + Tailwind），生产环境由同一个进程托管。
- **Telegram 机器人**：支持长轮询和 webhook。
- **精简的运维面**：一个 `/health` 接口、带请求 ID 的 JSON 日志、可选的访问令牌、按 IP 限流。

## 快速开始

环境要求：**Python 3.11+**、**Node.js 20.19+**（网页界面需要），以及一个 LLM 来源。

```bash
git clone https://github.com/JackXing875/NeneBot.git
cd NeneBot
cp .env.example .env    # 然后选择 LLM（见下）
```

在 `.env` 中选择 LLM：

```env
# 本地 Ollama（默认）：安装 Ollama 后执行 `ollama pull qwen2.5`
LLM_PROVIDER=ollama
LLM_MODEL_NAME=qwen2.5

# DeepSeek 或其他 OpenAI 兼容接口
# LLM_PROVIDER=deepseek
# OPENAI_COMPAT_API_KEY=sk-...

# Claude
# LLM_PROVIDER=claude
# ANTHROPIC_API_KEY=...
```

> 没有台词样本时，服务几秒内就能启动，只根据角色设定卡回复。放入 `data/raw/train.jsonl` 后（见 [data/README.md](data/README.md)），下次启动会下载向量模型（约 100 MB），并在 `vector_store/` 下构建索引，大约需要一两分钟。之后启动会直接复用索引。

### Linux / macOS

```bash
./scripts/setup.sh   # 仅首次：虚拟环境、Python 与前端依赖、Ollama 模型；有样本时构建索引
./scripts/run.sh     # API 在 :8000，网页界面在 http://localhost:5173
```

也可以用 [uv](https://docs.astral.sh/uv/) 手动执行：

```bash
uv sync                  # 在 .venv 中安装 uv.lock 锁定的版本，PyTorch 为 CPU 版
(cd frontend && npm ci)
uv run nenebot dev
```

或者用 pip：

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -e .   # 同样是锁定的版本，PyTorch 为 CPU 版
(cd frontend && npm ci)
nenebot dev
```

### Windows

安装 Python 3.11+（勾选 **Add Python to PATH**）、Node.js LTS，使用本地模型时再安装 Ollama。把 `.env.example` 复制为 `.env`，然后双击 **`start_windows.bat`**。

### 单端口运行（接近生产环境）

```bash
(cd frontend && npm ci && npm run build)
nenebot serve           # http://localhost:8000（界面），/docs（API 文档）
```

### Docker Compose（应用 + Redis）

```bash
docker compose -f deploy/docker_compose.yml up --build    # http://localhost:8000
```

会话保存在 Redis 中；索引和模型缓存保存在命名卷里。如果你本地有台词样本和立绘，镜像会包含它们，请不要公开这样的镜像。

### Railway

Fork 本仓库，在 Railway 用它创建服务，并设置 `LLM_PROVIDER` 和对应的 API Key。`railway.toml` 会构建界面、启动服务，并用 `/health` 做健康检查。分享链接之前请先设置 `API_AUTH_TOKENS`。从公开仓库部署时不含台词样本，详见 [data/README.md](data/README.md#部署)。

### Telegram

用 `@BotFather` 创建机器人，把 `TELEGRAM_BOT_TOKEN` 写入 `.env`，然后运行：

```bash
nenebot telegram
```

命令：`/start`、`/help`、`/reset`（清空本聊天的记忆）、`/model`。如需 webhook 方式，设置 `TELEGRAM_MODE=webhook`、`TELEGRAM_PUBLIC_BASE_URL`（以及可选的 `TELEGRAM_WEBHOOK_SECRET`）后运行 API 服务，Telegram 会把消息推送到 `/integrations/telegram/webhook`。

## 命令行

```text
nenebot serve        启动 API（若已构建 frontend/dist 也会托管界面）；开发时可加 --reload
nenebot dev          同时启动 API 和 Vite 开发服务器（需要时自动启动 Ollama）
nenebot telegram     以长轮询方式运行 Telegram 机器人
nenebot build-index  用 DATA_PATH 重新构建向量索引
```

请在激活的虚拟环境中运行，或在命令前加 `uv run`。`python -m nenebot` 与 `nenebot` 等价。

## 配置

所有配置都是环境变量（或写在 `.env`），完整列表见 [`.env.example`](.env.example)。

| 配置 | 默认值 | 作用 |
| --- | --- | --- |
| `LLM_PROVIDER` | `ollama` | `ollama`、`claude`、`deepseek` 或 `openai` |
| `LLM_TIMEOUT_SECONDS` | `120` | 模型超过这么久没有输出就放弃 |
| `API_AUTH_TOKENS` | 空 | 逗号分隔的访问令牌；为空时 `/v1` 不需要鉴权 |
| `API_RATE_LIMIT_COUNT` / `_WINDOW_SECONDS` | `20` / `60` | 每个 IP 在窗口内对 `/v1` 的请求上限（0 表示关闭） |
| `MATCH_THRESHOLD` | `0.55` | 样本被视为「相近」所需的余弦相似度 |
| `DATA_PATH` | `data/raw/train.jsonl` | 用于建索引的台词样本，可选（见 [data/README.md](data/README.md)） |
| `SESSION_BACKEND` | `memory` | `memory` 或 `redis`（配合 `REDIS_URL`） |
| `CORS_ALLOW_ORIGINS` | `*` | 允许的浏览器来源 |

## HTTP API

交互式文档：`http://localhost:8000/docs`。

| 接口 | 说明 |
| --- | --- |
| `POST /v1/chat` | `{"query": "...", "session_id": "...", "top_k": 3}` → `{"reply", "session_id", "references"}` |
| `POST /v1/chat/stream` | 请求相同，以 SSE 事件流返回（见下） |
| `GET /health` | 状态、模型、索引大小与会话后端；会话后端不可用时返回 `503` |

事件流依次为：

```text
data: {"type": "meta", "session_id": "...", "references": [...]}
data: {"type": "chunk", "content": "..."}          （多次）
data: {"type": "error", "message": "..."}          （仅在生成失败时）
data: {"type": "done"}
```

不传 `session_id` 会开始新对话，之后把返回的 `session_id` 带上即可继续。设置了 `API_AUTH_TOKENS` 时，`/v1` 需要 `Authorization: Bearer <token>` 或 `X-API-Key: <token>`（网页界面会提示输入一次并记住）。所有错误使用同一格式，每个响应都带 `X-Request-ID` 头，日志中也会记录这个 ID：

```json
{"error": {"code": "rate_limited", "message": "Too many requests.", "status_code": 429}, "request_id": "..."}
```

## 自定义角色

| 内容 | 位置 |
| --- | --- |
| 角色设定与规则 | [`nenebot/services/rag_pipeline.py`](nenebot/services/rag_pipeline.py) 中的 `_CHARACTER_CARD` |
| 补充人设资料 | [`data/persona/nene.md`](data/persona/nene.md) |
| 台词样本 | `data/raw/train.jsonl`（JSONL，不纳入 git），修改后运行 `nenebot build-index` |
| 立绘与背景 | `frontend/public/nene_sprite.png` 和 `bg_room.png`（不纳入 git） |

样本格式，以及如何用 `scripts/` 中的脚本从你自己的游戏生成样本，见 [data/README.md](data/README.md)。让角色无需改代码即可替换，是[路线图](docs/ROADMAP.md)的下一步。

## 项目结构

```text
nenebot/
  main.py               FastAPI 应用：聊天 API、/health、Telegram webhook、网页界面
  cli.py                serve | dev | telegram | build-index
  runtime.py            构建共享服务
  api/                  路由与请求/响应模型
  core/                 配置、日志、错误、鉴权、HTTP 中间件
  infrastructure/       FAISS 存储；Ollama、Claude、OpenAI 兼容客户端
  services/             RAG 管线、单轮对话、会话、回复语言、索引构建
  adapters/telegram.py  Telegram 机器人
  evaluation/           宁宁数据集的离线质量检查
frontend/               Vue 3 网页界面
data/                   人设资料；你的台词样本放在 data/raw/
deploy/                 Dockerfile 与 Docker Compose
scripts/                安装/启动脚本与数据工具
tests/
```

## 开发

```bash
make install   # uv sync（含开发工具）+ npm ci
make lint      # ruff check、ruff format --check、mypy
make test      # pytest
make smoke     # 连接一个假的 LLM 启动应用，检查主要接口
```

CI 会在 Python 3.11 和 3.12 上运行这些检查，构建前端，在全新检出并用 pip 安装的环境中运行冒烟测试，并构建和测试 Docker 镜像。依赖写在 `pyproject.toml` 中，修改后运行 `make lock` 更新 `uv.lock` 和锁定版本的 `requirements.txt`。提交 PR 前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)，版本变化见 [CHANGELOG.md](CHANGELOG.md)。

## 常见问题

<details>
<summary><b>聊天显示「（宁宁的思绪突然断开了……）」</b></summary>

说明调用 LLM 失败了。先看 `http://localhost:8000/health` 和服务端日志（可按请求 ID 搜索）。使用 Ollama 时，确认 `ollama serve` 正在运行且模型已下载（`ollama run qwen2.5`）；Linux/WSL 上的 `http_proxy` 变量可能拦截本地请求。使用云端 API 时，检查 Key 是否正确、`LLM_PROVIDER` 是否与之匹配。
</details>

<details>
<summary><b>可以直接双击打开 <code>frontend/index.html</code> 吗？</b></summary>

不可以，页面依赖后端 API。请运行 `nenebot dev`（界面在 5173 端口），或构建前端后运行 `nenebot serve`（8000 端口）。
</details>

<details>
<summary><b>宁宁的台词和立绘在哪里？</b></summary>

它们的版权属于 Yuzusoft，本仓库不再分发。没有这些素材时，NeneBot 只根据角色设定卡回复，网页显示纯色渐变背景。如何加入你有权使用的样本和美术素材，见 [data/README.md](data/README.md)。
</details>

<details>
<summary><b>需要显卡吗？</b></summary>

不需要。向量模型很小，用 CPU 即可，在 Linux 和 Windows 上，`uv sync` 和 `requirements.txt` 安装的都是 CPU 版 PyTorch。LLM 跑在哪里取决于你选择的来源。
</details>

## 协议

代码采用 [GNU GPL v3.0](LICENSE) 许可。

本项目是非商业的同人项目，仅供学习与研究。《魔女的夜宴》（サノバウィッチ）及其角色、美术与剧本的版权归 Yuzusoft 所有。本仓库不包含游戏的剧本、台词、立绘或背景；你自行加入的素材不在代码许可范围内。
