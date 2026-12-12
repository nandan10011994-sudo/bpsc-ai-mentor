import datetime
import streamlit as st
from agent_backend import (
    BPSC_SYLLABUS_CATEGORIES,
    run_bpsc_agent,
    index_permanent_library,
    index_uploaded_pdfs,
    create_study_alarm_ics,
    generate_notes_from_custom_sources
)

st.set_page_config(page_title="BPSC CCE Prelims AI Mentor", page_icon="🎯", layout="wide")

if "study_vault" not in st.session_state:
    st.session_state.study_vault = []

if "custom_sources" not in st.session_state:
    st.session_state.custom_sources = [
        {
            "name": "Bihar Govt PRD Press Releases",
            "type": "Website Link (URL)",
            "value": "https://state.bihar.gov.in/prdbihar/"
        }
    ]

st.title("🎯 BPSC CCE Prelims AI Teacher & Study Hub")
st.caption("Hindi & English Bilingual BPSC Mentor: Multi-Book Library, Custom Source Vault, Official Portals & Mobile Alarms.")

with st.sidebar:
    st.header("🌐 Language / भाषा")
    language_choice = st.radio(
        "Output Language:",
        ["Bilingual (Hindi + English)", "Hindi (हिन्दी)", "English"],
        horizontal=False
    )

    st.divider()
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
    st.header("4. eBook & PDF Library")
    repo_pages = index_permanent_library()
    if repo_pages:
        st.success(f"📚 Permanent Library Active: {len(repo_pages)} pages indexed from 'bpsc_notes/'")
    else:
        st.info("💡 Tip: Add PDFs to 'bpsc_notes/' in GitHub for permanent 200+ MB storage.")

    uploaded_pdfs = st.file_uploader(
        "Upload Extra eBooks / PYQ PDFs:",
        type=["pdf"],
        accept_multiple_files=True
    )
    uploaded_pages = []
    if uploaded_pdfs:
        with st.spinner("Indexing uploaded PDFs..."):
            uploaded_pages = index_uploaded_pdfs(uploaded_pdfs)
        st.success(f"Indexed {len(uploaded_pages)} extra pages!")

tab1, tab2, tab3, tab4 = st.tabs([
    "🎯 AI Teacher & Study",
    "🔗 Custom Source Vault",
    "🗂️ Segregated Notes Vault",
    "⏰ Mobile Study Alarm"
])

with tab1:
    user_input = st.text_area(
        "Enter your BPSC topic, question, or paste raw study notes:",
        placeholder="Example: Bihar Budget highlights / चंपारण सत्याग्रह / Bihar Economic Survey...",
        height=120
    )

    if st.button("Run BPSC Teacher", type="primary"):
        if not user_input.strip() and not uploaded_pages and not repo_pages:
            st.warning("Please enter a topic, paste notes, or upload a PDF first.")
        else:
            prompt_to_send = user_input if user_input.strip() else "Categorize and analyze the loaded PDF material for BPSC Prelims."
            with st.spinner("Searching your eBook library & trusted BPSC sources..."):
                result = run_bpsc_agent(
                    prompt_to_send,
                    mode,
                    subject_filter,
                    uploaded_pages,
                    use_web,
                    search_scope,
                    engine_choice,
                    language_choice
                )
                st.markdown(result)

                st.session_state.study_vault.append({
                    "time": datetime.datetime.now().strftime("%d %b, %I:%M %p"),
                    "subject": subject_filter,
                    "mode": mode,
                    "topic": prompt_to_send[:60] + ("..." if len(prompt_to_send) > 60 else ""),
                    "content": result
                })
                st.toast("Saved to Segregated Notes Vault!", icon="✅")

with tab2:
    st.subheader("🔗 Custom Source Vault (Generate Notes Strictly from Your Chosen Sources)")
    st.write("Add specific article URLs (from Drishti, KGS, PIB, Bihar Govt) or paste your own reference text.")

    with st.expander("➕ Add a New Custom Source to Vault", expanded=True):
        col_a, col_b = st.columns(2)
        with col_a:
            src_name = st.text_input("Source Title:", placeholder="e.g., Drishti Bihar Current Affairs / KGS Notes")
        with col_b:
            src_type = st.selectbox("Source Type:", ["Website Link (URL)", "Pasted Text / Notes"])

        src_value = st.text_area(
            "Paste Website URL or Raw Text:",
            placeholder="https://... OR paste copied notes/article text here",
            height=90
        )
        if st.button("Save Source to Vault"):
            if src_name.strip() and src_value.strip():
                st.session_state.custom_sources.append({
                    "name": src_name.strip(),
                    "type": src_type,
                    "value": src_value.strip()
                })
                st.success(f"Added '{src_name}' to your Custom Source Vault!")
            else:
                st.warning("Please enter both a Source Title and URL/Text.")

    st.divider()
    st.markdown("### Select Sources to Generate Notes From:")
    selected_sources = []
    for i, src in enumerate(st.session_state.custom_sources):
        if st.checkbox(f"📌 **{src['name']}** ({src['type']})", value=True, key=f"src_chk_{i}"):
            selected_sources.append(src)

    custom_topic = st.text_input(
        "Specific Focus Topic from these sources (Optional):",
        placeholder="Leave blank to summarize everything, or type e.g. 'Bihar Industrial Policy'"
    )

    if st.button("⚡ Generate BPSC Notes from Selected Sources", type="primary"):
        if not selected_sources:
            st.warning("Please select at least one source checkbox above.")
        else:
            with st.spinner("Reading your selected sources & building BPSC notes..."):
                notes_output = generate_notes_from_custom_sources(
                    selected_sources,
                    custom_topic,
                    subject_filter,
                    engine_choice,
                    language_choice
                )
                st.markdown(notes_output)

                st.session_state.study_vault.append({
                    "time": datetime.datetime.now().strftime("%d %b, %I:%M %p"),
                    "subject": subject_filter,
                    "mode": "Custom Source Notes",
                    "topic": custom_topic if custom_topic.strip() else selected_sources[0]["name"],
                    "content": notes_output
                })
                st.toast("Custom Notes saved to Segregated Notes Vault!", icon="✅")

with tab3:
    st.subheader("🗂️ Your Categorized Study Material & Saved Outputs")
    if not st.session_state.study_vault:
        st.info("No saved notes yet. Run any query or generate notes from your Custom Source Vault to store them here!")
    else:
        filter_view = st.selectbox(
            "Filter Vault by Subject:",
            ["All Subjects"] + BPSC_SYLLABUS_CATEGORIES
        )
        for item in reversed(st.session_state.study_vault):
            if filter_view == "All Subjects" or item["subject"] == filter_view:
                with st.expander(f"📌 [{item['mode']}] {item['subject']} — {item['topic']} ({item['time']})"):
                    st.markdown(item["content"])

with tab4:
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



