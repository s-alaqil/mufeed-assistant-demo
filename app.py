def main() -> None:
    init_state()
    api_key = get_gemini_api_key()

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

    if api_key:
        st.caption(
            "يعمل المساعد عبر نموذج Google Gemini؛ لا تكتب بيانات شخصية أو طبية."
        )
    else:
        st.info(
            "لم يتم إعداد مفتاح Gemini بعد؛ يعمل البوت مؤقتًا بالقواعد. "
            "أضف GEMINI_API_KEY في إعدادات Secrets لتفعيل النموذج."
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
            with st.spinner(
                "مفيد يتواصل مع النموذج (مهلة 15 ثانية، ثم يحاول الرد محليًا)…"
            ):
                reply = get_assistant_reply(
                    prompt,
                    st.session_state,
                    api_key=api_key,
                )
                st.markdown(reply)
        st.session_state.messages.append({"role": "assistant", "content": reply})
        st.rerun()


if __name__ == "__main__":
    main()
