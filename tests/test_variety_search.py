"""Search that ranks one regional variety first (`variety`, `variety_mode`)."""

import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_index_search_api import add_video

from speech_retrieval.api import create_app
from speech_retrieval.catalogue import variety_region
from speech_retrieval.identity import video_key
from speech_retrieval.indexing import build_index
from speech_retrieval.search import Corpus, SearchError

REGIONS = {
    "mexico": ["MX"],
    "spain": ["ES"],
    "both": ["ES", "MX"],
    "worldwide": [],
    "unlabelled": None,
}


def write_regions(catalogue_dir: Path, regions: dict[str, list[str] | None]) -> None:
    catalogue_dir.mkdir(parents=True, exist_ok=True)
    channels = []
    for channel_id, codes in regions.items():
        channel = {
            "id": channel_id,
            "name": channel_id.title(),
            "url": f"https://example.test/{channel_id}",
            "enabled": True,
            "varieties": ["international"] if codes == [] else [f"label {channel_id}"],
        }
        if codes is not None:
            channel["regions"] = codes
        channels.append(channel)
    payload = {
        "schema_version": 1,
        "language": "es",
        "sections": [{"id": "fixtures", "name": "Fixtures", "channels": channels}],
    }
    (catalogue_dir / "es.json").write_text(json.dumps(payload))


def edit_metadata(data_dir: Path, video_id: str, **changes: object) -> None:
    video_dir = data_dir / "raw" / "corpora" / "es" / video_key("youtube", "es", video_id)
    (path,) = video_dir.glob("*/metadata.json")
    path.write_text(json.dumps({**json.loads(path.read_text()), **changes}))


@pytest.fixture
def corpus(tmp_path: Path) -> Corpus:
    data_dir, catalogue_dir = tmp_path / "data", tmp_path / "channels"
    write_regions(catalogue_dir, REGIONS)
    for channel in REGIONS:
        for number in (1, 2):
            add_video(data_dir, f"{channel}-{number}", channel)
    build_index(data_dir=data_dir, catalogue_dir=catalogue_dir)
    return Corpus(data_dir, catalogue_dir)


def channels(response) -> list[str]:
    return [result.video.channel for result in response.results]


def test_without_a_variety_the_order_is_todays(corpus):
    response = corpus.search("la verdad", source_language="es", limit=50)
    # Every fixture video holds the same two sentences, so today's order is known exactly: the
    # better clip of each video first, one per video, in video-key order, and then the other.
    expected = sorted(
        video_key("youtube", "es", f"{channel}-{number}")
        for channel in REGIONS
        for number in (1, 2)
    )
    assert [result.video.video_key for result in response.results] == expected * 2
    assert response.variety is None
    assert response.variety_mode is None
    assert response.variety_occurrences is None


@pytest.mark.parametrize("order", ["ranked", "random"])
def test_preferred_variety_ranks_first_and_hides_nothing(corpus, order):
    seed = 7 if order == "random" else None
    plain = corpus.search("la verdad", source_language="es", limit=50, order=order, seed=seed)
    response = corpus.search(
        "la verdad", source_language="es", limit=50, order=order, seed=seed, variety="es-mx"
    )
    matching = [name in ("mexico", "both") for name in channels(response)]
    assert matching == [True] * 8 + [False] * 12
    assert {r.occurrence_id for r in response.results} == {r.occurrence_id for r in plain.results}
    assert response.variety == "es-MX"
    assert response.variety_mode == "prefer"
    assert response.total_occurrences == plain.total_occurrences == 20
    assert response.variety_occurrences == 8
    assert [result.rank for result in response.results] == list(range(1, 21))
    if order == "ranked":
        # Each part is still spread across its videos.
        assert len({result.video.video_key for result in response.results[:4]}) == 4
        assert len({result.video.video_key for result in response.results[8:14]}) == 6


def test_limit_is_filled_from_the_preferred_variety_first(corpus):
    short = corpus.search("la verdad", source_language="es", limit=3, variety="es-MX")
    assert set(channels(short)) <= {"mexico", "both"}
    assert short.returned == 3
    longer = corpus.search("la verdad", source_language="es", limit=10, variety="es-MX")
    assert [name in ("mexico", "both") for name in channels(longer)] == [True] * 8 + [False] * 2


def test_a_word_form_in_the_variety_ranks_above_an_exact_match_elsewhere(tmp_path):
    data_dir, catalogue_dir = tmp_path / "data", tmp_path / "channels"
    write_regions(catalogue_dir, {"mexico": ["MX"], "spain": ["ES"]})
    for channel, text in (("mexico", "Compramos casas grandes."), ("spain", "La casa es grande.")):
        add_video(data_dir, channel, channel)
        rewrite_captions(data_dir, channel, text)
    build_index(data_dir=data_dir, catalogue_dir=catalogue_dir)
    corpus = Corpus(data_dir, catalogue_dir)
    plain = corpus.search("casa", source_language="es")
    assert [(r.video.channel, r.match_type) for r in plain.results] == [
        ("spain", "exact"),
        ("mexico", "lemma"),
    ]
    assert channels(corpus.search("casa", source_language="es", variety="es-MX")) == [
        "mexico",
        "spain",
    ]


def rewrite_captions(data_dir: Path, video_id: str, text: str) -> None:
    video_dir = data_dir / "raw" / "corpora" / "es" / video_key("youtube", "es", video_id)
    (path,) = video_dir.glob("*/subtitles.raw.json3")
    path.write_text(
        json.dumps({"events": [{"tStartMs": 0, "dDurationMs": 3000, "segs": [{"utf8": text}]}]})
    )
    edit_metadata(data_dir, video_id, content_sha256=hashlib.sha256(path.read_bytes()).hexdigest())


@pytest.mark.parametrize("order", ["ranked", "random"])
def test_only_returns_nothing_else(corpus, order):
    response = corpus.search(
        "la verdad",
        source_language="es",
        limit=50,
        order=order,
        variety="es-ES",
        variety_mode="only",
    )
    assert set(channels(response)) == {"spain", "both"}
    assert response.returned == response.variety_occurrences == 8
    assert response.total_occurrences == 20


def test_only_without_a_matching_clip_is_empty_with_totals(corpus):
    response = corpus.search(
        "la verdad", source_language="es", variety="es-AR", variety_mode="only"
    )
    assert response.results == []
    assert (response.total_occurrences, response.variety_occurrences) == (20, 0)


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"variety": "es"}, "must name a country"),
        ({"variety": "es-419"}, "must name a country"),
        ({"variety": "MX"}, "not a variety of"),
        ({"variety": "pt-BR"}, "not a variety of"),
        ({"variety": "es_MX"}, "invalid BCP-47"),
        ({"variety": "es-MX", "variety_mode": "first"}, "variety_mode must be"),
        ({"variety_mode": "only"}, "requires a variety"),
    ],
)
def test_unusable_variety_requests_are_rejected(corpus, options, message):
    with pytest.raises(SearchError, match=message):
        corpus.search("la verdad", source_language="es", **options)


def test_a_variety_tag_may_carry_a_script_and_a_variant():
    assert variety_region("zh-hant-tw", "zh") == ("zh-Hant-TW", "TW")
    assert variety_region("de-CH-1901", "de") == ("de-CH-1901", "CH")
    assert variety_region("pt-BR", "pt-BR") == ("pt-BR", "BR")


def test_catalogue_edits_take_effect_at_the_next_build(corpus):
    write_regions(corpus.catalogue_dir, {**REGIONS, "mexico": ["AR"]})
    before = corpus.search("la verdad", source_language="es", variety="es-AR")
    assert before.variety_occurrences == 0
    build_index(data_dir=corpus.data_dir, catalogue_dir=corpus.catalogue_dir)
    after = corpus.search("la verdad", source_language="es", variety="es-AR")
    assert after.variety_occurrences == 4
    video = after.results[0].video
    # The cached labels say "Fixture"; the catalogue is what search reports.
    assert (video.channel, video.regions, video.varieties) == ("mexico", ["AR"], ["label mexico"])
    clip = corpus.clip(after.results[0].segment_id)
    assert clip.video.regions == ["AR"]


def test_a_channel_no_catalogue_lists_keeps_its_cached_labels(corpus):
    edit_metadata(corpus.data_dir, "mexico-1", regions=["MX"], varieties=["Mexico"])
    remaining = {name: codes for name, codes in REGIONS.items() if name != "mexico"}
    write_regions(corpus.catalogue_dir, remaining)
    build_index(data_dir=corpus.data_dir, catalogue_dir=corpus.catalogue_dir)
    response = corpus.search("la verdad", source_language="es", limit=50, variety="es-MX")
    # mexico-1 was cached with a region, mexico-2 before the field existed.
    assert response.variety_occurrences == 2 + 4
    cached = {r.video.id: r.video for r in response.results if r.video.channel == "mexico"}
    assert (cached["mexico-1"].regions, cached["mexico-1"].varieties) == (["MX"], ["Mexico"])
    assert (cached["mexico-2"].regions, cached["mexico-2"].varieties) == ([], ["Fixture"])


def test_clips_that_cannot_be_embedded_are_neither_returned_nor_counted(corpus):
    edit_metadata(corpus.data_dir, "mexico-1", playable_in_embed=False)
    build_index(data_dir=corpus.data_dir, catalogue_dir=corpus.catalogue_dir)
    response = corpus.search("la verdad", source_language="es", limit=50, variety="es-MX")
    assert "mexico-1" not in {result.video.id for result in response.results}
    assert response.total_occurrences == response.returned == 18
    assert response.variety_occurrences == 6


def test_http_search_accepts_a_variety(corpus):
    with TestClient(create_app(corpus.settings)) as client:
        params = {"language": "es", "q": "la verdad", "limit": 50, "variety": "es-MX"}
        body = client.get("/api/v1/search", params=params).json()
        assert (body["variety"], body["variety_mode"]) == ("es-MX", "prefer")
        assert (body["variety_occurrences"], body["total_occurrences"]) == (8, 20)
        only = client.get("/api/v1/search", params={**params, "variety_mode": "only"}).json()
        assert only["returned"] == 8
        assert client.get("/api/v1/search", params={**params, "variety": "es"}).status_code == 400
