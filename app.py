from __future__ import annotations

import os
from typing import Any

import streamlit as st
from openai import (
    APIConnectionError,
    AuthenticationError,
    NotFoundError,
    OpenAI,
    OpenAIError,
    RateLimitError,
)

from actions import seed_bookings
from assistant import get_assistant_reply

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

st.set_page_config(
    page_title="مفيد | مساعد العيادة",
    page_icon="🦷",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    html, body, [class*="css"] {
        font-family: "Tahoma", "Arial", sans-serif;
    }
    [data-testid="stAppViewContainer"] {
        direction: rtl;
        background:
          radial-gradient(ellipse at 92% 0%, rgba(13,148,136,.10), transparent 34%),
          #f5fafa;
    }
    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stSidebar"] {
        direction: rtl;
        border-left: 1px solid #e1eceb;
        border-right: 0;
        background: #ffffff;
    }
    [data-testid="stChatMessage"] {
        direction: rtl;
        text-align: right;
        border: 1px solid #e5eeee;
        border-radius: 18px;
        padding: 1rem 1.1rem;
        box-shadow: 0 5px 18px rgba(20, 70, 75, .035);
    }
    [data-testid="stChatInput"] {
        direction: rtl;
    }
    [data-testid="stChatInput"] textarea {
        text-align: right;
    }
    .hero {
        padding: 1.5rem 1.7rem;
        border-radius: 24px;
        color: #123b3d;
        background: linear-gradient(120deg, #d9f3ee 0%, #effaf8 54%, #ffffff 100%);
        border: 1px solid #d5ece7;
        margin-bottom: 1rem;
    }
    .hero h1 { margin: 0 0 .3rem 0; font-size: 2rem; }
    .hero p { margin: 0; color: #47696a; }
    .demo-badge {
        display: inline-block;
        margin-top: .8rem;
        padding: .25rem .7rem;
        border-radius: 999px;
        color: #11665e;
        background: #c8eee5;
        font-size: .82rem;
        font-weight: 600;
    }
    .stButton > button {
        border-radius: 14px;
        border: 1px solid #d5e8e5;
        min-height: 2.8rem;
        font-weight: 600;
        transition: all .15s ease;
    }
    .stButton > button:hover {
        border-color: #0d9488;
        color: #087c72;
        transform: translateY(-1px);
    }
    div[data-testid="stMetric"] {
        background: #f5fbfa;
        padding: .8rem;
        border: 1px solid #e2efed;
        border-radius: 16px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def get_api_key() -> str | None:
    try:
        secret = st.secrets.get("OPENAI_API_KEY")
    except FileNotFoundError:
        secret = None
    return secret or os.getenv("OPENAI_API_KEY")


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
    if "token_count" not in st.session_state:
        st.session_state.token_count = None
    if "token_text_counted" not in st.session_state:
        st.session_state.token_text_counted = None


@st.cache_resource
def load_tokenizer() -> Any:
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained("Qwen/Qwen3-0.6B")


def render_token_estimator() -> None:
    with st.expander("🔢 حاسبة التوكنات من دفتر Colab"):
        st.caption(
            "تقدير باستخدام Tokenizer الخاص بـ Qwen فقط؛ قد يختلف عن التوكنات "
            "المحاسب عليها لدى مزوّد نموذج المحادثة."
        )
        text = st.text_area("النص المراد تحليله", key="token_text", height=90)
        if st.button("احسب التوكنات", key="count_tokens"):
            if not text.strip():
                st.warning("أدخل نصًا أولًا.")
                return
            try:
                tokenizer = load_tokenizer()
                st.session_state.token_count = len(
                    tokenizer.encode(text, add_special_tokens=False)
                )
                st.session_state.token_text_counted = text
            except (ImportError, OSError, ValueError) as exc:
                st.error(f"تعذر تحميل Tokenizer الخاص بـ Qwen: {exc}")
                return
        if (
            st.session_state.token_count is not None
            and st.session_state.token_text_counted == text
        ):
            st.metric("عدد التوكنات التقريبي", st.session_state.token_count)


def render_sidebar() -> None:
    with st.sidebar:
        st.markdown("## 🦷 مفيد")
        st.caption("مساعد عيادة الأسنان الافتراضية")
        st.markdown("---")
        st.markdown("### جرّب حجزًا جاهزًا")
        demo_booking = next(iter(st.session_state.bookings.values()), None)
        if demo_booking:
            st.markdown(f"**رقم الحجز:** `{demo_booking['booking_id']}`")
            st.write(f"**الخدمة:** {demo_booking['service']}")
            st.write(f"**التاريخ:** {demo_booking['date']}")
            st.write(f"**الوقت:** {demo_booking['time']}")
            status_labels = {
                "confirmed": "مؤكد",
                "cancelled": "ملغي",
                "no_show": "لم يحضر",
            }
            st.write(
                f"**الحالة:** {status_labels.get(demo_booking['status'], demo_booking['status'])}"
            )
        st.info("كل الحجوزات والمدفوعات هنا تجريبية ولا تؤثر على أنظمة حقيقية.")
        st.markdown("---")
        if st.button(
            "🗑️ بدء محادثة جديدة",
            use_container_width=True,
        ):
            st.session_state.messages = [
                {
                    "role": "assistant",
                    "content": "أهلًا بك! كيف أستطيع مساعدتك اليوم؟",
                }
            ]
            st.session_state.pending_action = None
            st.rerun()


def render_message(message: dict[str, Any]) -> None:
    avatar = "🦷" if message["role"] == "assistant" else "🙂"
    with st.chat_message(message["role"], avatar=avatar):
        st.markdown(message["content"])


def main() -> None:
    init_state()
    render_sidebar()

    st.markdown(
        """
        <div class="hero">
          <h1>مفيد، معك خطوة بخطوة 🦷</h1>
          <p>اسأل عن موعدك أو ابدأ حجزًا جديدًا برسالة بسيطة.</p>
          <span class="demo-badge">نسخة تجريبية — لا توجد حجوزات أو مدفوعات حقيقية</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("#### اختصارات سريعة")
    quick_actions = [
        ("📅 احجز موعدًا", "أريد حجز موعد"),
        ("🔄 غيّر موعدي", "أريد إعادة جدولة الحجز MF-2048"),
        ("✖️ ألغِ موعدي", "أريد إلغاء الحجز MF-2048"),
        ("💳 الاسترداد", "ما سياسة الاسترداد للحجز MF-2048؟"),
        ("ℹ️ عدم الحضور", "ما سياسة عدم الحضور؟"),
    ]
    prompt = None
    columns = st.columns(len(quick_actions))
    for column, (label, action_prompt) in zip(columns, quick_actions):
        if column.button(
            label,
            use_container_width=True,
            disabled=not bool(get_api_key()),
        ):
            prompt = action_prompt

    st.markdown("---")
    render_token_estimator()
    for message in st.session_state.messages:
        render_message(message)

    api_key = get_api_key()
    if not api_key:
        st.warning(
            "لتمكين الردود الذكية، أضف OPENAI_API_KEY إلى Streamlit Secrets "
            "أو متغيرات البيئة. لا تضع المفتاح في GitHub ولا ترسله في المحادثة."
        )

    typed_prompt = st.chat_input(
        "اكتب رسالتك هنا…",
        disabled=not bool(api_key),
    )
    prompt = typed_prompt or prompt

    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        render_message(st.session_state.messages[-1])

        with st.chat_message("assistant", avatar="🦷"):
            with st.spinner("مفيد يجهّز الرد…"):
                try:
                    client = OpenAI(api_key=api_key)
                    reply = get_assistant_reply(
                        client,
                        MODEL,
                        st.session_state.messages,
                        st.session_state,
                        prompt,
                    )
                except AuthenticationError:
                    st.error(
                        "مفتاح OpenAI API غير صالح أو ملغى. راجع قيمة "
                        "OPENAI_API_KEY في Secrets الخاصة بهذا التطبيق."
                    )
                    return
                except RateLimitError:
                    st.error(
                        "لا توجد حصة API متاحة أو وصلت إلى حد الاستخدام. "
                        "تحقق من الفوترة والحدود في منصة OpenAI."
                    )
                    return
                except NotFoundError:
                    st.error(
                        f"النموذج «{MODEL}» غير متاح لحسابك. تحقق من "
                        "OPENAI_MODEL أو صلاحية النموذج."
                    )
                    return
                except APIConnectionError:
                    st.error(
                        "تعذر الاتصال بخدمة OpenAI. تحقق من اتصال التطبيق "
                        "وحاول مجددًا."
                    )
                    return
                except OpenAIError as exc:
                    st.error(
                        "رفضت خدمة OpenAI الطلب "
                        f"({type(exc).__name__}, HTTP {exc.status_code or 'غير محدد'}). "
                        "راجع سجل التطبيق في Streamlit لمزيد من التفاصيل."
                    )
                    return
                st.markdown(reply)
        st.session_state.messages.append({"role": "assistant", "content": reply})
        st.rerun()


if __name__ == "__main__":
    main()
