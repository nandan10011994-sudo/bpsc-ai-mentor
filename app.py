import datetime
import streamlit as st
from agent_backend import (
    BPSC_SYLLABUS_CATEGORIES,
    run_bpsc_agent,
    extract_text_from_pdfs,
    create_study_alarm_ics
)

st.set_page_config(page_title="BPSC CCE Prelims AI Mentor", page_icon="🎯", layout="wide")

if "study_vault" not in st.session_state:
    st.session_state.study_vault = []

st.title("🎯 BPSC CCE Prelims AI Preparation Agent")
st.caption("Dedicated BPSC Mentor: Official Bihar Govt Portals, Top BPSC Institutes (Drishti, KGS, Perfection, Eduteria), Syllabus Vault & Mobile Alarms.")

with st.sidebar:
    st.header("1. Choose Study Mode")
    mode = st.radio(
        "Select Mode:",
        [
            "Doubt Solver",
            "MCQ Generator (Prelims Pattern)",
            "Current Affairs & Bihar Budget Brief",
            "PYQ Trend & High-Yield Analysis",
            "Auto-Segregate & Categorize Material"
        ]
    )

    st.divider()
    st.header("2. Trusted Source Lock")
    use_web = st.checkbox("Enable Targeted Source Search", value=True)
    search_scope = st.selectbox(
        "Restrict Search To:",
        [
            "Combined (Govt Portals + Top BPSC Institutes)",
            "Top BPSC Institutes (Drishti, KGS, Perfection, Eduteria)",
            "Only Official Govt & BPSC Portals"
        ],
        disabled=not use_web
    )

    st.divider()
    st.header("3. AI Engine & Syllabus")
    engine_choice = st.selectbox(
        "AI Power / Speed:",
        [
            "Auto (Smart Routing)",
            "Pro — Deep Analysis (Hydrogen/Carbon)",
            "Flash — Super Fast (Neon)"
        ]
    )
    subject_filter = st.selectbox(
        "Target Subject Filter:",
        ["Auto-Detect Subject"] + BPSC_SYLLABUS_CATEGORIES
    )

    st.divider()
    st.header("4. Upload Extra Notes / PDFs")
    uploaded_pdfs = st.file_uploader(
        "Upload PDFs (in addition to repo 'bpsc_notes/' folder)",
        type=["pdf"],
        accept_multiple_files=True
    )
    pdf_text = ""
    if uploaded_pdfs:
        with st.spinner("Reading PDFs..."):
            pdf_text = extract_text_from_pdfs(uploaded_pdfs)
        st.success(f"Loaded {len(uploaded_pdfs)} PDF(s)!")

tab1, tab2, tab3 = st.tabs(["🎯 AI Mentor & Study", "🗂️ Segregated Vault", "⏰ Mobile Study Alarm"])

with tab1:
    user_input = st.text_area(
        "Enter your BPSC topic, question, or paste raw study notes to categorize:",
        placeholder="Example: Bihar Budget 2026-27 highlights / Champaran Satyagraha / Bihar Economic Survey per capita income...",
        height=120
    )

    if st.button("Run BPSC Mentor", type="primary"):
        if not user_input.strip() and not pdf_text:
            st.warning("Please enter a topic, paste notes, or upload a PDF first.")
        else:
            prompt_to_send = user_input if user_input.strip() else "Categorize and analyze the uploaded PDF material for BPSC Prelims."
            with st.spinner("Fetching from trusted BPSC sources & generating response..."):
                result = run_bpsc_agent(
                    prompt_to_send,
                    mode,
                    subject_filter,
                    pdf_text,
                    use_web,
                    search_scope,
                    engine_choice
                )
                st.markdown(result)

                st.session_state.study_vault.append({
                    "time": datetime.datetime.now().strftime("%d %b, %I:%M %p"),
                    "subject": subject_filter,
                    "mode": mode,
                    "topic": prompt_to_send[:60] + ("..." if len(prompt_to_send) > 60 else ""),
                    "content": result
                })
                st.toast("Saved to Segregated Vault!", icon="✅")

with tab2:
    st.subheader("🗂️ Your Categorized Study Material & Saved Outputs")
    if not st.session_state.study_vault:
        st.info("No saved notes yet. Run any query, MCQ set, or categorization in the first tab to store it here!")
    else:
        filter_view = st.selectbox(
            "Filter Vault by Subject:",
            ["All Subjects"] + BPSC_SYLLABUS_CATEGORIES
        )
        for item in reversed(st.session_state.study_vault):
            if filter_view == "All Subjects" or item["subject"] == filter_view:
                with st.expander(f"📌 [{item['mode']}] {item['subject']} — {item['topic']} ({item['time']})"):
                    st.markdown(item["content"])

with tab3:
    st.subheader("⏰ Set Mobile Study & Follow-Up Alarm")
    st.write("Schedule your revision session and download a 1-tap alarm reminder directly to your phone's Calendar.")

    col1, col2 = st.columns(2)
    with col1:
        alarm_subject = st.selectbox("Subject to Revise:", BPSC_SYLLABUS_CATEGORIES, key="alarm_subj")
        alarm_topic = st.text_input("Specific Topic / Target:", placeholder="e.g., Bihar Economic Survey + 50 PYQs")
    with col2:
        alarm_date = st.date_input("Revision Date:", datetime.date.today() + datetime.timedelta(days=1))
        alarm_time = st.time_input("Alarm Time:", datetime.time(7, 0))
        duration = st.slider("Study Duration (minutes):", 15, 180, 45, step=15)

    if alarm_topic.strip():
        ics_data = create_study_alarm_ics(alarm_topic, alarm_subject, alarm_date, alarm_time, duration)
        st.download_button(
            label="📲 Add Alarm & Follow-Up to My Phone",
            data=ics_data,
            file_name="bpsc_study_alarm.ics",
            mime="text/calendar",
            type="primary"
        )
        st.caption("Tap this button on your phone and open the downloaded file to set a ringing notification in Google Calendar / Apple Calendar 5 minutes before your study session.")
    else:
        st.info("Enter a topic above to generate your mobile study alarm.")



