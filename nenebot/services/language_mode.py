"""Decides in which language to reply.

1. A request ("请用英文回复", "back to Chinese please") wins, and is remembered.
2. Otherwise the language that was requested before.
3. Otherwise the language of the message. Where that is unclear ("ok", "大丈夫"), the
   conversation so far decides, and at its start the character's language.

Naming a language is not a request yet ("我英语不好", "how do you say this in Japanese?"):
a clause has to end like one, and must not contain anything that points elsewhere.
"""

from __future__ import annotations

import re

from nenebot.locales import Language

_NAMES: dict[str, Language] = {
    **dict.fromkeys(("中文", "汉语", "漢語", "普通话", "普通話", "国语", "國語", "华语"), "zh"),
    **dict.fromkeys(("華語", "中国語", "chinese", "mandarin"), "zh"),
    **dict.fromkeys(("英文", "英语", "英語", "english"), "en"),
    **dict.fromkeys(("日文", "日语", "日語", "日本语", "日本語", "japanese"), "ja"),
}
# The patterns below refer to these parts as <name>; <L> is the name of a language.
_PARTS = {
    "L": f"(?P<name>{'|'.join(_NAMES)})",
    "zh_end": (
        "(?:就?(?:好不好|行不行|(?:[好行]|可以)不?)|也[好行]|即可|没关系|一[下次遍]|试试|看看"
        "|今[天晚]|求求?[你了]|[吧呗啦咯喽啰哦喔噢哟呀啊哈嘿嘻嘛来吗了]|笑死|hh+|w+|233+"
        "|谢谢|谢啦|拜托|please|pls|plz)*+"
    ),
    "en_lead": (
        "(?:(?:and|but|so|then|now|ok|okay|sorry|actually|nvm|never ?mind|wait|hey|hi|hello|yo|bro"
        "|oh|well|hm+|ugh|omg|yes|yeah|alright|please|pls|plz|kindly|just|only|always|go|start"
        "|for now|from (?:now|here) on(?: out)?) )*"
    ),
    # What comes before the verb of an English request: "ok now", "it would be nice if you could"
    "en_ask": (
        r"(?:.*\b(?:please|pls|plz|let's|lets|let us|wanna|how about|maybe|time to|i (?:want|need)"
        "|i(?:'?d| would) (?:rather|like)|if (?:you|we)|why don't (?:you|we)|do (?:you|u) mind"
        # not "why is your reply in Chinese?" and "your reply is in Chinese"
        "|(?<!is |as |re |id |do |es )your(?!.* (?:is|was|were) )|your best|everything"
        "|(?:can|could|would|will|shall|should) (?:you|u|we)"
        # The rest of it must not turn it into "please don't"
        r"|(?:you|u|we) (?:can|could|should|may|must)) (?:(?!(?:don'?t|do not|not|never)\b).)*"
        "|<en_lead>(?:(?:you|u) (?=(?:answer|reply|respond|write) ))?)"
    ),
    "en_talk": (
        "(?:(?:speak|talk|chat|repl|respon|answer|convers|continu|carr|keep|stick|switch"
        "|chang|return)[a-z]*|go|back|flip|set|say everything"
        r"|(?:re)?do (?:it|this|the next \w+)"
        "|start(?= (?:in|with|over|again|(?:a|the|our) (?:conv|chat)))"
        "|(?:writ|typ|text)(?:e|ing)?(?= (?:back |me |to me |only )*in ))"
    ),
    "en_end": (
        "(?: (?:only|please|pls|plz|thanks|thank you|thx|instead|again|ok|okay|then|too|tho|though"
        "|btw|already|any ?more|at all|shall we|(?:with|to|for|from) (?:me|us|you|each other)"
        r"|(?:for )?(?:now|today|tonight|this \w+|a (?:bit|while|change)"
        "|the (?:rest|remainder) of .*)|from (?:now|here)(?: on)?(?: out)?|going forward"
        "|(?:even )?(?:if|when|while|until)(?: .*)?))*+"
    ),
    "ja_only": "(?:だけ|のみ|オンリー|縛り|モード)?",
    "ja_talk": (
        "(?:話|はな|喋|しゃべ|答え|応え|返|回答|会話|続け|進め|相手|聞かせ|付き合|やり取り|やりとり|対応)"
    ),
    "ja_end": (
        # not 話しかけられて, 話してきて, 返しちゃって, 話しだして, 話せって: these tell a story
        "(?:(?<![れてき来])(?<![せれろゃ]っ|だし|出し|始め)て|お(?:願|ねが)い(?:します)?|よろしく"
        "|(?<=[話返な戻])そう?|ろう?|[よこお]う|ましょう?|(?<=[しみけめえ])よ|たい"
        "|(?:ません|ない)か|(?:て|で)?(?:(?:ください|下さい)(?:ませんか)?"
        "|くれ(?:る|ない|ます|ません|て(?=も?いい))?|もら(?:え(?:る|ない|ます|ません)?|って)"
        "|(?:いただ|頂)(?:け(?:る|ない|ます|ません)?|きたい|いて)|願えます"
        "|(?:ほ|欲)しい(?:ん(?:だ|です).{0,5})?|ちょうだい))"
        "(?:です|だ|でしょう|も?いい|っ?か|よろしく|お願い(?:します)?"
        "|(?:と|たら)(?:嬉し|うれし|助か|ありがた|幸).{1,6}|[ねよなぁのーぜや])*+"
    ),
}


def _patterns(*sources: str) -> list[re.Pattern[str]]:
    def expand(source: str) -> str:
        return re.sub(r"<(?!name)(\w+)>", lambda match: expand(_PARTS[match[1]]), source)

    return [re.compile(expand(source)) for source in sources]


# Matched against each clause of the message.
_REQUESTS = _patterns(
    # 接下来请用英语陪我聊吧 / 换回中文 / 英文回复就好 / 还是中文吧
    ".*(?:用|说|讲|来|拿|打|给我|回到?|返|继续|[换改切转变][^的]{0,2})<L>"
    "(?:[^的]{0,4}(?:(?:回|答|聊|谈|对话|交流|沟通|继续|听|理|互动).{0,3}"
    "|[说讲](?!谢)(?:话|给我听|下去)?))?<zh_end>",
    ".*[跟和陪]我.{0,3}[说讲用]<L>.{0,6}",
    ".*<L>(?:回[复答](?:我的?.{0,6})?|回[应我]|作答|交流|对话|(?:[跟和陪]我)?聊天?|沟通|继续|模式"
    "|为主|走起).{0,3}<zh_end>",
    "(?:.*(?:还是|就|不如|直接)|(?:那|请|你|咱们?|我们)*)<L>"
    "(?:吧|就[好行]|就可以|即可|please|pls|plz)<zh_end>",
    # could you answer in English from now on / speak English / English please
    r"<en_ask><en_talk>(?: [\w']+){0,5}? (?:in|into|to|using|with)(?: only| simple| simplified)?"
    " <L><en_end>",
    "<en_ask>(?:keep |back to )?(?:(?:speak|talk)(?:ing)?|us(?:e|ed|ing)|do)(?: only)? <L><en_end>",
    "<en_lead>(?:in )?<L> (?:only|please|pls|plz|instead|again|mode(?: on)?|time|to(?:day|night)"
    "|from (?:now|here|this) .*)<en_end>",
    "<en_lead>(?:only|just|now|from (?:now|here) on) (?:in |only )?<L><en_end>",
    # これからは日本語で話してください / 返事は英語でして / 日本語でお願い / 英語にして
    ".*<L><ja_only>(?:で|にて)(?:の|ご|お)?<ja_talk>(?!.{0,2}[るす][のんと]).{0,5}?<ja_end>",
    ".*(?:返[事信答]|から|今[日後]|次|やっぱり?|じゃあ?)は?<L>"
    "(?:<ja_only>で(?:し<ja_end>)?|だけ)[ねよなぁのー]*",
    ".*<L><ja_only>(?:で?お(?:願|ねが)い|がいい"
    "|で(?:頼[むみ]|よろ|どうぞ|いいよ|(?:いい|大丈夫|結構)です(?!か)|い[こき])).{0,8}",
    ".*(?<!は)<L><ja_only>でいい[やわ].{0,8}",
    # Only Japanese is asked for like this: 日本語で / 日本語でいい / 日本語で大丈夫
    ".*(?P<name>日本語)で(?:(?:いい|大丈夫|ok)(?!.*か).{0,8})?",
    ".*<L><ja_only>に(?:し|変え|切り[替換]え|切りかえ|戻[さしっそろ]?|変更し|設定し)<ja_end>",
    ".*<L>を?(?:使っ|話し|喋っ|しゃべっ)<ja_end>",
)
# Matched against the whole message, where the name of a language is enough.
_BARE_REQUESTS = _patterns(
    "(?:那|还是|就|请)*<L>(?!w)<zh_end>", "(?:in )?<L><en_end>", "<L><ja_only>で?[ねよな]?"
)
# "Can you speak ...?" and 日本語で書いて are requests only for the language they are written in.
_ABILITY = _patterns(
    "(?!.*[跟和陪]我).*[说讲会懂]<L>[吗么]",
    r".*\b(?:can|could|do) (?:you|u)(?: also| even| actually)? (?:speak|understand) <L>",
    r".*\b(?:say|repeat) (?:it|that|this)(?: \w+)? in <L><en_end>",
    ".*<L>[がはをで]?(?:話せ|喋れ|しゃべれ|でき|[分わ]か)(?:る|り?ます)か?.?",
    ".*<L>で.{0,5}(?:言っ|書い|教え|説明し)<ja_end>",
)
_STOP_REQUESTS = _patterns(
    ".*(?:(?<!特)别(?![人的])|(?<![要用说讲想])不[要用说讲想许准]|唔[好使想讲]|停止|禁止)"
    "[^背写交看听笑了啦]{0,5}?(?<![^回给]我)(?<!我的)<L>.{0,6}",
    "<en_ask>(?:that's |thats )?(?:stop|quit|drop|no more|enough|refrain from)"
    r"(?: (?!(?:my|at)(?! \w+ in)|stud)[\w']+){0,4}? <L><en_end>",
    # Not every "don't": I don't want to watch it in English, never learned English
    "<en_ask>(?:i (?=don'?t wan))?(?:don'?t(?! (?:you|u) )|do not|not|never)"
    r"(?: (?:\w+ly|always|ever|just|keep|try\w*|want|wanna|you|u|to|do|in|with|the|any|more))*"
    "(?: (?:<en_talk>|(?:writ|typ|text|messag|say|send|give|us[ei]|hear|mix|start|practi)[a-z]*)"
    r"(?: [\w']+){0,4}?)? <L><en_end>",
    ".*もう<L>は?いい[やかわよっ].{0,6}",
    ".*<L>(?:ばっかり|ばかり)?.{0,8}?(?:(?:やめ|止め)(?:て|よう?|ましょう|ないか)|禁止|控え|もういい"
    "|(?<!気にし)なくても?いい|なしで|ナシ|はng|ストップ|いらない|要らない|(?<!で)結構です"
    "|(?:使わ|なら|話さ|話しかけ|返さ|答え|喋ら|しゃべら|(?<!気に)し)ないで).{0,10}",
)
# These show that a clause is about something else.
_NOT_A_REQUEST_RE = re.compile(
    # Skills (識 and 唔识 are Cantonese), lessons, translation, other people, other times
    r"[不没]会|会[说讲用](?!.{2,3}[吗么])|識|唔识|学|教(?!え)|考|课|演讲|翻译|意思|难|喜欢|好听|过$"
    r"|老[师板外]|同事|朋友|室友|客[服户]|[爸妈]|儿子|女儿|公司|要求|[他她它]|人|字幕"
    r"|在家|开会|如果|昨天|以前|从小|经常|[突居竟]然|又|刚|干嘛|哪|谁|[为干]啥"
    # 生日快乐用日语咋说, but not 不管怎样都说日语
    r"|^(?!.*(?:不管|无论|都行)).*(?:什么|啥时|[咋怎](?!么?样$))"
    # 生日快樂用日文點講, but not 快點講英文
    r"|點[解样]|(?:^|[文语語])點讲"
    # 我每天都说英语, but not 我还是用英语
    r"|^我(?!们|哋|还是[不先]?[用说讲打换]|[看听]不|.*[你别吧想要望])"
    # 你平时用英语聊天吗, but not 能说中文吗
    r"|^(?!.*(?:别|不[要用说讲想]|可以|[能便意想].*吗|[说讲会懂].{2,3}吗$))"
    r".*(?:(?<![好行你求])[了吗]|不懂)$"
    # My day and my things: 上班天天用英语, but not 打完游戏陪我讲英文, and not in Japanese
    r"|^(?!.*[你咱吧陪别请扮ぁ-ん]).*(?:^[在去](?!.*(?:[接之前后聊]|对话|回[答复]))|上班|工作|面试"
    r"|旅[行游]|出[国國差]|[友店员]|手机|游戏|软[件体]|(?<!敢)不敢|不太(?!懂)|不习惯)"
    r"|\b(?:how (?:do|to|would)|what|translate|learn|teach\w*|said|he|she|they|him|her|them"
    r"|people|everyone|friends?|boss|(?:to|wanna) be able|if you don't (?!mind))\b"
    r"|なんて|何て|どう(?!ぞ)|意味|訳|勉強|授業|先生|友達|彼|みんな"
    # この文章を英語にして, but not この会話を英語にして
    r"|って(?:言|英|中|日)|[こそ](?:れを?|の.+[^話事信答]を)(?:英|日本|中国)語に"
)

# With what follows directly, such as 用日语怎么说 or を英語にして
_QUOTE_RE = re.compile(r"(?:「.*?」|『.*?』|“.*?”|\"[^\"]*\"|《.*?》)[^\s,.!?，。！？、]*")
_CLAUSE_END_RE = re.compile(
    r"[^\w '、]+|(?<!て)、|(?<=[吧吗])|(?<=[いうくすつぬむるただ])から"
    # Many people separate clauses with a space in Chinese, and with nothing in English.
    r"|(?<![a-z']) +(?![a-z'])| (?:and|so(?! kind)|then|because|cause|cuz) "
    r"| but (?!not (?:in )?(?:english|japanese|chinese))| (?=(?:i|im|i'm|i'll|i'd|its|it's) )"
    r"|(?<![a-z'])(?:a?(?:ha|he){2,}h?|lo+l+|lmf?ao+|xd+)(?![a-z'])|(?<=[ぁ-ん])[笑wｗ]+(?!\w)"
)
# "Could you speak Japanese, please?" is one clause.
_PLEASE_RE = re.compile(r"[,，、 ]+(?=(?:please|pls|plz|拜托)\W*$)")
# The traditional characters that the patterns contain, except in names of languages.
_SIMPLIFIED = str.maketrans(
    "說講話談聽換轉變給來對應複復覆動寫遊戲軟機繼續溝還們為試嗎麼唄請謝託別許會學課開沒關係幹師闆媽兒戶從經剛譯誰難歡過無論樣甚員體囉習慣時後喲嘍",
    "说讲话谈听换转变给来对应复复复动写游戏软机继续沟还们为试吗么呗请谢托别许会学课开没关系干师板妈儿户从经刚译谁难欢过无论样什员体啰习惯时后哟喽",
)
_URL_RE = re.compile(r"https?://\S+")
# A single kana between other characters is part of a kaomoji, such as ヽ(・∀・)ノ.
_KANA_RE = re.compile(
    r"[\u3041-\u30fa](?=[\u3041-\u30fc\u3400-\u9fff])"
    r"|(?<=[\u3041-\u30fc\u3400-\u9fff])[\u3041-\u30fa]"
)
_HAN_RE = re.compile(r"[\u3400-\u9fff]")
# Not in Japanese, except in 怪我, 我々, 我が, 我慢 and 早上がり.
_CHINESE_RE = re.compile("(?<!怪)我(?![々が慢])|很|早上(?!が)|[今明昨]天")
_WORD_RE = re.compile(r"[a-z]+(?:'[a-z]+)?", re.IGNORECASE)
_ENGLISH_ENDS_RE = re.compile(r"\W*[a-z].*[a-z]\W*", re.IGNORECASE | re.DOTALL)


def resolve_reply_language(
    query: str,
    *,
    default: Language = "zh",
    stored_preference: Language | None = None,
    history: list[dict[str, str]] | None = None,
) -> tuple[Language, bool]:
    """Return the reply language, and whether this message asks for it.

    `default` is the character's language.
    """
    messages = [m["content"] for m in history or [] if m["role"] == "user"]
    written_in = _written_in([*messages, query], default)
    others = (stored_preference or written_in, written_in, default)
    requested = _requested_language(query, written_in, others)
    return requested or stored_preference or written_in, requested is not None


def _requested_language(
    query: str, written_in: Language, others: tuple[Language, ...]
) -> Language | None:
    """Return the language the message asks for, if it does.

    When it only declines one, that is the first of the `others` that is left.
    """
    query = _QUOTE_RE.sub("x", query).lower().replace("’", "'")
    query = re.sub(r"\bw(?:/ ?| )(?=[a-z])", "with ", query)  # talk w me in Japanese
    # 英語で話さない？, but not 英語で話すの難しくない？
    query = re.sub("(?<![くてとれゃ])(ない|ません)(?=[〜～ー]*[?？])", r"\1か", query)
    if not _KANA_RE.search(query):  # Japanese uses some of these characters, too
        query = query.translate(_SIMPLIFIED)
    requested: list[Language] = []
    declined: list[Language] = []
    ability: list[Language] = []
    for clause in map(_drop_spaces, _CLAUSE_END_RE.split(_PLEASE_RE.sub(" ", query))):
        # 英語の勉強中なので英語で話して: what comes before なので is only the reason.
        point = re.sub("^.*(?:ので|のために?|けど|[すん]が)(?=.)", "", clause)
        # Longer clauses are hardly requests, and could keep the patterns busy.
        if len(clause) > 200 or _NOT_A_REQUEST_RE.search(point):
            continue
        # One clause can do both: 别说英语了说中文
        if language := _find(_STOP_REQUESTS, clause):
            declined.append(language)
        if language := _find(_ABILITY, clause):
            ability.append(language)
        elif language := _find(_REQUESTS, clause):
            requested.append(language)
    # "Stop speaking English, I don't understand it when you speak English"
    if wanted := [language for language in requested if language not in declined]:
        return wanted[0]
    if declined:
        return next((language for language in others if language not in declined), None)
    if written_in in ability:
        return written_in
    return _find(_BARE_REQUESTS, _drop_spaces(_CLAUSE_END_RE.sub(" ", query)))


def _drop_spaces(text: str) -> str:
    """Keep one space between Latin words, and none elsewhere."""
    return re.sub(r"(?<![a-z']) | (?![a-z'])", "", " ".join(text.split()))


def _find(patterns: list[re.Pattern[str]], text: str) -> Language | None:
    """Return the language named by the first pattern that matches the whole text."""
    for pattern in patterns:
        if match := pattern.fullmatch(text):
            return _NAMES[match["name"]]
    return None


def _written_in(messages: list[str], default: Language) -> Language:
    """Return the language the user writes in, going through their messages in order."""
    language = default
    for message in messages:
        possible = possible_languages(message)
        if language not in possible:
            language = possible[0]
    return language


def possible_languages(text: str) -> tuple[Language, ...]:
    """Return the languages the text may be written in, the most likely one first."""
    text = _URL_RE.sub(" ", text)
    words, kana, han = _WORD_RE.findall(text), _KANA_RE.findall(text), _HAN_RE.findall(text)
    if len(words) > 2 and (len(words) > len(kana + han) or _ENGLISH_ENDS_RE.fullmatch(text)):
        return ("en",)
    # Japanese does not use characters such as 你, 吗 and 谢
    chinese = _CHINESE_RE.search(text) or any(not c.encode("shift_jis", "ignore") for c in han)
    if kana and not (chinese and len(han) >= len(kana)):
        return ("ja",)
    if chinese or len(han) > 7:  # Japanese seldom goes that far without kana
        return ("zh",)
    if han:
        return ("zh", "ja")  # "大丈夫", "了解"
    return ("en", "zh", "ja")  # "ok", "hello", an emoji
