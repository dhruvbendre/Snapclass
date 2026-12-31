"""Run with:  python -m pytest tests   (uses a fake database, no secrets needed)"""
import os
import sys
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import streamlit as st
from postgrest.exceptions import APIError
from streamlit.testing.v1 import AppTest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.database import db as database  # noqa: E402
from src.pipelines import face_pipeline as face  # noqa: E402
from src.pipelines import voice_pipeline as voice  # noqa: E402
from src.screens import student_screen, teacher_screen  # noqa: E402

RATE = voice.SAMPLE_RATE


@pytest.fixture(autouse=True)
def fresh_cache():
    st.cache_resource.clear()


# ---------- voice ----------
def test_identify_speaker_returns_best_match_or_none():
    people = {1: [1.0, 0.0], 2: [0.0, 1.0], 3: None}
    assert voice.identify_speaker([0.1, 0.9], people) == (2, pytest.approx(0.9))
    assert voice.identify_speaker([0.9, 0.1], people) == (1, pytest.approx(0.9))
    assert voice.identify_speaker([0.3, 0.4], people) == (None, pytest.approx(0.4))
    assert voice.identify_speaker(None, people) == (None, 0.0)


def test_bulk_audio_skips_short_segments_and_keeps_best_score():
    segments = [(0, RATE // 4), (RATE, 2 * RATE), (3 * RATE, 4 * RATE)]
    embeddings = [[0.7, 0.0], [0.9, 0.0]]  # one per segment of 0.5s or more
    with patch.object(voice, "load_audio", return_value=np.zeros(5 * RATE)), \
         patch("librosa.effects.split", return_value=segments), \
         patch.object(voice, "embed", side_effect=embeddings):
        assert voice.process_bulk_audio(b"", {7: [1.0, 0.0]}) == {7: pytest.approx(0.9)}


# ---------- face ----------
def vec(value):
    return [float(value)] + [0.0] * 127


def predict(profiles, *faces):
    with patch.object(face, "get_face_profiles", return_value=profiles), \
         patch.object(face, "get_face_embeddings", return_value=[np.array(vec(f)) for f in faces]):
        return face.predict_attendence(None)


def test_single_student_is_matched_only_when_close():
    profiles = [{"student_id": 5, "face_embeddings": vec(0)}]
    assert predict(profiles, 0.3) == ({5: True}, [5], 1)
    assert predict(profiles, 2) == ({}, [5], 1)


def test_all_stored_embeddings_are_compared():
    profiles = [{"student_id": 1, "face_embeddings": [vec(0), vec(5)]},
                {"student_id": 2, "face_embeddings": vec(9)},
                {"student_id": 3, "face_embeddings": None}]
    assert predict(profiles, 5.1, 9.1) == ({1: True, 2: True}, [1, 2], 2)


def test_no_students():
    assert predict([], 1) == ({}, [], 1)


def test_retraining_keeps_the_heavy_models_loaded():
    loads = []

    @st.cache_resource
    def heavy_model():
        loads.append(1)
        return object()

    heavy_model()
    with patch.object(face, "get_face_profiles", return_value=[{"student_id": 1, "face_embeddings": vec(0)}]):
        assert face.train_classifier() is True
    heavy_model()
    assert len(loads) == 1


def test_phone_photo_is_turned_upright_and_shrunk():
    from io import BytesIO
    from PIL import Image
    buffer, exif = BytesIO(), Image.Exif()
    exif[274] = 6  # the camera was held sideways
    Image.new("RGB", (4000, 3000)).save(buffer, "JPEG", exif=exif)
    assert face.load_photo(buffer).size == (1200, 1600)


# ---------- database ----------
def test_attendance_is_saved_under_whichever_column_exists():
    client = MagicMock()
    insert = client.table.return_value.insert
    insert.return_value.execute.side_effect = [APIError({"code": "PGRST204", "message": "no column"}), MagicMock(data=[1])]
    with patch.object(database, "get_supabase", return_value=client):
        assert database.create_attendance([{"student_id": 1, "is_present": True}]) == [1]
    assert insert.call_args_list[1].args[0] == [{"student_id": 1, "ispresent": True}]
    assert database.was_present({"ispresent": True}) and database.was_present({"is_present": True})
    assert not database.was_present({"is_present": False})


# ---------- screens ----------
def app(**state):
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=60)
    at.secrets.update({"SUPABASE_URL": "https://dummy.supabase.co", "SUPABASE_KEY": "dummy"})
    for key, value in state.items():
        at.session_state[key] = value
    return at


def button(at, text):
    return next(b for b in at.button if text in b.label)


SUBJECTS = [{"subject_id": i, "name": f"Sub{i}", "subject_code": f"C{i}", "section": "A",
             "total_students": 0, "total_classes": 0} for i in (1, 2)]


def test_teacher_sees_every_subject():
    with patch.object(teacher_screen, "get_teacher_subjects", return_value=SUBJECTS):
        at = app(login_type="teacher", teacher_data={"teacher_id": 1, "name": "T"},
                 current_teacher_tab="manage_subjects").run()
    assert not at.exception
    assert [b.label for b in at.button if "Share" in b.label] == ["Share Code:Sub1", "Share Code:Sub2"]


def test_student_with_two_subjects_opens():
    with patch.object(student_screen, "get_student_subjects", return_value=[{"subjects": s} for s in SUBJECTS]), \
         patch.object(student_screen, "get_student_sttendance", return_value=[{"subject_id": 1, "ispresent": True}]):
        at = app(login_type="student", student_data={"student_id": 1, "name": "S"}).run()
    assert not at.exception
    assert len([b for b in at.button if "unenroll" in b.label]) == 2
    assert "<b>1</b> Attended" in "".join(m.value for m in at.markdown)


def test_face_analysis_with_no_enrolled_students_warns():
    from PIL import Image
    client = MagicMock()
    client.table.return_value.select.return_value.eq.return_value.execute.return_value.data = []
    with patch.object(teacher_screen, "get_teacher_subjects", return_value=SUBJECTS), \
         patch.object(teacher_screen, "get_supabase", return_value=client), \
         patch.object(teacher_screen, "predict_attendence", return_value=({}, [], 0)):
        at = app(login_type="teacher", teacher_data={"teacher_id": 1, "name": "T"},
                 attendance_images=[Image.new("RGB", (10, 10))]).run()
        button(at, "Run Face Analysis").click().run()
    assert not at.exception and "No students enrolled" in at.warning[0].value


def test_login_and_register_pages_switch_in_one_click():
    at = app(login_type="teacher").run()
    button(at, "Register Instead").click().run()
    assert any(t.label == "confirm your pass" for t in at.text_input)
    button(at, "Login Instead").click().run()
    assert not any(t.label == "confirm your pass" for t in at.text_input)
    button(at, "Go Back").click().run()
    assert button(at, "Student Portal")


def test_database_outage_shows_a_message():
    import httpx
    with patch.object(teacher_screen, "get_teacher_subjects", side_effect=httpx.ConnectError("down")):
        at = app(login_type="teacher", teacher_data={"teacher_id": 1, "name": "T"}).run()
    assert not at.exception and "cannot be reached" in at.error[0].value


def test_teacher_sees_the_login_page_after_logging_out():
    with patch.object(teacher_screen, "get_teacher_subjects", return_value=SUBJECTS):
        at = app(login_type="teacher", teacher_login_type="dashboard", teacher_data={"teacher_id": 1, "name": "T"}).run()
        button(at, "logout").click().run()
    assert not at.exception and button(at, "Register Instead")
