import io
import numpy as np
import streamlit as st

SAMPLE_RATE = 16000
MIN_SEGMENT_SECONDS = 0.5


@st.cache_resource
def load_voice_encoder():
    from resemblyzer import VoiceEncoder

    return VoiceEncoder()


def load_audio(audio_bytes):
    import librosa

    audio,_ = librosa.load(io.BytesIO(audio_bytes),sr=SAMPLE_RATE)
    return audio


def embed(audio):
    from resemblyzer import preprocess_wav

    return load_voice_encoder().embed_utterance(preprocess_wav(audio))


def get_voice_embeddings(audio_bytes):
    try:
        return embed(load_audio(audio_bytes)).tolist()
    except Exception as e:
        print(f"Voice embedding failed: {type(e).__name__}: {e}")
        st.toast("⚠️ Your voice could not be processed, so voice attendance is not set up.")
        return None


def identify_speaker(new_embedding, candidates_dict, treshold=0.65):
    """Return (student id, score) for the best match, or (None, score) if it is too weak."""
    if new_embedding is None or not candidates_dict:
        return None, 0.0
    best_sid = None
    best_score = -1.0
    for sid, stored_embedding in candidates_dict.items():
        if stored_embedding:
            similarity = float(np.dot(new_embedding, stored_embedding))
            if similarity > best_score:
                best_score = similarity
                best_sid = sid

    if best_score >= treshold:
        return best_sid, best_score
    return None, best_score


def process_bulk_audio(audio_bytes,candidates_dict,threshold=0.65):
    try:
        import librosa

        audio = load_audio(audio_bytes)
        identified_results = {}

        for start,end in librosa.effects.split(audio, top_db=30):
            if (end-start) < SAMPLE_RATE*MIN_SEGMENT_SECONDS:
                continue

            sid , score = identify_speaker(embed(audio[start:end]),candidates_dict,threshold)

            if sid is not None:
                if sid not in identified_results or score > identified_results[sid]:
                    identified_results[sid] = score
        return identified_results
    except Exception as e:
        print(f"Bulk audio failed: {type(e).__name__}: {e}")
        st.error("Bulk Processing Error")
        return {}
