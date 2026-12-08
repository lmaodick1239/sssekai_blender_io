"""Task 3 catalog tests; executable with a small direct harness."""

import importlib.util
from dataclasses import replace
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]


def _load_timeline():
    name = "task3_timeline_under_test"
    spec = importlib.util.spec_from_file_location(name, ROOT / "blender/core/timeline.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


TIMELINE = _load_timeline()


class Reader:
    def __init__(self, value, path_id, assets_file):
        self.value = value
        self.path_id = path_id
        self.assets_file = assets_file

    def read(self):
        return self.value


class Group:
    def __init__(self, name):
        self.m_Name = name


class Animation:
    def __init__(self, name):
        self.m_Name = name


class Playable:
    def __init__(self, animation_reader):
        self.m_Clip = animation_reader


class Clip:
    def __init__(self, name, asset_reader):
        self.m_DisplayName = name
        self.m_Asset = asset_reader
        self.m_Start = 0.0
        self.m_Duration = 1.0
        self.m_ClipIn = 0.0
        self.m_TimeScale = 1.0


class Track:
    def __init__(self, name, parent_reader, clips):
        self.m_Name = name
        self.m_Parent = parent_reader
        self.m_Clips = clips


def make_track(name, group_name, path_id, assets_file, clip_count=1):
    clips = []
    for index in range(clip_count):
        animation_reader = Reader(Animation(f"clip-{index}"), 1000 + index, assets_file)
        playable_reader = Reader(Playable(animation_reader), 2000 + index, assets_file)
        clips.append(Clip(f"raw clip {index}", playable_reader))
    parent_reader = Reader(Group(group_name), path_id + 1, assets_file)
    return Reader(Track(name, parent_reader, clips), path_id, assets_file)


def _load_catalog_functions():
    """Execute production catalog definitions without importing Blender UI code."""
    import ast

    source = (ROOT / "blender/panels/importer.py").read_text()
    tree = ast.parse(source)
    names = {
        "_timeline_source_key",
        "_is_timeline_candidate",
        "timeline_track_enum",
        "catalog_timeline_tracks",
        "enumerate_timeline_tracks",
        "enumerate_timeline_tracks_by_kind",
        "timeline_track_by_id",
    }
    namespace = {
        "ObjectReader": object,
        "TimelineTrackRef": TIMELINE.TimelineTrackRef,
        "resolve_timeline_tracks": TIMELINE.catalog_timeline_tracks,
        "EMPTY_OPT": ("<empty>", "Not Available", "", "ERROR", 0),
        "sssekai_global": SimpleNamespace(
            timeline_tracks=[],
            timeline_track_enum=[],
            timeline_motion_track_enum=[],
            timeline_face_track_enum=[],
        ),
    }
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            module = ast.Module(body=[node], type_ignores=[])
            exec(compile(module, "importer.py", "exec"), namespace)
    return namespace


def test_catalog_discovers_recognized_tracks_and_formats_searchable_labels():
    catalog = _load_catalog_functions()
    catalog_timeline_tracks = catalog["catalog_timeline_tracks"]
    timeline_track_enum = catalog["timeline_track_enum"]
    assets_file = object()
    tracks = catalog_timeline_tracks(
        [
            make_track("Character0", "Motion Group", 10, assets_file, 2),
            make_track("Character0_insert", "Face  Group", 20, assets_file, 7),
            make_track("Ignored", "Other Group", 30, assets_file, 1),
        ]
    )

    assert [track.name for track in tracks] == ["Character0", "Character0_insert"]
    assert [entry[1] for entry in timeline_track_enum(tracks)] == [
        "Motion Group / Character0 / raw clip 0 / 2 clips",
        "Face  Group / Character0_insert / raw clip 0 / 7 clips",
    ]
    assert [entry[0] for entry in timeline_track_enum(tracks)] == [
        f"{id(assets_file)}:10",
        f"{id(assets_file)}:20",
    ]


def test_timeline_track_enum_uses_placeholder_for_tracks_without_resolved_clips():
    catalog = _load_catalog_functions()
    empty_track = catalog["catalog_timeline_tracks"]([
        make_track("Character_empty", "Motion Group", 50, object(), 0),
    ])[0]

    assert catalog["timeline_track_enum"]([empty_track])[0][1] == (
        "Motion Group / Character_empty / <no clips> / 0 clips"
    )


def test_catalog_ids_include_assets_file_identity_and_path_id_not_display_name():
    catalog_timeline_tracks = _load_catalog_functions()["catalog_timeline_tracks"]
    first_file = object()
    second_file = object()
    first = make_track("same display name", "Motion Group", 42, first_file)
    second = make_track("same display name", "Motion Group", 42, second_file)
    tracks = catalog_timeline_tracks([first, second])

    assert tracks[0].source_id != tracks[1].source_id
    assert tracks[0].source_id == f"{id(first_file)}:42"
    assert tracks[1].source_id == f"{id(second_file)}:42"
    assert tracks[0].name == tracks[1].name == "same display name"


def test_cached_lookup_and_enumeration_use_catalog_ids():
    catalog = _load_catalog_functions()
    tracks = catalog["catalog_timeline_tracks"]([
        make_track("Character0", "Motion Group", 42, object()),
    ])
    catalog["sssekai_global"].timeline_tracks = tracks
    catalog["sssekai_global"].timeline_track_enum = catalog["timeline_track_enum"](tracks)

    assert catalog["timeline_track_by_id"](tracks[0].source_id) is tracks[0]
    assert catalog["enumerate_timeline_tracks"](None) == catalog["timeline_track_enum"](tracks)


def test_timeline_enumeration_loads_the_selected_directory_before_reading_cache():
    import ast

    source = (ROOT / "blender/panels/importer.py").read_text()
    tree = ast.parse(source)
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "enumerate_timeline_tracks"
    )
    global_state = SimpleNamespace(timeline_track_enum=[])
    calls = []

    def update_environment(path, aux_path):
        calls.append((path, aux_path))
        global_state.timeline_track_enum = [("track", "Track", "", "ANIM_DATA", 0)]

    namespace = {
        "sssekai_global": global_state,
        "update_environment": update_environment,
        "EMPTY_OPT": ("<empty>", "Not Available", "", "ERROR", 0),
    }
    exec(compile(ast.Module(body=[function], type_ignores=[]), "importer.py", "exec"), namespace)
    context = SimpleNamespace(
        window_manager=SimpleNamespace(
            sssekai_selected_assetbundle_file="xtract/unitysource",
            sssekai_selected_assetbundle_file_aux="",
        )
    )

    assert namespace["enumerate_timeline_tracks"](context) == global_state.timeline_track_enum
    assert calls == [("xtract/unitysource", "")]


def test_catalog_does_not_use_external_mvdata_or_arbitrary_groups():
    catalog_timeline_tracks = _load_catalog_functions()["catalog_timeline_tracks"]
    tracks = catalog_timeline_tracks([
        make_track("not character", "Stage Group", 1, object()),
    ])
    assert tracks == []
    assert "mvdata.json" not in (ROOT / "blender/panels/importer.py").read_text()


def test_mixed_environment_skips_ordinary_readers_and_preserves_existing_indexes():
    catalog = _load_catalog_functions()
    assets_file = object()
    motion = make_track("Character0", "Motion Group", 10, assets_file)

    ordinary = Reader(object(), 20, assets_file)
    ordinary.serialized_type = SimpleNamespace(
        node=SimpleNamespace(
            traverse=lambda: [SimpleNamespace(m_Name="m_Name")],
        )
    )
    animation = Reader(Animation("existing animation"), 30, assets_file)
    animation.type = "AnimationClip"
    animation.serialized_type = ordinary.serialized_type
    animator = Reader(object(), 40, assets_file)
    animator.type = "Animator"
    animator.serialized_type = ordinary.serialized_type
    environment_objects = [ordinary, motion, animation, animator]

    tracks = catalog["catalog_timeline_tracks"](environment_objects)
    animation_index = {
        reader.path_id: reader
        for reader in environment_objects
        if getattr(reader, "type", None) == "AnimationClip"
    }
    animator_index = {
        reader.path_id: reader
        for reader in environment_objects
        if getattr(reader, "type", None) == "Animator"
    }

    assert [track.name for track in tracks] == ["Character0"]
    assert animation_index == {30: animation}
    assert animator_index == {40: animator}


def test_missing_or_unusable_metadata_skips_ordinary_readers_and_keeps_direct_tracks():
    catalog = _load_catalog_functions()
    assets_file = object()
    motion = make_track("Character0", "Motion Group", 10, assets_file)
    face = make_track("Character0_face", "Face  Group", 11, assets_file)

    missing_metadata = Reader(object(), 20, assets_file)
    unusable_metadata = Reader(object(), 21, assets_file)
    unusable_metadata.serialized_type = SimpleNamespace(
        node=SimpleNamespace(traverse=lambda: (_ for _ in ()).throw(RuntimeError("bad metadata")))
    )

    tracks = catalog["catalog_timeline_tracks"](
        [missing_metadata, unusable_metadata, motion, face]
    )

    assert [track.name for track in tracks] == ["Character0", "Character0_face"]


def test_recognized_candidate_keeps_typed_parent_diagnostics():
    catalog = _load_catalog_functions()
    unreadable = Reader(object(), 50, object())
    unreadable.serialized_type = SimpleNamespace(
        node=SimpleNamespace(
            traverse=lambda: [SimpleNamespace(m_Name="m_Parent")],
        )
    )

    try:
        catalog["catalog_timeline_tracks"]([unreadable])
    except TIMELINE.TimelineResolutionError as error:
        assert error.track_source_id == 50
        assert error.track_name == ""
        assert "parent" in str(error)
    else:
        raise AssertionError("recognized unreadable candidate did not raise")


def test_catalog_discovers_anim_group_motion_and_face_tracks():
    catalog = _load_catalog_functions()
    assets_file = object()
    anim_parent = Reader(Group("Anim"), 99, assets_file)
    motion_clip = Clip(
        "motion_0630_01",
        Reader(Playable(Reader(Animation("motion_0630_01"), 1001, assets_file)), 2001, assets_file),
    )
    face_clip = Clip(
        "face_0630_01",
        Reader(Playable(Reader(Animation("face_0630_01"), 1002, assets_file)), 2002, assets_file),
    )

    tracks = catalog["catalog_timeline_tracks"](
        [
            Reader(Track("Character0", anim_parent, [motion_clip]), 10, assets_file),
            Reader(Track("Character0", anim_parent, [face_clip]), 20, assets_file),
        ]
    )

    assert [(track.kind, track.name) for track in tracks] == [
        ("MOTION", "Character0"),
        ("FACE", "Character0"),
    ]
    assert [entry[1] for entry in catalog["timeline_track_enum"](tracks)] == [
        "Anim / Character0 / motion_0630_01 / 1 clips",
        "Anim / Character0 / face_0630_01 / 1 clips",
    ]


def test_kind_specific_timeline_enums_start_at_index_zero():
    catalog = _load_catalog_functions()
    assets_file = object()
    tracks = catalog["catalog_timeline_tracks"](
        [
            make_track("Character0", "Motion Group", 10, assets_file, 1),
            make_track("Character1", "Motion Group", 11, assets_file, 1),
            make_track("Character0_face", "Face  Group", 20, assets_file, 1),
            make_track("Character1_face", "Face  Group", 21, assets_file, 1),
        ]
    )
    motion_tracks = [track for track in tracks if track.kind == "MOTION"]
    face_tracks = [track for track in tracks if track.kind == "FACE"]
    catalog["sssekai_global"].timeline_tracks = tracks
    catalog["sssekai_global"].timeline_track_enum = catalog["timeline_track_enum"](tracks)
    catalog["sssekai_global"].timeline_motion_track_enum = catalog["timeline_track_enum"](
        motion_tracks
    )
    catalog["sssekai_global"].timeline_face_track_enum = catalog["timeline_track_enum"](
        face_tracks
    )

    motion_enum = catalog["enumerate_timeline_tracks_by_kind"](None, "MOTION")
    face_enum = catalog["enumerate_timeline_tracks_by_kind"](None, "FACE")

    assert [entry[4] for entry in motion_enum] == [0, 1]
    assert [entry[4] for entry in face_enum] == [0, 1]
    assert [entry[0] for entry in face_enum] == [
        f"{id(assets_file)}:20",
        f"{id(assets_file)}:21",
    ]


if __name__ == "__main__":
    for name, value in sorted(globals().items()):
        if name.startswith("test_"):
            value()
    print("task3 catalog tests passed")
