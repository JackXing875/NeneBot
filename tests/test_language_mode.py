from __future__ import annotations

import pytest

from nenebot.services.language_mode import resolve_reply_language


@pytest.mark.parametrize(
    ("query", "language"),
    [
        ("请用英文回复", "en"),
        ("我中文看得慢，接下来用英语陪我聊吧", "en"),
        ("换成日语试试", "ja"),
        ("还是说中文吧", "zh"),
        ("能说中文吗", "zh"),
        ("你会说中文吗？", "zh"),
        ("可以换成英文吗", "en"),
        ("你可以直接跟我讲日语的", "ja"),
        ("以后讲日语吧我想练练", "ja"),
        ("刚下班好累 以后都用日语回我吧 我想练练", "ja"),
        ("英文回复就好", "en"),
        ("算了还是英文吧", "en"),
        ("我还是用英语", "en"),
        ("要不你直接英语跟我聊", "en"),
        ("咱们接下来用英文聊天怎么样", "en"),
        ("那就英文", "en"),
        ("英语", "en"),
        ("請講英文", "en"),
        ("可以都用英文回覆我嗎？", "en"),
        ("没啥事陪我用英语聊聊", "en"),
        ("不管怎样都说日语", "ja"),
        ("快點講英文", "en"),
        ("我們用英文聊怎樣", "en"),
        ("打完遊戲陪我講英文", "en"),
        ("用英语跟我聊吧，别嫌弃我英语差", "en"),
        ("别闹了说中文", "zh"),
        ("说日语hhh", "ja"),
        ("那我們講英文囉", "en"),
        ("那講英文喲", "en"),
        ("英文嘍", "en"),
        ("在這以後都用英文", "en"),
        ("還是講華語吧", "zh"),
        ("请用英文回答我的问题", "en"),
        ("sorry, could you answer me in English from now on?", "en"),
        ("let's switch back to Chinese", "zh"),
        ("my boss is asleep but can you talk to me in Japanese even when I use English", "ja"),
        ("I would like you to speak Japanese", "ja"),
        ("can you switch to Chinese i need the practice", "zh"),
        ("What? English please!", "en"),
        ("answer in Japanese haha", "ja"),
        ("ok start speaking Japanese", "ja"),
        ("ok then, only Japanese", "ja"),
        ("in English?", "en"),
        ("Do you speak English?", "en"),
        ("can you speak Japanese w me", "ja"),
        ("I'm learning Japanese so speak Japanese with me", "ja"),
        ("let's start with Japanese", "ja"),
        ("I study Japanese can you speak Japanese with me", "ja"),
        ("never mind go back to English", "en"),
        ("id like to talk in Japanese", "ja"),
        ("hi speak Japanese", "ja"),
        ("これからは日本語で話してください", "ja"),
        ("返事は英語でして", "en"),
        ("今日は英語だけね", "en"),
        ("勉強したいから英語で話して", "en"),
        ("英語でどうぞ", "en"),
        ("やっぱり英語でいいや", "en"),
        ("英語で話してよw", "en"),
        ("英語にして笑", "en"),
        ("英語で話さない？練習したくて", "en"),
        ("ごめん、読めないから英語にしてくれる？", "en"),
        ("英語を使ってください", "en"),
        ("英語で", "en"),
        ("ごめん、日本語で", "ja"),
        ("日本語でおねがいします", "ja"),
        ("日本語話せますか？", "ja"),
        ("別に英語でいいよ", "en"),
        ("英語で返してくれていいよ", "en"),
        ("いきなりすみませんが英語でお願いできますか", "en"),
        ("申し訳ないですが英語でお願いします", "en"),
        ("英語で話してほしいんだけど", "en"),
        ("英語で返信お願いします", "en"),
        ("日本語で結構です", "ja"),
        ("日本語で言ってw", "ja"),
        ("日本語やめて英語にして", "en"),
        ("英語で話してもらえたら嬉しいな", "en"),
        ("英語で話そうぜ", "en"),
        ("よかったら英語で話しません？", "en"),
        ("英語で話してｗ", "en"),
        # What the message asks for counts more than what it wonders about or declines
        ("Can you speak Japanese? If so, please reply in Japanese", "ja"),
        ("Could you speak Japanese, please?", "ja"),
        ("Can you say that in English?", "en"),
        ("别说英语了，换日语吧", "ja"),
        ("日本語はもうやめて。中国語で話してほしいな", "zh"),
    ],
)
def test_a_request_is_followed_and_remembered(query, language) -> None:
    assert resolve_reply_language(query) == (language, True)


@pytest.mark.parametrize(
    ("query", "language"),
    [
        ("我英语不好", "zh"),
        ("我平时工作都用英语", "zh"),
        ("你干嘛说日语", "zh"),
        ("你会说日语吗？", "zh"),
        ("你平时用英语聊天吗", "zh"),
        ("电影后半段变成日语了", "zh"),
        ("你能说日语吗？拜托告诉我", "zh"),
        ("今天考数学、英语、物理", "zh"),
        ("别笑我的破英语", "zh"),
        ("用日语“早上好”怎么说", "zh"),
        ("我不会跟你说英语", "zh"),
        ("你们用英语聊过", "zh"),
        ("生日快乐用日语咋说", "zh"),
        ("生日快樂用日文點講", "zh"),
        ("你说英语我听不懂", "zh"),
        ("用日语介绍一下你自己", "zh"),
        ("用日语说句晚安嘛", "zh"),
        ("我们老师上课只能说英语", "zh"),
        ("别人都说英语", "zh"),
        ("特别喜欢日语", "zh"),
        ("今天開會都講英文", "zh"),
        ("终于不用写日语作业了", "zh"),
        ("這個遊戲可以換成英文嗎", "zh"),
        ("我每天都说英语", "zh"),
        ("我还是很少说英语", "zh"),
        ("上班天天用英语", "zh"),
        ("面试官上来就英语跟我聊", "zh"),
        ("口语太差，不敢说英语", "zh"),
        ("你居然用日语回我", "zh"),
        ("這個軟體可以改成英文嗎", "zh"),
        ("還不習慣講英文", "zh"),
        ("唔识讲英文", "zh"),
        ("啥時講英文", "zh"),
        ("啊" * 200 + "请用英文回复", "zh"),  # matching long clauses could take too long
        ("I don't speak Chinese", "en"),
        ("No Chinese today", "en"),
        ("Do you speak Japanese?", "en"),
        ("Can you speak Japanese? Please tell me!", "en"),
        ("Say good night in Japanese please", "en"),
        ("Can you say that in Japanese?", "en"),
        ("This song is not in English", "en"),
        ("My grandma does not speak Japanese", "en"),
        ("What is the Japanese word for rain?", "en"),
        ("My friend switched to Chinese halfway through", "en"),
        ("I want to start watching anime in Japanese", "en"),
        ("why is your reply in Chinese?", "en"),
        ("your reply was in Chinese", "en"),
        ("I want to be able to speak Japanese", "en"),
        ("please show me how to speak Japanese", "en"),
        ("please tell me if you don't speak Japanese", "en"),
        ('how would you say "please speak Japanese" in Chinese', "en"),
        ("英語の宿題が終わらない", "ja"),
        ("次は英語", "ja"),
        ("「明日休みます」を英語にして", "ja"),
        ("お店で英語で話して、緊張した", "ja"),
        ("店員さんが急に英語で話し始めて", "ja"),
        ("知らない人が英語で話しかけてきて", "ja"),
        ("英語、結構上手ですね", "ja"),
        ("英語で話すの緊張しない？", "ja"),
        ("英語で話せなくない？", "ja"),
        ("ありがとうって英語でお願い", "ja"),
        ("なんか英語で話してない？", "ja"),
        ("今日コンビニで英語で話しかけられてw", "ja"),
        ("第二外国語は中国語でいいや", "ja"),
        ("英語w", "ja"),
        ("もうすぐ英語で話せそう", "ja"),
        ("この文章を英語にしてもらえますか", "ja"),
    ],
)
def test_naming_a_language_is_not_a_request(query, language) -> None:
    assert resolve_reply_language(query, default=language) == (language, False)


def test_a_requested_language_stays_until_another_is_requested() -> None:
    assert resolve_reply_language("谢谢", stored_preference="en") == ("en", False)
    assert resolve_reply_language("我英语不好", stored_preference="en") == ("en", False)
    assert resolve_reply_language("别说日语", stored_preference="en") == ("en", True)
    assert resolve_reply_language("换回中文", stored_preference="en") == ("zh", True)


@pytest.mark.parametrize(
    ("query", "default", "language"),
    [
        ("不用说英语了", "zh", "zh"),
        ("唔好講英文", "zh", "zh"),
        ("别说英语了，用英语聊好累", "zh", "zh"),
        ("别说英语我听不懂", "zh", "zh"),
        ("别一直跟我说英语", "zh", "zh"),
        ("今天不太想讲英语，换中文", "zh", "zh"),
        ("please stop speaking English", "zh", "zh"),  # the character's language is left
        ("stop w the English", "zh", "zh"),
        ("ok no more English", "ja", "ja"),
        ("I don't want to speak English anymore", "ja", "ja"),
        ("英語はもうやめて", "zh", "ja"),
        ("急に英語で話さないでw", "zh", "ja"),
        ("もう英語はいいや", "zh", "ja"),
        ("英語で話すのはやめていただけますか", "zh", "ja"),
    ],
)
def test_a_language_can_be_declined(query, default, language) -> None:
    decision = resolve_reply_language(query, default=default, stored_preference="en")

    assert decision == (language, True)


@pytest.mark.parametrize(
    ("default", "query", "expected"),
    [
        ("zh", "How was your day?", "en"),
        ("zh", "Please don't mind my bad English", "en"),
        ("zh", "Don't you speak English?", "en"),
        ("zh", "I don't want to study English today", "en"),
        ("zh", "don't u speak English", "en"),
        ("zh", "I don't wanna watch it in English", "en"),
        ("zh", "It's out in Japanese but not in English", "en"),
        ("zh", "今日は少し疲れました", "ja"),
        ("zh", "日本語が下手でも気にしないで", "ja"),
        ("zh", "日本語の間違いは気にしなくていいよ", "ja"),
        ("zh", "我用Visual Studio Code写代码", "zh"),
        ("zh", "ありがとう是什么意思", "zh"),
        ("zh", "What does ありがとう mean?", "en"),
        ("ja", "今天好累", "zh"),
        ("ja", "你今天过得怎么样？", "zh"),
        ("ja", "周末一起去爬山好不好", "zh"),
        ("en", "你好", "zh"),
        ("zh", "我慢する", "ja"),
        ("zh", "今日は早上がり", "ja"),
        ("zh", "具体的には？", "ja"),
        # Unclear at the start of a conversation: the character's language
        ("zh", "hello", "zh"),
        ("ja", "hello", "ja"),
        ("ja", "大丈夫", "ja"),
        ("zh", "https://github.com/JackXing875/NeneBot", "zh"),
        ("zh", "(っ °Д °;)っ", "zh"),
    ],
)
def test_the_reply_follows_the_language_of_the_message(default, query, expected) -> None:
    assert resolve_reply_language(query, default=default) == (expected, False)


@pytest.mark.parametrize(
    ("earlier", "query", "expected"),
    [
        ("How was your day?", "lol", "en"),
        ("今日は少し疲れました", "了解", "ja"),
        ("今日は少し疲れました", "你好", "zh"),
    ],
)
def test_an_unclear_message_keeps_the_language_of_the_conversation(
    earlier, query, expected
) -> None:
    history = [{"role": "user", "content": earlier}, {"role": "assistant", "content": "……"}]

    assert resolve_reply_language(query, history=history) == (expected, False)


@pytest.mark.parametrize(
    ("clause", "words"),
    [
        ("你{}说英语", "会 識 学 教 考 课 演讲 翻译 意思 难 喜欢 好听 老外 同事 朋友 室友 客户"),
        ("你{}说英语", "妈 儿子 女儿 公司 要求 他 字幕 在家 如果 昨天 以前 从小 经常 又 刚 哪 谁"),
        ("你{}说英语", "为啥 干啥 什么 啥时 點解 點样 老师 老板 客服 爸 她 它 突然 竟然"),
        ("{}都说英语", "工作 旅行 旅游 出国 出差 店员 手机"),
        ("{}英語で話して", "なんて 何て どう 意味 訳 勉強 授業 先生 友達 彼 みんな"),
        ("maybe {} should speak English", "what translate learn teach said he she they him her"),
        ("maybe {} should speak English", "them people everyone friends boss"),
        ("how {} you say please speak English", "do would"),
    ],
)
def test_a_clause_about_something_else_is_not_a_request(clause, words) -> None:
    for word in words.split():
        assert not resolve_reply_language(clause.format(word))[1], word
