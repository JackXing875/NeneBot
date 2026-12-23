# 角色包

[English](characters.md)

一个角色就是 `characters/` 下的一个目录，角色的所有内容都在里面，新增或更换角色不需要改代码。这里说明文件格式；怎样一步步写出一个好角色，见[教程](tutorial_ch.md)。

```text
characters/<id>/
  character.yaml   必需：名字、设定卡、问候语和可选设置
  persona.md       可选：补充人设，会加入提示词
  samples.jsonl    可选：台词样本，检索后作为语气参考
  assets/          可选：网页界面的立绘和背景
  evals.yaml       可选：`nenebot evaluate` 用的测试消息
```

用环境变量或 `.env` 中的 `CHARACTER=<id>` 选择要运行的角色，默认是 `nene`。`nenebot characters` 会列出所有角色，并指出文件里的错误。想把角色放在别处，可以设置 `CHARACTERS_DIR`。

## 最小的角色

新建 `characters/momo/character.yaml`：

```yaml
name: 桃桃
greeting: 你来啦？
card: |
  你是桃桃，凌晨五点就开门的面包店老板。
  你开朗、语速快，什么话题都能聊到面包上。
  回复控制在一到三句话。
```

在 `.env` 中写上 `CHARACTER=momo`，然后运行 `nenebot dev`。运行期间保存角色的任何文件，服务都会自动重启，刷新网页就能看到效果。

## character.yaml

| 字段 | 默认值 | 含义 |
| --- | --- | --- |
| `name` | 必填 | 全名，显示在网页上 |
| `short_name` | 与 `name` 相同 | 提示词和输入框里使用的称呼 |
| `user_name` | `用户`、`User` 或 `ユーザー` | 角色对用户的称呼，用来标注样本里用户说的话 |
| `language` | `zh` | `zh`、`en` 或 `ja`，见[语言](#语言) |
| `greeting` | 必填 | 网页上的第一句话，也用于 Telegram 的 `/start`；模型知道角色说过这句话 |
| `card` | 必填 | 设定卡：角色是谁。系统提示词以它开头 |
| `rules` | 无 | 规则列表，追加在通用规则之后 |
| `messages` | 通用文案 | 出问题时角色说的话：`error`（LLM 没有回复，Telegram 上也会用），以及只在网页上用的 `rate_limited`（发送太快）和 `offline`（连不上服务器） |
| `intents` | 无 | 影响样本选择的话题，见[意图](#意图) |
| `exclude_samples` | 无 | 正则表达式列表，见[台词样本](#台词样本) |
| `schema_version` | `1` | 本格式的版本 |

设定卡用角色自己的语言书写，用「你」称呼角色，写清楚：角色是谁、用户是角色的什么人、说话有什么特点、回复多长。保持角色、不照搬样本、不编造事实等通用规则由引擎自动添加（见 [`nenebot/locales.py`](../nenebot/locales.py)），不用重复写。

`persona.md` 适合放更长的性格、习惯、知识等资料，其中的 HTML 注释（`<!-- ... -->`）不会发给模型。使用本地小模型时，设定卡和补充资料合计最好不超过 2,000 字：它们和对话历史共用模型的上下文（`LLM_CONTEXT_TOKENS`），设定写得越长，能记住的对话就越少。

### 语言

`language` 决定提示词中引擎部分、网页界面、Telegram 命令和内置意图所用的语言。回复语言跟随用户：用户用中文、英文或日文聊天，角色就用同一种语言回复。「Hello!」「ok」这类很短的消息看不出语言，会沿用对话中的语言，对话刚开始时则用角色自己的语言。用户明确要求时（「请用英语回复」），角色会一直使用那种语言，直到用户要求换成别的。「别说英语了」相当于要求改用用户自己写的语言；如果用户写的正是英语，就改用角色自己的语言。只是提到某种语言不会切换。

它还决定用哪个向量模型检索样本：中文用 `BAAI/bge-small-zh-v1.5`（下载约 100 MB），英文和日文用 `paraphrase-multilingual-MiniLM-L12-v2`（约 500 MB）。想换成别的模型，可以设置 `EMBEDDING_MODEL_NAME`，并根据它的分数调整 `MATCH_THRESHOLD`。

## 台词样本

样本让模型知道角色怎么说话。每收到一条消息，NeneBot 会找出最合适的几条样本，放进提示词。`samples.jsonl` 每行是一组对话，包括用户的话和角色的回复：

```json
{"messages": [{"role": "user", "content": "今天好累"}, {"role": "assistant", "content": "快坐下！肉桂卷还是热的。"}]}
```

行里如果有 `system` 消息，会被忽略。好的样本要像角色本人说的话，并覆盖用户会聊到的内容：打招呼、闲聊、角色喜欢的话题、夸奖、坏消息。

服务启动时会为样本建立索引，样本有变动时自动重建。首次使用还会下载向量模型。`nenebot build-index` 可以提前完成这两步。

`exclude_samples` 可以在不修改文件的情况下排除部分样本，适合处理从别处提取的台词。每个正则表达式都会在「用户的话 + 换行 + 角色的回复」中搜索。例如 `(?m)^…+$` 会排除任意一方只有「…」的样本。

### 从剧本或聊天记录生成

`nenebot extract-samples` 把文本文件变成当前角色的样本。角色说的每一句，都会和此前别人说的最后一句配成一组：

```text
客人：今天好累
桃桃：快坐下！肉桂卷还是热的。
```

```bash
nenebot extract-samples --dry-run transcript.txt   # 只显示前几条结果，不写入
nenebot extract-samples transcript.txt             # 添加到 samples.jsonl
```

- 文件要保存为 UTF-8 编码，每行写成「名字：台词」。没有名字的行（例如旁白）会跳过；其他格式请先转换成这种。参数也可以是目录，此时读取其中的 `*.txt` 文件。
- 默认按 `name` 或 `short_name` 找角色的台词。文件里用的是别的名字时，加上 `--speaker 名字`。
- 已有的样本和符合 `exclude_samples` 的样本会跳过。命令不会改动已有的内容，以后可以继续添加别的文件。

使用之前请先读一遍结果，删掉看不出角色特点的回复。

## 意图

最相似的台词，情绪不一定合适。意图是用关键词识别的情绪或话题，能让合适的样本排到前面：

```yaml
intents:
  bakery:
    keywords: [面包, 烤箱, 肉桂卷]
    reply_keywords: [刚出炉, 热的, 面团]
  rival:
    keywords: [对面那家店, 老陈]
    on_topic_only: true
```

- `keywords`：用户的消息包含其中一个词时，这个意图生效，同样包含这些词的样本会优先。
- `reply_keywords`：回复中包含其中一个词的样本更加优先。
- `on_topic_only`：用户主动提起之前，尽量不用这类样本，适合秘密和剧透。它只影响样本；如果设定卡里也写了秘密，请再加一条规则。

拉丁字母的关键词按整个单词匹配，不区分大小写。每种语言都内置了 `greeting`（问候）、`gratitude`（感谢）、`apology`（道歉）、`comfort`（安慰）、`affection`（好感）和 `confession`（告白，仅在用户提起后使用），列表见 [`nenebot/services/intents.yaml`](../nenebot/services/intents.yaml)。角色包里的同名意图会替换内置的。

## 立绘与背景

图片命名为 `assets/sprite.*` 和 `assets/background.*`，支持 `png`、`webp`、`jpg`、`gif` 和 `svg`。立绘的显示高度是窗口的四分之三，应使用透明背景；背景图会铺满窗口。没有图片时，网页显示渐变背景。

## 检查角色

`evals.yaml` 列出测试消息，以及回复中至少应出现一个的词：

```yaml
- message: 今天好累
  expect: [坐, 休息, 热]
- message: 你是做什么的
  expect: [面包, 开店]
```

`nenebot evaluate` 显示每条消息检索到的最佳样本，不调用 LLM。加上 `--live` 还会让 LLM 回复，并找出自称 AI、写成文档格式或语言不对的回复。有检查未通过时，命令以错误状态退出。这些词只是粗略的信号，修改之前请先读一读回复。

## 参考角色：宁宁

[`characters/nene`](../characters/nene) 包含为本项目编写的设定卡和人设资料。《魔女的夜宴》的台词和美术属于 Yuzusoft，不在仓库里，所以开箱即用时宁宁只根据设定卡回复。如果你有权使用相关素材，请放到 `characters/nene/samples.jsonl` 和 `characters/nene/assets/`，git 会忽略它们。

### 从你自己的游戏中生成样本

`nenebot extract-samples` 也能读取带逐行翻译的 KiriKiri 剧本（`*.ks.txt`，UTF-8 编码）。说话人的名字单独占一行，写在台词前面；译文在原文下一行，以 `;` 开头：

```text
[0x00000000]寧々
;[0x00000000]宁宁
[0x00000001]「……」
;[0x00000001]「……」
```

把共通线和宁宁线的文件放进一个目录，然后运行：

```bash
nenebot extract-samples --speaker 寧々 --speaker 宁宁 path/to/folder
```

样本取自译文；如果角色的 `language` 是 `ja`，则使用日文原文。原作是成人向作品，宁宁的 `character.yaml` 里的规则会排除露骨的台词，但仍请自己检查一遍。

## 分享与部署

- **Git** 默认忽略 `characters/` 下新建的目录，避免误把私人角色提交上去。需要提交时，运行 `git add -f characters/<id>`。请只公开你有权使用的文字和图片。
- **Docker Compose** 直接挂载本机的 `characters/`，修改后重启容器即可。自己构建的镜像会包含你的角色、样本和图片，请不要公开。
- **Railway** 等从 git 仓库构建的部署，只包含已提交的内容。想运行私人角色，请从包含它的私有仓库部署。
- 聊天 API 会返回用到的样本（`references`），能聊天的人就能看到它们。
