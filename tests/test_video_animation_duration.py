import pytest

import pyJianYingDraft as draft

from tests.helpers import fake_video_material, parse_dump


def _animations_of(segment):
    """Return the exported animation entries attached to a video segment."""
    return segment.animations_instance.export_json()["animations"]


def _dumped_animations(script):
    dumped = parse_dump(script)
    animations, = dumped["materials"]["material_animations"]
    return animations["animations"]


def test_outro_duration_longer_than_segment_is_clamped():
    script = draft.ScriptFile(1920, 1080, 30, True)
    script.append_track(draft.TrackSpec(draft.TrackType.video))
    segment = draft.VideoSegment(fake_video_material(), draft.trange("0s", "2s"))
    segment.add_animation(draft.OutroType.渐隐, "6s")
    script.add_segment(segment)

    animation, = _dumped_animations(script)
    assert animation["type"] == "out"
    assert animation["duration"] == 2_000_000
    assert animation["start"] == 0


def test_intro_duration_longer_than_segment_is_clamped():
    segment = draft.VideoSegment(fake_video_material(), draft.trange("0s", "2s"))
    segment.add_animation(draft.IntroType.动感放大, "4s")

    animation, = _animations_of(segment)
    assert animation["type"] == "in"
    assert animation["duration"] == 2_000_000
    assert animation["start"] == 0


def test_group_duration_longer_than_segment_is_clamped():
    group_type = next(iter(draft.GroupAnimationType))
    segment = draft.VideoSegment(fake_video_material(), draft.trange("0s", "2s"))
    segment.add_animation(group_type, "4s")

    animation, = _animations_of(segment)
    assert animation["type"] == "group"
    assert animation["duration"] == 2_000_000
    assert animation["start"] == 0


def test_default_duration_is_unchanged():
    segment = draft.VideoSegment(fake_video_material(), draft.trange("0s", "5s"))
    segment.add_animation(draft.IntroType.动感放大)
    segment.add_animation(draft.OutroType.渐隐)

    intro, outro = _animations_of(segment)
    assert intro["duration"] == draft.IntroType.动感放大.value.duration
    assert intro["start"] == 0
    assert outro["duration"] == draft.OutroType.渐隐.value.duration
    assert outro["start"] == 5_000_000 - draft.OutroType.渐隐.value.duration


def test_duration_within_segment_is_unchanged():
    segment = draft.VideoSegment(fake_video_material(), draft.trange("0s", "5s"))
    segment.add_animation(draft.OutroType.渐隐, "2s")

    animation, = _animations_of(segment)
    assert animation["duration"] == 2_000_000
    assert animation["start"] == 3_000_000


def test_negative_duration_is_rejected():
    segment = draft.VideoSegment(fake_video_material(), draft.trange("0s", "2s"))

    with pytest.raises(ValueError):
        segment.add_animation(draft.IntroType.动感放大, "-1s")
