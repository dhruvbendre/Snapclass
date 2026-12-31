import streamlit as st
import segno
import io
from urllib.parse import quote

@st.dialog("Share class link")
def share_subject_dialog(subject_name,subject_code):
    
    app_domain = "https://snapclassprojectpro.streamlit.app"
    join_url = f"{app_domain}/?join-code={quote(subject_code)}"
    st.header("Scan To Join")

    qr = segno.make(join_url)

    out = io.BytesIO()
    
    qr.save(out,kind="png",scale=10,border=1)

    col1 , col2 = st.columns(2)
    with col1:
        st.markdown("### copy link")
        st.code(join_url, language="text")
        st.code(subject_code, language="text")
        st.info("copy this link to share on whattsap or email")
    with col2:
        st.markdown("### Scan to Join")
        st.image(out.getvalue(),caption="QRCODE for class joining")





    