import json
from pathlib import Path

import pyJianYingDraft as draft
import pytest

from pyJianYingDraft.exceptions import DraftContentLoadFailed, ExtensionFailed
from tests.helpers import fake_audio_material, fake_video_material, parse_dump


def _create_template_draft(tmp_path: Path, draft_name: str) -> Path:
    folder = draft.DraftFolder(str(tmp_path))
    script = folder.create_draft(draft_name, 1920, 1080)
    script.save()
    return tmp_path / draft_name / "draft_content.json"


def test_load_template_raises_stable_error_for_non_plain_content_without_fallback_loader(tmp_path):
    draft_content_path = _create_template_draft(tmp_path, "custom_format_template")
    draft_content_path.write_bytes(b"\x80not-json")

    folder = draft.DraftFolder(str(tmp_path))

    with pytest.raises(DraftContentLoadFailed):
        folder.load_template("custom_format_template")


def test_load_template_uses_fallback_loader_for_non_plain_content(tmp_path):
    draft_content_path = _create_template_draft(tmp_path, "custom_format_template")
    plain_content = draft_content_path.read_text(encoding="utf-8")
    raw_payload = b"custom payload"
    draft_content_path.write_bytes(raw_payload)

    seen = {}

    def fallback_loader(raw_data: bytes) -> str:
        seen["raw_data"] = raw_data
        return plain_content

    folder = draft.DraftFolder(str(tmp_path), fallback_loader=fallback_loader)
    script = folder.load_template("custom_format_template")

    assert seen["raw_data"] == raw_payload
    assert script.width == 1920
    assert script.height == 1080
    assert script.save_path == str(draft_content_path)


def test_load_template_accepts_dict_from_fallback_loader(tmp_path):
    draft_content_path = _create_template_draft(tmp_path, "custom_format_template")
    plain_content = draft_content_path.read_text(encoding="utf-8")
    draft_content_path.write_bytes(b"custom payload")

    folder = draft.DraftFolder(
        str(tmp_path),
        fallback_loader=lambda _: json.loads(plain_content),
    )
    script = folder.load_template("custom_format_template")

    assert script.width == 1920
    assert script.height == 1080


def test_duplicate_as_template_reuses_fallback_loader(tmp_path):
    draft_content_path = _create_template_draft(tmp_path, "custom_format_template")
    plain_content = draft_content_path.read_text(encoding="utf-8")
    draft_content_path.write_bytes(b"custom payload")

    folder = draft.DraftFolder(str(tmp_path), fallback_loader=lambda _: plain_content)
    script = folder.duplicate_as_template("custom_format_template", "copied_template")

    assert script.save_path.endswith("copied_template\\draft_content.json")
    assert (tmp_path / "copied_template" / "draft_content.json").exists()


def test_load_template_normalizes_sparse_template_content(tmp_path):
    draft_content_path = _create_template_draft(tmp_path, "sparse_template")
    draft_content_path.write_bytes(b"custom payload")

    sparse_content = {
        "duration": 123456,
        "canvas_config": {"width": 1920, "height": 1080},
        "tracks": [
            {
                "id": "track-1",
                "type": "text",
                "segments": [
                    {
                        "material_id": "text-material-1",
                        "target_timerange": {"duration": 1000},
                        "track_render_index": 7,
                    }
                ],
            }
        ],
    }

    folder = draft.DraftFolder(
        str(tmp_path),
        fallback_loader=lambda _: sparse_content,
    )
    script = folder.load_template("sparse_template")

    assert script.fps == 30
    assert script.maintrack_adsorb is True
    assert script.imported_tracks[0].name == ""
    assert not hasattr(script.imported_tracks[0], "render_index")
    assert script.imported_tracks[0].segments[0].target_timerange.start == 0

    dumped = parse_dump(script)
    assert dumped["tracks"][0]["segments"][0]["render_index"] == 0
    assert dumped["tracks"][0]["segments"][0]["track_render_index"] == 0


def test_template_dump_preserves_original_track_array_order(tmp_path):
    draft_content_path = _create_template_draft(tmp_path, "ordered_template")
    draft_content_path.write_bytes(b"custom payload")

    folder = draft.DraftFolder(
        str(tmp_path),
        fallback_loader=lambda _: {
            "duration": 123456,
            "canvas_config": {"width": 1920, "height": 1080},
            "tracks": [
                {
                    "id": "track-1",
                    "type": "text",
                    "name": "first_track",
                    "segments": [
                        {
                            "material_id": "text-material-1",
                            "target_timerange": {"start": 0, "duration": 1000},
                            "render_index": 10,
                        }
                    ],
                },
                {
                    "id": "track-2",
                    "type": "text",
                    "name": "second_track",
                    "segments": [
                        {
                            "material_id": "text-material-2",
                            "target_timerange": {"start": 0, "duration": 1000},
                            "render_index": 1,
                        }
                    ],
                },
            ],
        },
    )
    script = folder.load_template("ordered_template")

    dumped = parse_dump(script)

    assert [track["name"] for track in dumped["tracks"]] == ["first_track", "second_track"]
    assert [track["segments"][0]["render_index"] for track in dumped["tracks"]] == [0, 1]


def test_list_imported_tracks_preserves_internal_order_and_supports_type_filter(tmp_path):
    draft_content_path = _create_template_draft(tmp_path, "list_template")
    draft_content_path.write_bytes(b"custom payload")

    folder = draft.DraftFolder(
        str(tmp_path),
        fallback_loader=lambda _: {
            "duration": 123456,
            "canvas_config": {"width": 1920, "height": 1080},
            "tracks": [
                {"id": "track-1", "type": "text", "name": "text_a", "segments": []},
                {"id": "track-2", "type": "audio", "name": "audio_a", "segments": []},
                {"id": "track-3", "type": "text", "name": "text_b", "segments": []},
            ],
        },
    )
    script = folder.load_template("list_template")

    all_tracks = script.list_imported_tracks()
    text_tracks = script.list_imported_tracks(draft.TrackType.text)

    assert [track.name for track in all_tracks] == ["text_a", "audio_a", "text_b"]
    assert [track.name for track in text_tracks] == ["text_a", "text_b"]


def test_list_imported_tracks_returns_live_references(tmp_path):
    draft_content_path = _create_template_draft(tmp_path, "reference_template")
    draft_content_path.write_bytes(b"custom payload")

    folder = draft.DraftFolder(
        str(tmp_path),
        fallback_loader=lambda _: {
            "duration": 123456,
            "canvas_config": {"width": 1920, "height": 1080},
            "tracks": [
                {"id": "track-1", "type": "text", "name": "original_name", "segments": []},
            ],
        },
    )
    script = folder.load_template("reference_template")

    track = script.list_imported_tracks(draft.TrackType.text)[0]
    track.name = "renamed_track"

    dumped = parse_dump(script)

    assert dumped["tracks"][0]["name"] == "renamed_track"


def test_get_imported_track_uses_internal_order_for_indexing(tmp_path):
    draft_content_path = _create_template_draft(tmp_path, "indexed_template")
    draft_content_path.write_bytes(b"custom payload")

    folder = draft.DraftFolder(
        str(tmp_path),
        fallback_loader=lambda _: {
            "duration": 123456,
            "canvas_config": {"width": 1920, "height": 1080},
            "tracks": [
                {"id": "track-1", "type": "text", "name": "text_a", "segments": []},
                {"id": "track-2", "type": "text", "name": "text_b", "segments": []},
            ],
        },
    )
    script = folder.load_template("indexed_template")

    assert script.get_imported_track(draft.TrackType.text, index=0).name == "text_a"
    assert script.get_imported_track(draft.TrackType.text, index=1).name == "text_b"


def test_import_track_supports_explicit_insert_position(tmp_path):
    source_path = _create_template_draft(tmp_path, "source_template")
    source_path.write_bytes(b"custom payload")
    source_folder = draft.DraftFolder(
        str(tmp_path),
        fallback_loader=lambda _: {
            "duration": 123456,
            "canvas_config": {"width": 1920, "height": 1080},
            "tracks": [
                {"id": "source-track-1", "type": "text", "name": "source_text", "segments": []},
            ],
        },
    )
    source_script = source_folder.load_template("source_template")

    target_script = draft.ScriptFile(1920, 1080, 30, True)
    anchor_ref = target_script.append_track(draft.TrackSpec(draft.TrackType.video, "video"))

    target_script.import_track(
        source_script,
        source_script.get_imported_track(draft.TrackType.text, index=0),
        under_track=anchor_ref,
    )

    dumped = parse_dump(target_script)
    assert [track["name"] for track in dumped["tracks"]] == ["source_text", "video"]


@pytest.fixture
def _import_track_scripts(tmp_path):
    folder = draft.DraftFolder(str(tmp_path))
    for draft_name, track_names in [("source", ["X"]), ("target", ["A", "B"])]:
        script = folder.create_draft(draft_name, 1920, 1080)
        script.append_tracks([
            draft.TrackSpec(draft.TrackType.text, name)
            for name in track_names
        ])
        script.save()
    return folder.load_template("source"), folder.load_template("target")


@pytest.mark.parametrize(
    ("location_parameter", "location_value", "expected_order"),
    [
        ("under_track", "A", ["X", "A", "B"]),
        ("under_track", "B", ["A", "X", "B"]),
        ("over_track", "A", ["A", "X", "B"]),
        ("over_track", "B", ["A", "B", "X"]),
        ("at_index", 0, ["X", "A", "B"]),
        ("at_index", 1, ["A", "X", "B"]),
        ("at_index", 2, ["A", "B", "X"]),
        (None, None, ["A", "B", "X"]),
    ],
)
def test_import_track_preserves_requested_position_among_imported_tracks(
    _import_track_scripts, location_parameter, location_value, expected_order,
):
    source_script, target_script = _import_track_scripts
    location = {}
    if location_parameter is not None:
        if isinstance(location_value, str):
            location_value = target_script.get_imported_track(draft.TrackType.text, name=location_value)
        location[location_parameter] = location_value

    target_script.import_track(
        source_script,
        source_script.get_imported_track(draft.TrackType.text, name="X"),
        **location,
    )

    assert [track["name"] for track in parse_dump(target_script)["tracks"]] == expected_order
    assert [track.name for track in target_script.list_imported_tracks()] == expected_order


def test_import_track_at_index_uses_full_track_order(_import_track_scripts):
    source_script, target_script = _import_track_scripts
    target_script.insert_track(
        draft.TrackSpec(draft.TrackType.video, "middle"),
        under_track=target_script.get_imported_track(draft.TrackType.text, name="B"),
    )

    target_script.import_track(
        source_script,
        source_script.get_imported_track(draft.TrackType.text, name="X"),
        at_index=2,
    )

    assert [track["name"] for track in parse_dump(target_script)["tracks"]] == ["A", "middle", "X", "B"]
    assert [track.name for track in target_script.list_imported_tracks()] == ["A", "X", "B"]


@pytest.fixture(params=[
    (draft.TrackType.video, draft.VideoSegment, fake_video_material),
    (draft.TrackType.audio, draft.AudioSegment, fake_audio_material),
], ids=["video", "audio"])
def _media_template(tmp_path, request):
    track_type, segment_type, make_material = request.param
    folder = draft.DraftFolder(str(tmp_path))
    script = folder.create_draft("media", 1920, 1080)
    script.append_track(draft.TrackSpec(track_type, "media"))
    for start in (5, 10):
        material = make_material(material_id=f"original-{start}")
        script.add_segment(segment_type(material, draft.trange_seconds(start, duration=4)), "media")
    script.save()

    template = folder.load_template("media")
    track = template.get_imported_track(track_type, index=0)
    return template, track, make_material(material_id="replacement", duration=10_000_000)


@pytest.mark.parametrize(
    ("offset", "expected_starts", "expected_duration"),
    [
        ("5s", (10, 15), 19),
        (0, (5, 10), 14),
        (-2_000_000, (3, 8), 12),
        ("-5s", (0, 5), 9),
        ("-12s", (0, 5), 9),
    ],
)
def test_import_track_shifts_all_segments_together(_media_template, offset, expected_starts, expected_duration):
    source, track, _ = _media_template
    target = draft.ScriptFile(1920, 1080, 30, True)

    target.import_track(source, track, offset=offset)

    dumped = parse_dump(target)
    assert target.duration == dumped["duration"] == expected_duration * 1_000_000
    assert [seg["target_timerange"] for seg in dumped["tracks"][0]["segments"]] == [
        draft.trange_seconds(start, duration=4).export_json() for start in expected_starts
    ]
    assert [seg.start for seg in track.segments] == [5_000_000, 10_000_000]


def test_import_track_preserves_longer_target_duration(_media_template):
    source, track, _ = _media_template
    target = draft.ScriptFile(1920, 1080, 30, True)
    target.append_track(draft.TrackSpec(draft.TrackType.text, "title"))
    target.add_segment(draft.TextSegment("标题", draft.trange_seconds(0, end=20)), "title")

    target.import_track(source, track, offset="5s")

    assert target.duration == 20_000_000


def test_import_empty_track_with_offset_does_not_extend_draft(_import_track_scripts):
    source, target = _import_track_scripts
    target.import_track(source, source.get_imported_track(draft.TrackType.text, name="X"), offset="5s")

    assert target.duration == 0


def test_import_track_uses_timeline_bounds_regardless_of_segment_order(tmp_path):
    folder = draft.DraftFolder(str(tmp_path))
    script = folder.create_draft("source", 1920, 1080)
    script.append_track(draft.TrackSpec(draft.TrackType.audio, "audio"))
    for start in (10, 5):
        material = fake_audio_material(material_id=str(start))
        script.add_segment(draft.AudioSegment(material, draft.trange_seconds(start, duration=4)), "audio")
    script.save()

    source = folder.load_template("source")
    target = draft.ScriptFile(1920, 1080, 30, True)
    target.import_track(source, source.get_imported_track(draft.TrackType.audio, index=0), offset="-12s")

    imported = target.get_imported_track(draft.TrackType.audio, index=0)
    assert sorted(seg.start for seg in imported.segments) == [0, 5_000_000]
    assert target.duration == 9_000_000


def test_import_track_can_append_tracks_at_current_duration(tmp_path):
    folder = draft.DraftFolder(str(tmp_path))
    target = draft.ScriptFile(1920, 1080, 30, True)
    for duration in (4, 3, 2):
        name = str(duration)
        script = folder.create_draft(name, 1920, 1080)
        script.append_track(draft.TrackSpec(draft.TrackType.audio, name))
        material = fake_audio_material(material_id=name)
        script.add_segment(draft.AudioSegment(material, draft.trange_seconds(0, duration=duration)), name)
        script.save()
        source = folder.load_template(name)
        target.import_track(source, source.get_imported_track(draft.TrackType.audio, index=0), offset=target.duration)

    assert [track.start_time for track in target.list_imported_tracks()] == [0, 4_000_000, 7_000_000]
    assert target.duration == 9_000_000


@pytest.mark.parametrize(
    ("index", "duration", "expected_start"),
    [(0, 2, 7), (0, 6, 3), (0, 9, 0), (1, 5, 9)],
)
def test_replace_material_by_seg_preserves_end_when_adjusting_head(
    _media_template, index, duration, expected_start,
):
    script, track, material = _media_template
    source = draft.trange_seconds(1, duration=duration)
    original_end = track.segments[index].end
    neighbor = track.segments[1 - index].target_timerange.export_json()

    script.replace_material_by_seg(
        track, index, material, source,
        handle_shrink=draft.ShrinkMode.cut_head,
        handle_extend=draft.ExtendMode.extend_head,
    )

    assert track.segments[index].end == original_end
    segments = parse_dump(script)["tracks"][0]["segments"]
    assert segments[index]["target_timerange"] == draft.trange_seconds(expected_start, duration=duration).export_json()
    assert segments[index]["source_timerange"] == draft.trange_seconds(1, duration=duration).export_json()
    assert segments[1 - index]["target_timerange"] == neighbor


def test_replace_material_by_seg_extend_head_respects_previous_segment(_media_template):
    script, track, material = _media_template
    with pytest.raises(ExtensionFailed):
        script.replace_material_by_seg(track, 1, material, handle_extend=draft.ExtendMode.extend_head)

    assert track.segments[1].target_timerange == draft.trange_seconds(10, end=14)
    script.replace_material_by_seg(
        track, 1, material,
        handle_extend=[draft.ExtendMode.extend_head, draft.ExtendMode.cut_material_tail],
    )

    segment = track.segments[1]
    assert segment.material_id == material.material_id
    assert segment.target_timerange == draft.trange_seconds(10, end=14)
    assert segment.source_timerange == draft.trange_seconds(0, duration=4)
