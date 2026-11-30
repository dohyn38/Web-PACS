import streamlit as st

from core.roles import ROLE_LABELS
from services import auth, guard
from services.store import FirestoreStore
from ui import render_ui


st.set_page_config(page_title="Web PACS", layout="wide")


@st.cache_resource
def get_store():
    credentials = dict(st.secrets["firebase_service_account"])
    return FirestoreStore(auth.init_firebase(credentials))


try:
    store = get_store()
    api_key = st.secrets["firebase_web_api_key"]
except Exception:
    st.error(".streamlit/secrets.toml의 Firebase 연결 설정을 확인하세요.")
    st.stop()

user = st.session_state.get("pacs_login")
if user is None:
    st.title("Web PACS 로그인")
    with st.form("pacs_login_form", clear_on_submit=True):
        email = st.text_input("이메일")
        password = st.text_input("비밀번호", type="password")
        if st.form_submit_button("로그인", type="primary"):
            try:
                st.session_state["pacs_login"] = auth.login(store, email, password, api_key)
            except (auth.LoginFailed, guard.AuthError) as error:
                st.error(str(error))
            except Exception:
                st.error("로그인 정보를 확인하지 못했습니다. 잠시 후 다시 시도하세요.")
            else:
                st.rerun()
    st.stop()

try:
    user = auth.revalidate(store, user)
except guard.AuthError as error:
    st.session_state.clear()
    st.warning(str(error))
    if st.button("로그인 화면으로"):
        st.rerun()
    st.stop()
except Exception:
    st.error("로그인 정보를 확인하지 못했습니다. 잠시 후 다시 시도하세요.")
    st.stop()

with st.sidebar:
    st.caption(ROLE_LABELS[user["role"]])
    if st.button("로그아웃"):
        st.session_state.clear()
        st.rerun()

render_ui(user, store=store)
