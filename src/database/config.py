import streamlit as st

@st.cache_resource
def get_supabase():
    from supabase import ClientOptions, create_client

    return create_client(
        st.secrets["SUPABASE_URL"],
        st.secrets["SUPABASE_KEY"],
        options=ClientOptions(postgrest_client_timeout=15),
    )
