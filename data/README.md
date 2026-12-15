# Character data

[中文](#角色数据)

This repository ships no scripts, dialogue, sprites or backgrounds from *Sanoba Witch*. NeneBot works without them: the character card (`_CHARACTER_CARD` in [`nenebot/services/rag_pipeline.py`](../nenebot/services/rag_pipeline.py)) and [`persona/nene.md`](persona/nene.md) define Nene, and replies come from the model alone. Add dialogue samples and NeneBot retrieves the closest lines as tone references before each reply.

Use only material you have the right to use, and keep it out of git. The paths marked "ignored" below are listed in `.gitignore`.

| Path | Contents | In git |
| --- | --- | --- |
| `persona/nene.md` | Persona notes added to the system prompt | yes |
| `prompts.yaml` | Draft prompts for a future group-chat agent (not used by the code) | yes |
| `raw/train.jsonl` | Dialogue samples that get indexed (`DATA_PATH`) | ignored |
| `raw/jp_routes/*.ks.txt` | Game scripts, input to the extraction script | ignored |
| `processed/`, `backups/` | Outputs of the dataset scripts | ignored |
| `../frontend/public/nene_sprite.png`, `bg_room.png` | Sprite and background of the web UI | ignored |

## Dialogue samples

`DATA_PATH` (default `data/raw/train.jsonl`) holds one exchange per line: a user message and the character's reply. A `system` message may be present and is ignored.

```json
{"messages": [{"role": "user", "content": "今天有点累"}, {"role": "assistant", "content": "辛苦了……今天就早点休息吧？"}]}
```

Write samples yourself or build them from your copy of the game (next section), then build the index:

```bash
nenebot build-index
```

The server also builds it on first start when the file exists. Replies with no content of their own, such as "……" or "嗯", are skipped as noise.

## Building samples from your copy of the game

The scripts in `scripts/` turn the game's scenario scripts into samples. They expect UTF-8 text files in `data/raw/jp_routes/*.ks.txt`, each Japanese line followed by its Chinese translation on a line that starts with `;`:

```text
[0x00000001]「……」
;[0x00000001]「……」
```

1. `python scripts/extract_nene_ks.py` pairs each line Nene speaks with the line before it. It writes `data/raw/nene_ks_safe.jsonl`, the pairs to review by hand in `nene_ks_review.jsonl`, and a summary in `nene_ks_report.json`.
2. `python scripts/build_nene_corpus.py` filters and deduplicates the pairs, together with an existing `train.jsonl` if there is one, into `data/processed/nene_merged_train.jsonl`.
3. Review that file, then run `python scripts/promote_dataset.py`. It installs the file as `data/raw/train.jsonl`, backs up the previous dataset in `data/backups/` and rebuilds the index.
4. Optionally, `python scripts/evaluate_nene_quality.py` writes a quality report to `data/processed/nene_quality_report.md`.

## Character art

Put the sprite at `frontend/public/nene_sprite.png` and the background at `frontend/public/bg_room.png`. Without them the web UI shows a gradient and no sprite.

## Deployments

A Docker image built on your machine includes `data/raw/train.jsonl` and the art if you have them locally, so keep such images private. A deployment built from the public repository, such as Railway, has neither; to use your data there, deploy from a private repository or image that includes it.

---

# 角色数据

本仓库不包含《魔女的夜宴》（サノバウィッチ）的剧本、台词、立绘或背景。没有这些内容，NeneBot 也能正常运行。宁宁的角色由两部分定义：

- 设定卡：[`nenebot/services/rag_pipeline.py`](../nenebot/services/rag_pipeline.py) 中的 `_CHARACTER_CARD`
- 人设资料：[`persona/nene.md`](persona/nene.md)

在没有台词样本的情况下，回复完全由模型生成。加入台词样本后，每次回复前 NeneBot 会检索最相近的台词作为语气参考。

请只使用你有权使用的素材，并且不要提交到 git。下表中标为「忽略」的路径已写入 `.gitignore`。

| 路径 | 内容 | 是否在 git 中 |
| --- | --- | --- |
| `persona/nene.md` | 加入系统提示词的人设资料 | 是 |
| `prompts.yaml` | 未来群聊 agent 的提示词草稿（代码未使用） | 是 |
| `raw/train.jsonl` | 用于建索引的台词样本（`DATA_PATH`） | 忽略 |
| `raw/jp_routes/*.ks.txt` | 游戏剧本，提取脚本的输入 | 忽略 |
| `processed/`、`backups/` | 数据脚本的输出 | 忽略 |
| `../frontend/public/nene_sprite.png`、`bg_room.png` | 网页界面的立绘和背景 | 忽略 |

## 台词样本

`DATA_PATH`（默认 `data/raw/train.jsonl`）每行是一组对话：一条用户消息加上角色的回复。行中如果有 `system` 消息，会被忽略。格式见上面英文部分的示例。

样本可以自己写，也可以从你自己的游戏中生成（见下一节）。准备好之后，运行下面的命令构建索引：

```bash
nenebot build-index
```

如果数据文件已经存在，服务首次启动时也会自动构建索引。没有实际内容的回复（如「……」「嗯」）会被当作噪声跳过。

## 从你自己的游戏中生成样本

`scripts/` 中的脚本可以把游戏剧本转换成台词样本。输入文件放在 `data/raw/jp_routes/*.ks.txt`，要求是 UTF-8 文本：每行日文的下一行是以 `;` 开头的中文译文（格式见上面英文部分的示例）。

1. 运行 `python scripts/extract_nene_ks.py`，把宁宁的每句台词与它的上一句配成一对。输出三个文件：
   - `data/raw/nene_ks_safe.jsonl`：可直接使用的台词对
   - `nene_ks_review.jsonl`：需要人工审核的台词对
   - `nene_ks_report.json`：统计摘要
2. 运行 `python scripts/build_nene_corpus.py`，对台词对进行过滤和去重，输出到 `data/processed/nene_merged_train.jsonl`。如果已有 `train.jsonl`，会一并合并进来。
3. 审核这个文件后，运行 `python scripts/promote_dataset.py`。它会把文件安装为 `data/raw/train.jsonl`，在 `data/backups/` 中备份旧数据集，并重建索引。
4. （可选）运行 `python scripts/evaluate_nene_quality.py`，质量报告会写入 `data/processed/nene_quality_report.md`。

## 立绘与背景

把立绘放在 `frontend/public/nene_sprite.png`，背景放在 `frontend/public/bg_room.png`。缺少这两个文件时，网页会显示渐变背景，并且不显示立绘。

## 部署

在本机构建的 Docker 镜像会包含你本地的 `data/raw/train.jsonl` 和立绘（如果存在），所以请不要公开这样的镜像。从公开仓库构建的部署（例如 Railway）两者都没有。如果想在部署中使用自己的数据，请从包含这些数据的私有仓库或私有镜像部署。
