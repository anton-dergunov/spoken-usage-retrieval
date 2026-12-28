"""Finding a word in the languages that need more than a split on spaces."""

import json
import unicodedata

import pytest
from test_index_search_api import add_video

from speech_retrieval import analysis as analyzers
from speech_retrieval.analysis import UnsupportedAnalysisError, clear_analyzer_cache
from speech_retrieval.captions import segment_payload
from speech_retrieval.identity import track_id, video_key
from speech_retrieval.indexing import build_index
from speech_retrieval.search import Corpus, SearchError
from speech_retrieval.text import (
    ends_sentence,
    join_text,
    normalize_token,
    tokens_with_spans,
    word_count,
)


@pytest.fixture(autouse=True)
def no_stanza(monkeypatch):
    def unavailable(*_):
        raise UnsupportedAnalysisError("No local model")

    monkeypatch.setattr(analyzers, "StanzaAnalyzer", unavailable)
    clear_analyzer_cache()
    yield
    clear_analyzer_cache()


@pytest.fixture
def no_word_analyzers(monkeypatch):
    monkeypatch.setattr(analyzers, "_LANGUAGE_ANALYZERS", {})
    clear_analyzer_cache()


def corpus_of(tmp_path, language, *sentences):
    """An index with one passage per sentence, each a minute after the last."""
    import hashlib

    add_video(tmp_path, "video", "Channel", language=language)
    stable = video_key("youtube", language, "video")
    folder = (
        tmp_path / "raw" / "corpora" / language / stable / track_id(stable, "automatic", language)
    )
    events = [
        {"tStartMs": index * 60_000, "dDurationMs": 3_000, "segs": [{"utf8": text}]}
        for index, text in enumerate(sentences)
    ]
    payload = json.dumps({"events": events}, ensure_ascii=False).encode()
    (folder / "subtitles.raw.json3").write_bytes(payload)
    metadata = json.loads((folder / "metadata.json").read_text())
    metadata |= {"content_sha256": hashlib.sha256(payload).hexdigest(), "duration": 100_000}
    (folder / "metadata.json").write_text(json.dumps(metadata))
    build_index(data_dir=tmp_path)
    return Corpus(tmp_path)


def matched(corpus, query, language, **options):
    results = corpus.search(query, source_language=language, **options)["results"]
    for row in results:
        span = row["match"]
        assert row["sentence"][span["char_start"] : span["char_end"]] == span["text"]
    return [row["match"]["text"] for row in results]


@pytest.mark.parametrize(
    ("language", "sentence", "query", "expected"),
    [
        ("zh", "我昨天去图书馆借书，图书馆很大。", "图书馆", "图书馆"),
        ("zh", "墙上有一幅画。", "墙", "墙"),  # jieba has 墙上 as one word
        ("zh", "我昨天去圖書館借書。", "图书馆", "圖書館"),
        ("zh", "我昨天去图书馆借书。", "圖書館", "图书馆"),
        ("ja", "昨日図書館で本を借りました。", "図書館", "図書館"),
        ("ja", "昨日図書館で本を借りました。", "借りる", "借りました"),
        ("th", "ฉันไปห้องสมุดเมื่อวานนี้", "ห้องสมุด", "ห้องสมุด"),
        ("th", "ฉันมีความเจ็บปวดมาก", "ความเจ็บปวด", "ความเจ็บปวด"),
        ("ko", "어제 도서관에서 책을 빌렸어요.", "도서관", "도서관"),
        ("ko", "어제 도서관에서 책을 빌렸어요.", "빌리다", "빌렸어요"),
        ("ko", "저는 한국어를 배우고 싶어요.", "배우다", "배우고"),
        ("ar", "ذهبت إلى المكتبة أمس.", "مَكْتَبَة", "المكتبة"),
        ("ar", "وضعت كتابي هنا.", "كِتَاب", "كتابي"),
        ("hi", "मैं कल किताब पढ़ रहा था।", "किताब", "किताब"),
        ("hi", "वह हिन्दी बोलता है।", "हिंदी", "हिन्दी"),
        ("vi", "Tôi đi thư viện buổi tối.", "thư viện", "thư viện"),
        ("tr", "Işık çok güzel.", "ışık", "Işık"),
    ],
)
def test_a_word_is_found_inside_its_sentence(tmp_path, language, sentence, query, expected):
    assert matched(corpus_of(tmp_path, language, sentence), query, language) == [expected]


@pytest.mark.parametrize(
    ("language", "sentence", "query"),
    [
        ("vi", "Tôi là sinh viên.", "tối"),
        ("ja", "ペットを飼っています。", "ベッド"),
        ("hi", "वह घर पर है।", "हाँ"),
        ("hi", "यह बिल है।", "बाल"),
        ("th", "ฉันดื่มน้ำ", "น้า"),
        ("ja", "新しい機械です。", "机"),
        ("ar", "هذا شخص معين.", "مَعَ"),
    ],
)
def test_a_different_word_is_not_found(tmp_path, language, sentence, query):
    assert matched(corpus_of(tmp_path, language, sentence), query, language) == []


def test_vietnamese_typed_without_tones_finds_every_tone(tmp_path):
    corpus = corpus_of(tmp_path, "vi", "Tôi ở đây.", "Buổi tối vui vẻ.")
    assert sorted(matched(corpus, "toi", "vi")) == ["Tôi", "tối"]
    response = corpus.search("tối", source_language="vi")
    assert response["total_occurrences"] == 1


def test_whole_words_come_before_parts_of_longer_ones(tmp_path):
    corpus = corpus_of(tmp_path, "zh", "他去过葡萄牙。", "我喜欢吃葡萄。")
    results = corpus.search("葡萄", source_language="zh")["results"]
    assert [row["sentence"] for row in results] == ["我喜欢吃葡萄。", "他去过葡萄牙。"]


def test_the_query_limit_counts_words_not_characters(tmp_path):
    corpus = corpus_of(tmp_path, "zh", "我昨天去图书馆借书。")
    assert matched(corpus, "昨天去图书馆借书", "zh") == ["昨天去图书馆借书"]
    with pytest.raises(SearchError, match="five words"):
        corpus.search("我昨天去图书馆借书我昨天去图书馆借书", source_language="zh")


@pytest.mark.parametrize(
    ("language", "sentence", "query"),
    [
        ("zh", "我昨天去图书馆借书。", "图书馆"),
        ("ja", "昨日図書館で本を借りました。", "図書館"),
        ("th", "ฉันมีความเจ็บปวดมาก", "ความเจ็บปวด"),
    ],
)
def test_words_are_found_without_the_languages_extra(
    tmp_path, no_word_analyzers, language, sentence, query
):
    assert matched(corpus_of(tmp_path, language, sentence), query, language) == [query]


def automatic(*pieces):
    return {
        "events": [
            {"tStartMs": index * 300, "dDurationMs": 300, "segs": [{"utf8": piece}]}
            for index, piece in enumerate(pieces)
        ]
    }


def test_a_word_split_across_caption_pieces_is_joined():
    (segment,) = segment_payload(
        automatic("我去图", "书馆", "。"),
        video_id="v",
        source_language="zh",
        caption_kind="automatic",
    )
    assert segment.text == "我去图书馆。"
    assert [segment.text[item.char_start : item.char_end] for item in segment.segments] == [
        "我去图",
        "书馆",
        "。",
    ]


def test_a_word_split_across_authored_lines_is_found(tmp_path):
    corpus = corpus_of(tmp_path, "zh", "我昨天去了图 书馆。")
    assert matched(corpus, "图书馆", "zh") == ["图 书馆"]


@pytest.mark.parametrize("ending", ["。", "！", "？", "。」"])
def test_full_width_punctuation_ends_a_passage(ending):
    segments = segment_payload(
        automatic(f"我去图书馆借书{ending}", "他也去了那里。"),
        video_id="v",
        source_language="zh",
        caption_kind="automatic",
        join_below=0,
    )
    assert [segment.boundary_reason for segment in segments] == ["punctuation", "punctuation"]


def test_a_semicolon_ends_a_sentence_only_in_greek():
    assert ends_sentence("Τι κάνεις;", "el")
    assert not ends_sentence("one thing;", "en")
    assert ends_sentence("वह घर पर है।")
    assert ends_sentence("كيف حالك؟")


def test_joining_adds_a_space_only_between_authored_lines():
    assert join_text("图书", "馆", pieces=True) == "图书馆"
    assert join_text("他来了", "我很高兴") == "他来了 我很高兴"
    assert join_text("uno", "dos", pieces=True) == "uno dos"


def test_tokens_keep_marks_and_offsets():
    decomposed = unicodedata.normalize("NFD", "thư viện")
    assert [token.normalized for token in tokens_with_spans(decomposed)] == ["thu", "vien"]
    text = "用AI学がく"
    tokens = tokens_with_spans(text)
    assert [token.text for token in tokens] == ["用", "AI", "学", "が", "く"]
    assert all(text[token.start : token.end] == token.text for token in tokens)
    assert normalize_token("が") != normalize_token("か")
    assert normalize_token("機", "ja") != normalize_token("机", "ja")
    assert normalize_token("機", "zh") == normalize_token("机", "zh")
    assert word_count("one two three") == 3
    assert 4 <= word_count("我昨天去图书馆借书") <= 7
