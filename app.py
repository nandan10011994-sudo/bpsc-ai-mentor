import streamlit as st
from agent_backend import run_bpsc_agent, extract_text_from_pdfs

st.set_page_config(page_title="BPSC Prelims AI Mentor", page_icon="🎯", layout="wide")

st.title("🎯 BPSC Prelims AI Preparation Agent")
st.caption("Your personal AI mentor for Bihar GK, Static Syllabus, PYQ Trends & Prelims MCQs.")

with st.sidebar:
    st.header("1. Choose Study Mode")
    mode = st.radio(
        "What do you want to do?",
        [
            "Doubt Solver",
            "MCQ Generator (Prelims Pattern)",
            "Current Affairs & Bihar Budget Brief",
            "PYQ Trend & High-Yield Analysis"
        ]
    )

    st.divider()
    st.header("2. Upload Notes / PYQ PDFs (Optional)")
    uploaded_pdfs = st.file_uploader(
        "Upload Bihar GK, Economic Survey, or PYQ PDFs",
        type=["pdf"],
        accept_multiple_files=True
    )
    pdf_text = ""
    if uploaded_pdfs:
        with st.spinner("Reading your PDFs..."):
            pdf_text = extract_text_from_pdfs(uploaded_pdfs)
        st.success(f"Loaded {len(uploaded_pdfs)} PDF(s) into memory!")

query = st.text_area(
    "Enter your BPSC topic, question, or syllabus theme:",
    placeholder="Example: Champaran Satyagraha and Gandhi's associates in Bihar / Bihar Budget 2026 key schemes / Rivers of North Bihar",
    height=100
)

if st.button("Ask BPSC Mentor", type="primary"):
    if not query.strip():
        st.warning("Please enter a topic or question first.")
    else:
        with st.spinner("Analyzing BPSC syllabus & generating response..."):
            answer = run_bpsc_agent(query, mode, pdf_text)
            st.markdown(answer)
