import streamlit as st
from pathlib import Path
import tempfile
from unlocker import ExcelUnlocker

st.set_page_config(
    page_title="Excel Unlocker",
    page_icon="🔓",
    layout="centered"
)

# Session State
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "user_email" not in st.session_state:
    st.session_state.user_email = ""
if "unlocked_bytes" not in st.session_state:
    st.session_state.unlocked_bytes = None
if "unlocked_name" not in st.session_state:
    st.session_state.unlocked_name = None
if "_last_upload" not in st.session_state:
    st.session_state._last_upload = None


def login_page():
    st.title("🔓 Excel Unlocker")
    st.subheader("Login with your email")

    with st.form("login_form"):
        email = st.text_input("Email address", placeholder="you@example.com")
        submit = st.form_submit_button("Login", use_container_width=True, type="primary")

        if submit:
            email = email.strip().lower()
            if not email:
                st.error("Please enter your email.")
            elif "@" not in email or "." not in email:
                st.error("Please enter a valid email address.")
            else:
                st.session_state.logged_in = True
                st.session_state.user_email = email
                st.success("Login successful!")
                st.rerun()


def main_app():
    st.title("🔓 Excel Unlocker")
    st.write(f"Welcome, **{st.session_state.user_email}**")

    if st.button("Logout", type="secondary"):
        st.session_state.logged_in = False
        st.session_state.user_email = ""
        st.session_state.unlocked_bytes = None
        st.session_state.unlocked_name = None
        st.session_state._last_upload = None
        st.rerun()

    st.divider()

    st.subheader("Upload Protected Excel File")
    uploaded_file = st.file_uploader(
        "Choose a .xlsx or .xlsm file",
        type=["xlsx", "xlsm"]
    )

    col1, col2, col3 = st.columns(3)
    with col1:
        remove_workbook = st.checkbox("Remove Workbook Protection", value=True)
    with col2:
        remove_worksheet = st.checkbox("Remove Sheet Protection", value=True)
    with col3:
        remove_vba = st.checkbox("Remove VBA Protection", value=False)

    if uploaded_file is not None:
        if st.session_state._last_upload != uploaded_file.name:
            st.session_state.unlocked_bytes = None
            st.session_state.unlocked_name = None
            st.session_state._last_upload = uploaded_file.name

    if uploaded_file is not None:
        if st.button("🚀 Unlock File", type="primary", use_container_width=True):
            with st.spinner("Unlocking file..."):
                try:
                    with tempfile.TemporaryDirectory() as tmpdir:
                        input_path = Path(tmpdir) / uploaded_file.name
                        input_path.write_bytes(uploaded_file.getbuffer())

                        unlocker = ExcelUnlocker(str(input_path))
                        output_path = unlocker.unlock(
                            remove_workbook=remove_workbook,
                            remove_worksheet=remove_worksheet,
                            remove_vba=remove_vba,
                        )

                        unlocked_data = Path(output_path).read_bytes()
                        unlocked_name = Path(output_path).name

                    st.session_state.unlocked_bytes = unlocked_data
                    st.session_state.unlocked_name = unlocked_name
                    st.success("File unlocked successfully!")

                except Exception as e:
                    st.error(f"Error: {str(e)}")
                    st.session_state.unlocked_bytes = None
                    st.session_state.unlocked_name = None

    if st.session_state.unlocked_bytes is not None:
        name = st.session_state.unlocked_name or "unlocked.xlsx"
        mime = (
            "application/vnd.ms-excel.sheet.macroEnabled.12"
            if name.lower().endswith(".xlsm")
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        st.download_button(
            label="⬇️ Download Unlocked File",
            data=st.session_state.unlocked_bytes,
            file_name=name,
            mime=mime,
            use_container_width=True,
        )


if st.session_state.logged_in:
    main_app()
else:
    login_page()
