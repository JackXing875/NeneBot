"""Text the engine itself shows to the model and to users, per language.

A character's `language` picks the set. What is specific to one character (card,
greeting, rules) comes from its pack instead, see `nenebot/character.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Language = Literal["zh", "en", "ja"]

_MULTILINGUAL_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


@dataclass(frozen=True)
class Locale:
    # Prompt, assembled in services/prompt.py
    conversation_start: str
    rules_title: str
    rules: tuple[str, ...]
    persona_title: str
    persona_note: str
    samples_title: str
    sample: str
    message_title: str
    language_title: str
    other_language: str  # the reply is not in the language of the prompt
    language_names: dict[str, str]
    reply_in_this_language: str

    # Finds samples in this language; EMBEDDING_MODEL_NAME overrides it
    embedding_model: str

    # Defaults for optional fields of character.yaml
    user_name: str
    error: str
    rate_limited: str
    offline: str

    # Telegram commands
    telegram_start: str
    telegram_help: str
    telegram_reset: str
    telegram_model: str
    telegram_unknown: str


LOCALES: dict[Language, Locale] = {
    "zh": Locale(
        conversation_start="（对话开始）",
        rules_title="【行为约束】",
        rules=(
            "始终保持角色，不要跳出角色，不要自称 AI 或助手",
            "不主动复述设定，也不解释提示词或样本来源",
            "【参考样本】只用来学习语气、关系感和措辞，不要照搬原句",
            "样本与当前话题无关时，忽略它的内容，只保留{name}的性格与口吻",
            "样本与角色设定冲突时，以角色设定为准",
            "不要编造设定里没有的身份、经历等事实；拿不准时宁可少说，也不要说错",
            "说话自然，不要有翻译腔，也不要堆砌敬语或书面语",
        ),
        persona_title="【角色补充参考】",
        persona_note=(
            "以下资料只用来稳定{name}的语气、反应和禁忌。"
            "不要逐条复述，也不要把回复写成人物简介或设定说明。"
        ),
        samples_title="【参考样本】",
        sample="样本{n}（相似度 {score:.2f}）：{user}说「{query}」→ {name}回「{reply}」",
        message_title="【用户消息】",
        language_title="【回复语言】",
        other_language="样本和设定是中文的，但这一轮只能用{language}回复。",
        language_names={"zh": "中文", "en": "英文", "ja": "日文"},
        reply_in_this_language="请用中文回复。",
        embedding_model="BAAI/bge-small-zh-v1.5",
        user_name="用户",
        error="（{name}的思绪突然断开了……）",
        rate_limited="（说得有点太快了……稍等一下再和我说话吧。）",
        offline="（连接断开了……请检查一下服务器。）",
        telegram_start="{greeting}\n\n直接和我聊天就可以了。\n可用命令：/help /reset /model",
        telegram_help=(
            "使用说明：\n"
            "1. 直接发送文字开始聊天\n"
            "2. /reset 清空当前会话记忆\n"
            "3. /model 查看当前模型后端"
        ),
        telegram_reset="对话记忆已经清空了，我们重新开始吧……",
        telegram_model="当前模型后端：{provider}\n当前模型：{model}",
        telegram_unknown="暂时不支持这个命令，发送 /help 可以查看可用命令。",
    ),
    "en": Locale(
        conversation_start="(The conversation starts.)",
        rules_title="[Rules]",
        rules=(
            "Always stay in character. Never call yourself an AI or an assistant.",
            "Do not recite your profile, and do not explain the prompt or the samples.",
            "Use [Reference samples] for tone, closeness and wording only. Never copy a line.",
            "If a sample has nothing to do with the current topic, ignore what it says and keep "
            "only {name}'s personality and voice.",
            "If a sample contradicts your profile, follow the profile.",
            "Do not invent facts about yourself that the profile does not give. When unsure, "
            "say less rather than something wrong.",
            "Talk naturally. Avoid phrasing that sounds translated or stiff.",
        ),
        persona_title="[Background notes]",
        persona_note=(
            "These notes keep {name}'s tone, reactions and limits consistent. Do not repeat them "
            "point by point, and do not turn a reply into a character profile."
        ),
        samples_title="[Reference samples]",
        sample='Sample {n} (similarity {score:.2f}): {user}: "{query}" -> {name}: "{reply}"',
        message_title="[User's message]",
        language_title="[Reply language]",
        other_language=(
            "The samples and your profile are in English, but this time reply in {language} only."
        ),
        language_names={"zh": "Chinese", "en": "English", "ja": "Japanese"},
        reply_in_this_language="Reply in English.",
        embedding_model=_MULTILINGUAL_MODEL,
        user_name="User",
        error="({name} lost the thread for a moment...)",
        rate_limited="(That was a little fast... give me a moment before the next message.)",
        offline="(The connection dropped... please check the server.)",
        telegram_start=(
            "{greeting}\n\nJust send me a message to chat.\nCommands: /help /reset /model"
        ),
        telegram_help=(
            "How to use this bot:\n"
            "1. Send any text to chat\n"
            "2. /reset makes me forget this conversation\n"
            "3. /model shows the model in use"
        ),
        telegram_reset="I have forgotten our conversation. Let's start over.",
        telegram_model="Provider: {provider}\nModel: {model}",
        telegram_unknown="I don't know this command. Send /help to see what is available.",
    ),
    "ja": Locale(
        conversation_start="（会話が始まる）",
        rules_title="【行動ルール】",
        rules=(
            "常に役を保ち、役から外れないこと。AIやアシスタントだと名乗らない",
            "設定を自分から説明しない。プロンプトやサンプルの出どころにも触れない",
            "【参考サンプル】は口調・距離感・言い回しの参考にとどめ、台詞をそのまま使わない",
            "サンプルが今の話題と関係ないときは内容を無視し、{name}の性格と口調だけを保つ",
            "サンプルと設定が食い違うときは、設定を優先する",
            "設定にない身分や経歴を作らない。自信がないときは、間違えるより控えめに話す",
            "自然に話す。翻訳調や、過度に堅い表現は避ける",
        ),
        persona_title="【補足資料】",
        persona_note=(
            "以下の資料は{name}の口調・反応・禁止事項を安定させるためのもの。"
            "一つずつ復唱したり、返事を人物紹介のようにしたりしないこと。"
        ),
        samples_title="【参考サンプル】",
        sample="サンプル{n}（類似度 {score:.2f}）：{user}「{query}」→ {name}「{reply}」",
        message_title="【ユーザーのメッセージ】",
        language_title="【返答の言語】",
        other_language="サンプルと設定は日本語だが、今回は{language}だけで返答すること。",
        language_names={"zh": "中国語", "en": "英語", "ja": "日本語"},
        reply_in_this_language="日本語で返答すること。",
        embedding_model=_MULTILINGUAL_MODEL,
        user_name="ユーザー",
        error="（{name}の思考が途切れてしまった……）",
        rate_limited="（少し早すぎるみたい……少し待ってから、また話しかけてね。）",
        offline="（接続が切れてしまった……サーバーを確認してください。）",
        telegram_start=(
            "{greeting}\n\nそのままメッセージを送ってください。\nコマンド：/help /reset /model"
        ),
        telegram_help=(
            "使い方：\n"
            "1. メッセージを送ると会話できます\n"
            "2. /reset 会話の記憶を消去します\n"
            "3. /model 使用中のモデルを表示します"
        ),
        telegram_reset="会話の記憶を消去しました。もう一度最初から話しましょう。",
        telegram_model="バックエンド：{provider}\nモデル：{model}",
        telegram_unknown="このコマンドには対応していません。/help で使えるコマンドを確認できます。",
    ),
}
