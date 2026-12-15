from __future__ import annotations

from typing import Any

import streamlit as st

from actions import seed_bookings
from assistant import get_assistant_reply

st.set_page_config(
    page_title="مفيد | مساعد العيادة",
    page_icon="🦷",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    html, body, [class*="css"] { font-family: "Tahoma", "Arial", sans-serif; }
    [data-testid="stAppViewContainer"] {
        direction: rtl;
        background:
          radial-gradient(ellipse at 8% 7%, rgba(189, 157, 92, .13), transparent 29%),
          radial-gradient(ellipse at 94% 24%, rgba(29, 112, 91, .08), transparent 34%),
          #f6f5f0;
    }
    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stMainBlockContainer"] {
        max-width: 1320px;
        padding-top: 2rem;
        padding-bottom: 2rem;
    }
    [data-testid="stChatMessage"] {
        direction: rtl;
        text-align: right;
        border: 1px solid rgba(26, 73, 62, .10);
        border-radius: 22px;
        padding: 1.1rem 1.35rem;
        background: rgba(255, 255, 255, .88);
        box-shadow: 0 12px 30px rgba(25, 55, 46, .055);
        transition: border-color .2s ease, box-shadow .2s ease;
    }
    [data-testid="stChatMessage"]:hover {
        border-color: rgba(188, 154, 88, .42);
        box-shadow: 0 15px 34px rgba(25, 55, 46, .08);
    }
    [data-testid="stMain"] [data-testid="stMarkdownContainer"] {
        direction: rtl;
        text-align: right;
    }
    [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] {
        direction: rtl;
        text-align: right;
    }
    [data-testid="stChatInput"] {
        direction: rtl;
    }
    [data-testid="stChatInput"] > div {
        border: 1px solid rgba(26, 73, 62, .16);
        border-radius: 20px;
        background: rgba(255, 255, 255, .96);
        box-shadow: 0 10px 28px rgba(25, 55, 46, .08);
    }
    [data-testid="stChatInput"] > div:focus-within {
        border-color: #b89554;
        box-shadow: 0 0 0 3px rgba(184, 149, 84, .15);
    }
    [data-testid="stChatInput"] textarea {
        text-align: right;
    }
    .hero {
        position: relative;
        overflow: hidden;
        min-height: 190px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        direction: rtl;
        text-align: right;
        padding: 2.2rem 2.7rem;
        border-radius: 30px;
        color: #fffaf0;
        background:
          linear-gradient(112deg, rgba(10, 39, 34, .98), rgba(19, 76, 63, .97) 62%, rgba(27, 96, 76, .96)),
          #123f35;
        border: 1px solid rgba(198, 165, 99, .50);
        margin-bottom: 1.8rem;
        box-shadow: 0 22px 55px rgba(20, 54, 44, .17);
    }
    .hero::before {
        content: "";
        position: absolute;
        left: 7%;
        top: -125px;
        width: 330px;
        height: 330px;
        border-radius: 50%;
        border: 1px solid rgba(222, 194, 133, .22);
        background: radial-gradient(circle, rgba(214, 182, 112, .17), rgba(214, 182, 112, 0) 68%);
        pointer-events: none;
    }
    .hero::after {
        content: "";
        position: absolute;
        left: 17%;
        bottom: -72px;
        width: 170px;
        height: 170px;
        border: 1px solid rgba(245, 231, 194, .13);
        border-radius: 42px;
        transform: rotate(35deg);
        pointer-events: none;
    }
    .hero-copy { position: relative; z-index: 1; }
    .hero-mark {
        position: relative;
        z-index: 1;
        display: grid;
        place-items: center;
        width: 104px;
        height: 104px;
        margin-left: 1.2rem;
        border: 1px solid rgba(236, 214, 162, .46);
        border-radius: 30px;
        color: #e6cc91;
        background: linear-gradient(145deg, rgba(255,255,255,.14), rgba(255,255,255,.04));
        box-shadow: inset 0 1px 0 rgba(255,255,255,.18), 0 15px 35px rgba(0,0,0,.12);
        font-size: 3.2rem;
        animation: mark-float 5s ease-in-out infinite;
    }
    @keyframes mark-float {
        0%, 100% { transform: translateY(0); }
        50% { transform: translateY(-5px); }
    }
    .hero h1 {
        margin: 0;
        color: #fffaf0;
        font-size: clamp(1.8rem, 3.2vw, 2.8rem);
        font-weight: 700;
        letter-spacing: -.035em;
        text-align: right;
        text-shadow: 0 2px 18px rgba(0, 0, 0, .13);
    }
    .quick-actions-title {
        direction: rtl;
        text-align: center;
        color: #234a40;
        font-size: 1.25rem;
        font-weight: 700;
        margin-bottom: 1rem;
    }
    .stButton > button {
        border-radius: 17px;
        border: 1px solid rgba(26, 73, 62, .14);
        min-height: 3.15rem;
        color: #183e34;
        background: linear-gradient(180deg, #fff 0%, #fbfaf6 100%);
        font-weight: 600;
        box-shadow: 0 7px 20px rgba(25, 55, 46, .055);
        transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease;
    }
    .stButton > button:hover {
        border-color: rgba(184, 149, 84, .72);
        color: #123c32;
        box-shadow: 0 12px 25px rgba(25, 55, 46, .11);
        transform: translateY(-2px);
    }
    hr {
        height: 1px;
        border: 0;
        background: linear-gradient(90deg, transparent, rgba(184,149,84,.42), rgba(26,73,62,.13), transparent);
        margin: 1.8rem 0;
    }
    @media (max-width: 700px) {
        [data-testid="stMainBlockContainer"] { padding: 1rem .8rem; }
        .hero { min-height: 145px; padding: 1.4rem; border-radius: 23px; }
        .hero-mark { width: 72px; height: 72px; border-radius: 22px; font-size: 2.3rem; }
    }
    @media (prefers-reduced-motion: reduce) {
        .hero-mark { animation: none; }
        .stButton > button { transition: none; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def init_state() -> None:
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": (
                    "أهلًا بك! أنا **مفيد** 🦷\n\n"
                    "أستطيع مساعدتك في حجز موعد أو تعديل حجز تجريبي أو إلغائه، "
                    "والإجابة عن سياسة عدم الحضور."
                ),
            }
        ]
    if "bookings" not in st.session_state:
        st.session_state.bookings = seed_bookings()
    if "pending_action" not in st.session_state:
        st.session_state.pending_action = None
    if "flow" not in st.session_state:
        st.session_state.flow = None


def render_message(message: dict[str, Any]) -> None:
    avatar = "🦷" if message["role"] == "assistant" else "🙂"
    with st.chat_message(message["role"], avatar=avatar):
        st.markdown(message["content"])


def main() -> None:
    init_state()

    st.markdown(
        """
        <div class="hero">
          <div class="hero-copy">
            <h1>مفيد، معك خطوة بخطوة</h1>
          </div>
          <div class="hero-mark" aria-hidden="true">🦷</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    prompt = None
    _, shortcuts, _ = st.columns([1, 5, 1])
    with shortcuts:
        st.markdown(
            '<div class="quick-actions-title">اختصارات سريعة</div>',
            unsafe_allow_html=True,
        )
        quick_actions = [
            ("📅 احجز موعدًا", "أريد حجز موعد"),
            ("🔄 غيّر موعدي", "أريد إعادة جدولة الحجز MF-2048"),
            ("✖️ ألغِ موعدي", "أريد إلغاء الحجز MF-2048"),
        ]
        columns = st.columns(len(quick_actions))
        for column, (label, action_prompt) in zip(columns, quick_actions):
            if column.button(
                label,
                use_container_width=True,
            ):
                prompt = action_prompt

    st.markdown("---")
    for message in st.session_state.messages:
        render_message(message)

    typed_prompt = st.chat_input("اكتب رسالتك هنا…")
    prompt = typed_prompt or prompt

    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        render_message(st.session_state.messages[-1])

        with st.chat_message("assistant", avatar="🦷"):
            with st.spinner("مفيد يجهّز الرد…"):
                reply = get_assistant_reply(prompt, st.session_state)
                st.markdown(reply)
        st.session_state.messages.append({"role": "assistant", "content": reply})
        st.rerun()


if __name__ == "__main__":
    main()
