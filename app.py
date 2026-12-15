from __future__ import annotations

import os
from datetime import date, timedelta
from typing import Any

import streamlit as st

from actions import seed_bookings
from assistant import get_assistant_reply
from policies import COMPLAINT_TYPES_AR, DOCTORS_AR
from schemas import DentalService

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
          radial-gradient(ellipse 290px 220px at 0% 100%, rgba(202, 163, 242, .52), transparent 72%),
          radial-gradient(ellipse 340px 220px at 100% 100%, rgba(155, 229, 244, .58), transparent 72%),
          radial-gradient(ellipse at 50% 0%, rgba(255,255,255,.92), transparent 58%),
          #f4f5ff;
    }
    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stMainBlockContainer"] {
        max-width: 1540px;
        padding-top: 1.8rem;
        padding-bottom: 2rem;
    }
    [data-testid="stChatMessage"] {
        direction: rtl;
        text-align: right;
        border: 1px solid rgba(112, 132, 212, .10);
        border-radius: 30px;
        padding: 1.35rem 1.5rem;
        background: rgba(255, 255, 255, .92);
        box-shadow: 0 14px 36px rgba(75, 91, 174, .10);
        margin-bottom: 1rem;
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
        border: 1px solid rgba(89, 125, 232, .20);
        border-radius: 22px;
        background: rgba(255, 255, 255, .96);
        box-shadow: 0 9px 26px rgba(78, 96, 182, .09);
    }
    [data-testid="stChatInput"] > div:focus-within {
        border-color: #4380f7;
        box-shadow: 0 0 0 3px rgba(67, 128, 247, .13);
    }
    [data-testid="stChatInput"] textarea {
        text-align: right;
    }
    .hero {
        position: relative;
        overflow: hidden;
        min-height: 250px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        direction: rtl;
        text-align: right;
        padding: 1.25rem 2.3rem;
        border-radius: 36px;
        background:
          radial-gradient(circle at 12% 25%, rgba(255,255,255,.17) 0 2px, transparent 3px),
          linear-gradient(112deg, #347bf4 0 43%, #d9b8f5 43% 64%, #fffdf8 64% 100%);
        border: 1px solid rgba(255, 255, 255, .86);
        box-shadow: 0 20px 46px rgba(79, 99, 194, .16);
        margin-bottom: 2rem;
    }
    .hero::before {
        content: "";
        position: absolute;
        left: -48px;
        bottom: -96px;
        width: 250px;
        height: 170px;
        border-radius: 50%;
        background: #a9e8f4;
        opacity: .9;
    }
    .hero::after {
        content: "";
        position: absolute;
        right: -38px;
        bottom: -72px;
        width: 170px;
        height: 105px;
        border-radius: 50% 50% 0 0;
        background: #ffe091;
        transform: rotate(-13deg);
    }
    .hero-copy {
        position: relative;
        z-index: 2;
        flex: 1;
        padding: 1rem 1.2rem;
        text-align: center;
    }
    .hero-brand {
        color: #3175ee;
        font-size: clamp(3rem, 6vw, 5rem);
        font-weight: 800;
        line-height: 1.05;
        letter-spacing: -.045em;
    }
    .hero-subtitle {
        margin-top: .5rem;
        color: #2867cf;
        font-size: clamp(1.05rem, 2vw, 1.45rem);
        font-weight: 700;
    }
    .hero-smile {
        width: 68px;
        height: 15px;
        margin: .45rem auto 0;
        border-bottom: 6px solid #347bf4;
        border-radius: 0 0 50% 50%;
    }
    .hero-mascot {
        position: relative;
        z-index: 2;
        flex: 0 0 42%;
        min-height: 215px;
        display: grid;
        place-items: center;
    }
    .hero-tooth {
        font-size: clamp(7rem, 13vw, 11rem);
        line-height: 1;
        filter: drop-shadow(0 16px 13px rgba(18, 45, 114, .28));
        transform: rotate(-7deg);
        animation: tooth-bob 4.2s ease-in-out infinite;
    }
    .hero-spark {
        position: absolute;
        color: #ffda67;
        font-size: 2.8rem;
        font-weight: 800;
    }
    .hero-spark-one { top: 16%; right: 21%; transform: rotate(14deg); }
    .hero-spark-two { top: 30%; left: 18%; color: #bed0ff; font-size: 2.1rem; }
    .hero-heart {
        position: absolute;
        top: 12%;
        left: 38%;
        color: rgba(197, 219, 255, .48);
        font-size: 4.2rem;
        line-height: 1;
    }
    @keyframes tooth-bob {
        0%, 100% { transform: translateY(0) rotate(-7deg); }
        50% { transform: translateY(-7px) rotate(-4deg); }
    }
    .quick-actions-title {
        direction: rtl;
        text-align: center;
        color: #3475e8;
        font-size: 1.4rem;
        font-weight: 800;
        margin-bottom: 1rem;
    }
    .quick-actions-title::before,
    .quick-actions-title::after {
        content: "";
        display: inline-block;
        width: 3.4rem;
        height: 2px;
        margin: 0 1rem .35rem;
        background: #a9c2ff;
    }
    .stButton > button {
        border-radius: 24px;
        border: 1px solid rgba(117, 139, 227, .12);
        min-height: 4rem;
        color: #27386c;
        background: linear-gradient(180deg, #fff 0%, #fdfdff 100%);
        font-weight: 600;
        font-size: 1.05rem;
        box-shadow: 0 9px 22px rgba(77, 95, 183, .12);
        transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease;
    }
    .stButton > button:hover {
        border-color: rgba(82, 128, 241, .48);
        color: #235fc6;
        box-shadow: 0 13px 27px rgba(77, 95, 183, .18);
        transform: translateY(-2px);
    }
    hr {
        height: 1px;
        border: 0;
        background: linear-gradient(90deg, transparent, rgba(142, 161, 231, .36), transparent);
        margin: 2rem 0;
    }
    @media (max-width: 700px) {
        [data-testid="stMainBlockContainer"] { padding: 1rem .75rem 1.4rem; }
        .hero { min-height: 170px; padding: .7rem; border-radius: 26px; }
        .hero-copy { padding: .6rem .3rem; }
        .hero-mascot { flex-basis: 38%; min-height: 150px; }
        .hero-spark-one { top: 15%; right: 10%; font-size: 1.8rem; }
        .hero-spark-two { top: 28%; left: 8%; font-size: 1.5rem; }
        .hero-heart { font-size: 2.8rem; }
        .quick-actions-title::before,
        .quick-actions-title::after { width: 1.6rem; margin-inline: .5rem; }
        .stButton > button { min-height: 3.7rem; padding: .35rem .45rem; font-size: .9rem; }
    }
    @media (prefers-reduced-motion: reduce) {
        .hero-tooth { animation: none; }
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
                    "أهلًا بك! أنا **مفيد** 👋\n\n"
                    "أساعدك في حجز موعد أو تعديل موعدك أو إلغائه.\n\n"
                    "**كيف أقدر أساعدك اليوم؟**"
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


def render_flow_options() -> str | None:
    flow = st.session_state.flow or {}
    pending = st.session_state.pending_action or {}
    if flow.get("type") == "complaint":
        if not flow.get("complaint_type"):
            columns = st.columns(3)
            for index, (category, label) in enumerate(COMPLAINT_TYPES_AR.items()):
                if columns[index % 3].button(label, key=f"complaint_{category}", use_container_width=True):
                    return label
        if st.button("إلغاء الشكوى", key="cancel_complaint"):
            return "إلغاء الشكوى"
    elif pending.get("type") == "create" and pending.get("doctor_first"):
        confirm, cancel = st.columns(2)
        if confirm.button("نعم، أؤكد الحجز", key="confirm_doctor_booking"):
            return "نعم"
        if cancel.button("إلغاء الحجز", key="cancel_doctor_booking"):
            return "لا"
    elif flow.get("choosing_doctor"):
        columns = st.columns(len(DOCTORS_AR) + 1)
        for index, doctor in enumerate(DOCTORS_AR):
            if columns[index].button(
                f"{doctor['name']} — {doctor['specialty']}",
                key=f"choose_doctor_{index}",
                use_container_width=True,
            ):
                return doctor["name"]
        if columns[-1].button("بدون تفضيل", key="no_doctor_preference", use_container_width=True):
            return "بدون تفضيل"
    elif flow.get("doctor_first") and not pending:
        if not flow.get("service"):
            columns = st.columns(len(DentalService))
            for column, service in zip(columns, DentalService):
                if column.button(service.value, key=f"choose_{service.name}", use_container_width=True):
                    return service.value
        elif not flow.get("date") or not flow.get("time"):
            with st.form("doctor_booking_datetime"):
                date_column, time_column = st.columns(2)
                chosen_date = date_column.date_input("تاريخ الموعد", value=None, min_value=date.today())
                chosen_time = time_column.time_input("وقت الموعد", value=None, step=timedelta(minutes=1))
                submitted = st.form_submit_button("متابعة")
                if submitted:
                    if chosen_date is None or chosen_time is None:
                        st.error("اختر تاريخ الموعد ووقته للمتابعة.")
                    else:
                        return f"{chosen_date.isoformat()} {chosen_time.strftime('%H:%M')}"
    return None


def main() -> None:
    init_state()
    try:
        api_key = st.secrets.get("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
    except FileNotFoundError:
        api_key = os.getenv("OPENAI_API_KEY")
    if not isinstance(api_key, str) or not api_key.strip():
        api_key = None
        st.warning("لم يُضف مفتاح OpenAI بعد؛ يعمل المساعد بالقواعد المحلية المحدودة.")
    else:
        api_key = api_key.strip()
    st.caption(
        "عرض افتراضي: قد تُرسل بعض الرسائل إلى OpenAI عند تفعيل الربط. "
        "لا تُدخل معلومات صحية أو شخصية حساسة."
    )

    st.markdown(
        """
        <div class="hero">
          <div class="hero-copy">
            <div class="hero-brand">مفيد</div>
            <div class="hero-subtitle">مساعدك في حجز مواعيد العيادة</div>
            <div class="hero-smile"></div>
          </div>
          <div class="hero-mascot" aria-hidden="true">
            <span class="hero-tooth">🦷</span>
            <span class="hero-spark hero-spark-one">✦</span>
            <span class="hero-spark hero-spark-two">✦</span>
            <span class="hero-heart">♡</span>
          </div>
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
            ("👩‍⚕️ اختر الطبيب", "أريد تحديد الطبيب"),
            ("🆘 مساعدة", "أريد تقديم شكوى"),
        ]
        complaint_in_progress = (st.session_state.flow or {}).get("type") == "complaint"
        for start in range(0, len(quick_actions), 3):
            columns = st.columns(3)
            for column, (label, action_prompt) in zip(columns, quick_actions[start:start + 3]):
                if column.button(
                    label,
                    disabled=complaint_in_progress and action_prompt != "أريد تقديم شكوى",
                    use_container_width=True,
                ):
                    prompt = action_prompt

    st.markdown("---")
    for message in st.session_state.messages:
        render_message(message)

    if not prompt:
        prompt = render_flow_options()
    typed_prompt = st.chat_input("اكتب رسالتك هنا…")
    prompt = typed_prompt or prompt

    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        render_message(st.session_state.messages[-1])

        with st.chat_message("assistant", avatar="🦷"):
            with st.spinner(
                "مفيد يجهّز الرد…"
            ):
                reply = get_assistant_reply(prompt, st.session_state, api_key)
                st.markdown(reply)
        st.session_state.messages.append({"role": "assistant", "content": reply})
        st.rerun()


if __name__ == "__main__":
    main()
