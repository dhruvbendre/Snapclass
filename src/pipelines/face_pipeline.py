import numpy as np
import streamlit as st

from src.database.db import get_face_profiles

MATCH_THRESHOLD = 0.6   # largest face distance that still counts as the same person
MAX_IMAGE_SIDE = 1600   # larger photos are shrunk first: dlib's memory use grows with size


@st.cache_resource
def load_dlib_models():
    import dlib
    import face_recognition_models

    detector = dlib.get_frontal_face_detector()

    sp = dlib.shape_predictor(
        face_recognition_models.pose_predictor_model_location()
    )

    facerec = dlib.face_recognition_model_v1(
        face_recognition_models.face_recognition_model_location()
    )

    return detector,sp,facerec


def load_photo(file):
    """Open a photo upright and as RGB, no larger than the detector needs."""
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(Image.open(file)).convert("RGB")
    img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    return img


def get_face_embeddings(image_np):
    detector,sp,facerec = load_dlib_models()
    faces = detector(image_np,1)

    encoding = []

    for face in faces:
        shape = sp(image_np,face)
        face_descriptor = facerec.compute_face_descriptor(image_np,shape,1)
        encoding.append(np.array(face_descriptor))
    return encoding


@st.cache_resource(ttl=600)
def get_trained_model():
    """Every stored face embedding with its student id, or None if there are none."""
    X = []
    y = []

    for student in get_face_profiles():
        if student.get('face_embeddings'):
            # A student may have one embedding or a list of them.
            for embedding in np.atleast_2d(np.array(student['face_embeddings'], dtype=float)):
                X.append(embedding)
                y.append(int(student['student_id']))

    if not X:
        return None

    return {"X": np.array(X), "y": y}


def train_classifier():
    get_trained_model.clear()
    return bool(get_trained_model())


def predict_attendence(class_image_np):
    encodings = get_face_embeddings(class_image_np)
    detected_student = {}
    model_data = get_trained_model()
    if not model_data:
        return detected_student,[],len(encodings)

    # Nearest stored face wins. This works the same with one student or many.
    for encoding in encodings:
        distances = np.linalg.norm(model_data["X"] - encoding, axis=1)
        best = int(np.argmin(distances))
        if distances[best] <= MATCH_THRESHOLD:
            detected_student[model_data["y"][best]] = True

    return detected_student,sorted(set(model_data["y"])),len(encodings)
