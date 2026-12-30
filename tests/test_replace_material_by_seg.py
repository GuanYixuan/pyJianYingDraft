"""Regression tests for replace_material_by_seg timerange handling."""

import pytest

import pyJianYingDraft as draft
from pyJianYingDraft.template_mode import ExtendMode

from tests.helpers import fake_audio_material, fake_video_material, parse_dump


@pytest.fixture(params=["audio", "video"])
def _segment_template(tmp_path, request):
    if request.param == "audio":
        track_type, segment_type, make_material = (
            draft.TrackType.audio, draft.AudioSegment, fake_audio_material,
        )
    else:
        track_type, segment_type, make_material = (
            draft.TrackType.video, draft.VideoSegment, fake_video_material,
        )

    folder = draft.DraftFolder(str(tmp_path))
    script = folder.create_draft("media", 1920, 1080)
    script.append_track(draft.TrackSpec(track_type, "media"))
    for start in (0, 5):
        material = make_material(material_id="original-%d" % start, duration=30_000_000)
        script.add_segment(segment_type(material, draft.trange_seconds(start, duration=4)), "media")
    script.save()

    template = folder.load_template("media")
    track = template.get_imported_track(track_type, index=0)
    material = make_material(material_id="replacement", duration=30_000_000)
    return template, track, material


def test_replace_material_by_seg_push_tail_updates_draft_duration(_segment_template):
    script, track, material = _segment_template

    script.replace_material_by_seg(
        track, 0, material, draft.trange_seconds(0, duration=10),
        handle_extend=ExtendMode.push_tail,
    )

    assert track.segments[0].target_timerange == draft.trange_seconds(0, end=10)
    assert track.segments[1].target_timerange == draft.trange_seconds(10, end=14)
    assert script.duration == 14_000_000
    assert parse_dump(script)["duration"] == 14_000_000


def test_replace_material_by_seg_extend_tail_updates_draft_duration(_segment_template):
    script, track, material = _segment_template

    script.replace_material_by_seg(
        track, 1, material, draft.trange_seconds(0, duration=10),
        handle_extend=ExtendMode.extend_tail,
    )

    assert track.segments[1].target_timerange == draft.trange_seconds(5, end=15)
    assert script.duration == 15_000_000
    assert parse_dump(script)["duration"] == 15_000_000


def test_replace_material_by_seg_keeps_shorter_result_from_shrinking_draft(_segment_template):
    script, track, material = _segment_template

    script.replace_material_by_seg(
        track, 1, material, draft.trange_seconds(0, duration=2),
        handle_shrink=draft.ShrinkMode.cut_tail,
    )

    assert track.segments[1].end == 7_000_000
    assert script.duration == 9_000_000


def test_replace_material_by_seg_does_not_mutate_or_alias_source_timerange(_segment_template):
    script, track, material = _segment_template
    source = draft.Timerange(0, 20_000_000)

    script.replace_material_by_seg(track, 0, material, source)

    assert track.segments[0].source_timerange == draft.Timerange(0, 4_000_000)
    assert source == draft.Timerange(0, 20_000_000)
    assert track.segments[0].source_timerange is not source

    # Reusing the same Timerange must still see its original duration.
    script.replace_material_by_seg(
        track, 1, material, source, handle_extend=ExtendMode.extend_tail,
    )
    assert track.segments[1].source_timerange == source
    assert track.segments[1].source_timerange is not source
    assert track.segments[1].duration == 20_000_000
