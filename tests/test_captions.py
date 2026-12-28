import json
from pathlib import Path

import pytest

from speech_retrieval.captions import automatic_units, segment_payload
from speech_retrieval.text import join_text

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def test_manual_captions_become_complete_padded_sentences():
    segments = segment_payload(
        fixture("manual.json3"), video_id="manual-video", caption_kind="manual", video_duration=6
    )
    assert [segment.text for segment in segments] == [
        "Sí, la verdad es una buena idea.",
        "La verdad funciona muy bien.",
    ]
    assert segments[0].boundary_reason == "punctuation"
    assert segments[0].clip_start == 0.65
    assert segments[-1].clip_end == 5.65
    assert segments[0].quality_score > 0.8
    assert [(part.text, part.start, part.end) for part in segments[0].segments] == [
        ("Sí, la verdad", 1.0, 1.5),
        ("es una buena idea.", 1.5, 2.4),
    ]


def test_automatic_caption_tokens_are_timestamp_deduplicated():
    units = automatic_units(fixture("automatic.json3"))
    assert [unit.text for unit in units].count("Esto") == 1
    assert [unit.text for unit in units].count("funciona") == 1
    segments = segment_payload(
        fixture("automatic.json3"),
        video_id="auto-video",
        caption_kind="automatic",
        video_duration=5,
    )
    assert segments[0].text == "Esto funciona muy bien."
    assert segments[0].boundary_reason == "punctuation"
    assert [item.text for item in segments[0].segments] == ["Esto", "funciona", "muy", "bien."]
    assert [segments[0].text[item.char_start : item.char_end] for item in segments[0].segments] == [
        "Esto",
        "funciona",
        "muy",
        "bien.",
    ]
    assert [item.start for item in segments[0].segments] == [0.5, 0.85, 1.2, 1.5]
    assert segments[1].text == "Otra prueba"


def test_long_unpunctuated_caption_is_forced_to_split():
    payload = {
        "events": [
            {
                "tStartMs": index * 300,
                "dDurationMs": 300,
                "segs": [{"utf8": f" palabra{index}"}],
            }
            for index in range(40)
        ]
    }
    segments = segment_payload(payload, video_id="long", caption_kind="automatic")
    assert len(segments) >= 2
    assert segments[0].boundary_reason == "forced"
    assert segments[0].token_count == 32


def words(text, *, start=0.0, step=0.3):
    """Automatic captions with one unit per word. `|` is a pause of two seconds."""
    events, time = [], start
    for word in text.replace(">> ", ">>_").split():
        if word == "|":
            time += 2
            continue
        # YouTube puts the speaker sign and the word after it into one unit.
        segs = [{"utf8": word.replace("_", " ")}]
        events.append({"tStartMs": round(time * 1000), "dDurationMs": 300, "segs": segs})
        time += step
    return {"events": events}


def cut(text, language="es", kind="automatic", **options):
    """The passages, with every sentence alone unless a test asks for something else."""
    segments = segment_payload(
        words(text),
        video_id="v",
        source_language=language,
        caption_kind=kind,
        **{"join_below": 0, **options},
    )
    return [segment.text for segment in segments]


def lines(*texts):
    return {
        "events": [
            {"tStartMs": index * 2000, "dDurationMs": 1900, "segs": [{"utf8": text}]}
            for index, text in enumerate(texts)
        ]
    }


@pytest.mark.parametrize(
    ("language", "text"),
    [
        ("es", "Había anunciado el Dr. Ruckauf hace algunas semanas."),
        ("es", "Hoy viene El Sr. García con su hija."),
        ("es", "Hay frutas, p. ej. manzanas y peras."),
        ("en", "It was a cold night for Mr. Bulier and his wife."),
        ("en", "This is a classic Hunter S. Thompson story."),
        ("en", "The books of J. K. Rowling are long."),
        ("en", "We work in Chicago P.D. and stuff like that."),
        ("de", "Wir haben heute ca. 20 Stück verkauft."),
        ("de", "In Österreich, wir rüsten z.B. wahnsinnig auf."),
        ("de", "Die Kirche hat sich im 14. Jahrhundert gespalten."),
        ("tr", "Hatta o 10. yıl sonunda da vizeyi verdi."),
        ("ru", "Вы получите скидку 500 руб. на оформление карты."),
        ("pt", "Ô, Dr. Xavier está vindo para cá."),
        ("fr", "Je connais bien M. Dupont et sa femme."),
        ("es", "Cuesta 3.500 pesos en la tienda."),
    ],
)
def test_an_abbreviation_does_not_end_a_sentence(language, text):
    assert cut(text, language) == [text]


@pytest.mark.parametrize(
    ("language", "first", "second"),
    [
        ("es", "No.", "Mañana no puedo ir contigo."),
        ("es", "Tomo mucha vitamina C.", "Luego voy al trabajo."),
        ("es", "Es la mamá de Milo J.", "Entrevisté a su hermana ayer."),
        ("en", "We were at home in 2019.", "Then everything changed for us."),
        ("en", "risking the spread of covid 19.", "too many people are coming here"),
        ("fr", "Il en faut un tous les 3 m.", "Mais la pente compte aussi."),
        ("ru", "Там были магазины и т.д.", "Потом мы поехали домой."),
    ],
)
def test_a_real_end_stays_an_end(language, first, second):
    assert cut(f"{first} {second}", language) == [first, second]


def test_a_new_speaker_starts_a_new_passage_and_the_sign_goes():
    text = "So it's a really good way to >> Yeah, and you can trade it up."
    assert cut(text, "en") == ["So it's a really good way to", "Yeah, and you can trade it up."]
    segments = segment_payload(words(text), video_id="v", caption_kind="automatic")
    assert segments[0].boundary_reason == "speaker"
    assert segments[1].segments[0].text == "Yeah,"
    assert segments[1].segments[0].char_start == 0
    assert cut(">> Masz rację, to jest prawda.", "pl") == ["Masz rację, to jest prawda."]


def test_a_question_and_its_short_answer_stay_together():
    assert cut(">> Masz teraz trochę czasu? >> Nie.", "pl") == ["Masz teraz trochę czasu? >> Nie."]
    assert cut("How are you doing today? >> Good.", "en") == ["How are you doing today? >> Good."]
    long = ["Why did you move to the city?", "Because my sister was already living there."]
    assert cut(" >> ".join(long), "en") == long
    # Without a speaker sign nobody is known to answer, and after a pause it is no answer.
    assert cut("¿Tienes un poco de tiempo? No.") == ["¿Tienes un poco de tiempo?", "No."]
    assert len(cut("How are you doing today? | >> Good.", "en")) == 2


def passages(text, language="es"):
    """What the product makes of captions, without the model."""
    segments = segment_payload(
        words(text), video_id="v", source_language=language, caption_kind="automatic"
    )
    return [segment.text for segment in segments]


def test_the_product_joins_short_sentences_and_leaves_torn_off_ends_alone():
    assert passages("Hola. Me llamo Ana.") == ["Hola. Me llamo Ana."]
    long = "Vivo en una casa muy vieja con mi hermana."
    assert passages(f"{long} {long}") == [long, long]
    assert passages("palabra " * 32 + "y ya. Hola, buenos días.")[1:] == [
        "y ya.",
        "Hola, buenos días.",
    ]


def test_a_pause_inside_a_sentence_cuts_only_captions_without_punctuation():
    text = "Aquí en esta foto | estaba en el campo con mis abuelos"
    assert passages(text) == ["Aquí en esta foto", "estaba en el campo con mis abuelos"]
    assert passages(f"{text}.") == [f"{text}.".replace("| ", "")]
    # Creators of Chinese captions set marks as they like, so there a pause still counts.
    assert len(passages("我们明天去学校 | 旁边的图书馆。", "zh")) == 2


def test_a_silence_after_a_label_counts_also_where_pauses_do_not_cut():
    assert passages("[música] | Hola a todos mis amigos.") == ["Hola a todos mis amigos."]
    # The label does not hide the silence between two sentences either.
    assert passages("Muy bien. [música] | Hola a todos.") == ["Muy bien.", "Hola a todos."]


def test_short_sentences_are_joined_until_there_are_enough_words():
    text = "Hola. Me llamo Ana. Vivo en una casa muy vieja. Vale."
    assert cut(text) == ["Hola.", "Me llamo Ana.", "Vivo en una casa muy vieja.", "Vale."]
    # On to the next sentence until there are enough words, and the last one goes back.
    assert cut(text, join_below=8) == [text]
    assert cut("Vale. " + "palabra " * 24 + "fin.", join_below=8) == [
        "Vale.",
        "palabra " * 24 + "fin.",
    ]


def test_joining_stops_at_the_given_number_of_words():
    text = "Hola, buenos días. " + "palabra " * 13 + "fin."
    assert cut(text, join_below=8) == [text]
    assert len(cut(text, join_below=8, joined_words=17)) == 1
    assert len(cut(text, join_below=8, joined_words=16)) == 2


def test_the_torn_off_end_of_a_sentence_is_kept_out_of_the_next_passage():
    torn = "palabra " * 32 + "y ya. Hola, buenos días. Me llamo Ana."
    assert cut(torn, join_below=8, join_torn=True)[1:] == ["y ya. Hola, buenos días. Me llamo Ana."]
    assert cut(torn, join_below=8)[1:] == [
        "y ya.",
        "Hola, buenos días. Me llamo Ana.",
    ]
    whole = "Hola. Me llamo Ana."
    assert cut(whole, join_below=8) == [whole]


def test_short_sentences_are_not_joined_over_a_silence_or_another_speaker():
    assert cut("Muy bien. | Me llamo Ana.", join_below=8) == ["Muy bien.", "Me llamo Ana."]
    assert cut("Muy bien. >> Me llamo Ana.", join_below=8) == ["Muy bien.", "Me llamo Ana."]
    answered = "¿Cómo te llamas ahora? >> Me llamo Ana."
    assert cut(answered, join_below=8) == [answered]


def test_a_speaker_sign_inside_a_sentence_does_not_cut_it():
    text = "She could be with a 21 >> with like a 19-year-old."
    assert cut(text, "en") == [text]


def test_a_dash_is_a_speaker_only_in_creator_captions():
    exchange = lines("- ¿Vienes mañana conmigo al cine", "- No puedo porque trabajo hasta tarde")
    segments = segment_payload(exchange, video_id="v", caption_kind="manual")
    assert [segment.text for segment in segments] == [
        "- ¿Vienes mañana conmigo al cine",
        "- No puedo porque trabajo hasta tarde",
    ]
    text = "Первый бит - это очень мало, на улице сейчас -50 градусов."
    assert cut(text, "ru") == [text]


def test_a_dash_joins_only_the_word_it_belongs_to():
    assert join_text("бит -", "это мало") == "бит - это мало"
    assert join_text("a well-", "known story") == "a well-known story"


def test_sound_labels_stay_in_the_text_and_are_not_counted_as_words():
    for language, text in [
        ("es", "Pues [música] está triunfando en Madrid."),
        ("ru", "Один [музыка] бит это очень мало."),
        ("ko", "저는 [웃음] 한국어를 배우고 싶어요."),
    ]:
        (segment,) = segment_payload(
            words(text), video_id="v", source_language=language, caption_kind="automatic"
        )
        assert segment.text == text
        assert segment.has_sound_label
    (segment,) = segment_payload(words("Sí, ♪ claro."), video_id="v", caption_kind="automatic")
    assert (segment.token_count, segment.has_sound_label) == (2, True)


def test_a_censored_word_is_not_a_sound():
    (segment,) = segment_payload(
        {"events": [{"tStartMs": 0, "segs": [{"utf8": "what the [\xa0__\xa0] is this?"}]}]},
        video_id="v",
        caption_kind="automatic",
    )
    assert not segment.has_sound_label


def test_a_label_never_makes_a_clip_start_long_before_the_speech():
    assert cut("[música] | Hola a todos mis amigos.") == ["Hola a todos mis amigos."]
    assert cut("[risas] [música] [canto] Hola a todos.") == ["[canto] Hola a todos."]
    assert cut("[música] | [canto]") == []


def test_an_ellipsis_is_a_weak_end():
    (joined,) = segment_payload(
        lines("Quería decirte que…", "mañana no voy a poder ir."),
        video_id="v",
        caption_kind="manual",
    )
    assert joined.text == "Quería decirte que… mañana no voy a poder ir."
    segments = segment_payload(
        lines("Ich weiß wirklich nicht mehr...", "Aber morgen wird es besser sein."),
        video_id="v",
        caption_kind="manual",
        join_below=0,
    )
    assert [segment.boundary_reason for segment in segments] == ["ellipsis", "punctuation"]
    assert segments[0].boundary_confidence < 0.6


def creator(*events):
    """The sentences of creator captions, given as (start, end, text) in seconds."""
    payload = {
        "events": [
            {
                "tStartMs": round(start * 1000),
                "dDurationMs": round((end - start) * 1000),
                "segs": [{"utf8": text}],
            }
            for start, end, text in events
        ]
    }
    segments = segment_payload(
        payload, video_id="v", source_language="zh", caption_kind="manual", join_below=0
    )
    for segment in segments:
        for part in segment.segments:
            assert segment.text[part.char_start : part.char_end] == part.text
    return segments


def parts(segment):
    return [(part.start, part.end, part.text) for part in segment.segments]


def test_every_creator_line_keeps_its_time():
    (segment,) = creator((1, 2, "你看"), (2, 3.5, "用这个瓶子"), (4, 5, "很方便。"))
    assert segment.text == "你看 用这个瓶子 很方便。"
    # Nothing is lit between 3.5 and 4.
    assert parts(segment) == [(1, 2, "你看"), (2, 3.5, "用这个瓶子"), (4, 5, "很方便。")]
    (single,) = creator((1, 3, "今天天气很好。"))
    assert parts(single) == [(1, 3, "今天天气很好。")]


def test_a_creator_line_ends_when_the_next_one_starts():
    first, second = creator((1, 4, "我先切西红柿"), (3, 6, "再切奶酪。"), (5, 7, "然后放罗勒叶。"))
    assert parts(first) == [(1, 3, "我先切西红柿"), (3, 5, "再切奶酪。")]
    assert (first.end, second.start) == (5, 5)


def test_a_creator_line_added_later_is_put_in_its_place():
    (segment,) = creator((1, 2, "他说不是"), (4, 6, "总共几楼啊？"), (2.5, 3.5, "这是住宅"))
    assert segment.text == "他说不是 这是住宅 总共几楼啊？"
    assert (segment.start, segment.end) == (1, 6)


def test_a_note_shown_while_someone_speaks_is_left_out():
    (segment,) = creator((1, 2, "你看这进门"), (2, 4, "得蹲进去吧。"), (1, 3.5, "*本人身高1米8"))
    assert parts(segment) == [(1, 2, "你看这进门"), (2, 4, "得蹲进去吧。")]


def test_pinyin_rows_are_dropped():
    first, second = creator(
        (0, 2, "jiù zhège shì qìshuǐ\n就这个是汽水。"),
        (2, 3, "OK"),
        (3, 5, "这个是奶盖。\nzhège shì nǎigài"),
    )
    assert first.text == "就这个是汽水。"
    assert second.text == "OK 这个是奶盖。"


def test_a_latin_row_in_a_normal_track_stays():
    texts = ["OK\n我们走吧。", *["今天天气很好。"] * 9]
    segments = creator(*((index * 2, index * 2 + 2, text) for index, text in enumerate(texts)))
    assert segments[0].text == "OK 我们走吧。"


def test_an_emoji_marks_the_speaker_of_every_line():
    segments = creator(
        (0, 2, "🕺我们养成了一个坏习惯"),
        (2, 4, "🕺不用思考就会去做"),
        (4, 6, "💃那我们该怎么改变这个习惯呢？"),
        (6, 7, "🕺对。"),
    )
    assert [segment.text for segment in segments] == [
        "我们养成了一个坏习惯 不用思考就会去做",
        "那我们该怎么改变这个习惯呢？ >> 对。",
    ]
    assert segments[0].boundary_reason == "speaker"
    assert parts(segments[0])[0] == (0, 2, "我们养成了一个坏习惯")
