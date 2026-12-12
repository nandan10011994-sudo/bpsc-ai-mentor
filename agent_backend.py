import os
import re
import urllib.request
from datetime import datetime, timedelta
import streamlit as st
from google import genai
from google.genai import types
from duckduckgo_search import DDGS
from pypdf import PdfReader

BPSC_SYLLABUS_CATEGORIES = [
    "History of India & Bihar (Ancient, Medieval, Modern — ~30-35 Qs)",
    "General Science (Physics, Chemistry, Biology — ~30 Qs)",
    "Current Affairs (Bihar State & National — ~30 Qs)",
    "Bihar Special (History, Geography, Economy, Schemes — ~20-25 Qs)",
    "Geography of India & Bihar (Rivers, Soils, Minerals, Census)",
    "Indian Polity & Bihar Administration (Panchayati Raj, Governance)",
    "Indian Economy & Bihar Budget / Economic Survey",
    "General Mental Ability / Maths (10 Qs)"
]

@st.cache_resource
def get_ai_client():
    api_key = st.secrets.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        st.error("GEMINI_API_KEY not found! Add it in Manage App -> Settings -> Secrets.")
        st.stop()
    return genai.Client(api_key=api_key.strip())

@st.cache_data(ttl=86400, show_spinner=False)
def get_valid_models():
    client = get_ai_client()
    flash_models, pro_models = [], []
    try:
        for m in client.models.list():
            name = m.name.replace("models/", "")
            methods = getattr(m, "supported_generation_methods", None) or getattr(m, "supported_actions", []) or []
            if not methods or "generateContent" in methods:
                if "flash" in name and "image" not in name and "audio" not in name:
                    flash_models.append(name)
                elif "pro" in name and "image" not in name:
                    pro_models.append(name)
    except Exception:
        pass
    return flash_models, pro_models

@st.cache_data(show_spinner=False)
def index_permanent_library() -> list:
    folder_path = "bpsc_notes"
    pages_index = []
    if not os.path.exists(folder_path):
        return pages_index
    for filename in os.listdir(folder_path):
        if filename.lower().endswith(".pdf"):
            try:
                reader = PdfReader(os.path.join(folder_path, filename))
                for page_num, page in enumerate(reader.pages, start=1):
                    text = page.extract_text()
                    if text and len(text.strip()) > 40:
                        pages_index.append({"source": f"{filename} (Page {page_num})", "text": text.strip()})
            except Exception:
                continue
    return pages_index

def index_uploaded_pdfs(uploaded_files) -> list:
    pages_index = []
    for file in uploaded_files:
        try:
            reader = PdfReader(file)
            for page_num, page in enumerate(reader.pages, start=1):
                text = page.extract_text()
                if text and len(text.strip()) > 40:
                    pages_index.append({"source": f"Uploaded: {file.name} (Page {page_num})", "text": text.strip()})
        except Exception:
            continue
    return pages_index

def search_relevant_pages(query: str, all_pages: list, top_k: int = 8) -> str:
    if not all_pages:
        return ""
    keywords = [w.lower() for w in re.findall(r"\w+", query) if len(w) > 2]
    if not keywords:
        return "\n\n".join([f"--- [{p['source']}] ---\n{p['text'][:3500]}" for p in all_pages[:top_k]])
    scored = []
    for page in all_pages:
        score = sum(page["text"].lower().count(kw) for kw in keywords)
        if score > 0:
            scored.append((score, page))
    scored.sort(key=lambda x: x[0], reverse=True)
    top_pages = [p for _, p in scored[:top_k]] or all_pages[:4]
    return "\n\n".join([f"--- [{p['source']}] ---\n{p['text'][:3500]}" for p in top_pages])

@st.cache_data(ttl=3600, show_spinner=False)
def fetch_custom_url_text(url: str) -> str:
    try:
        req = urllib.request.Request(url.strip(), headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=8).read().decode("utf-8", errors="ignore")
        clean = re.sub(r"<script.*?>.*?</script>|<style.*?>.*?</style>", " ", html, flags=re.DOTALL)
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", clean)).strip()
        return f"\n--- CUSTOM URL ({url}) ---\n{text[:12000]}\n"
    except Exception as e:
        return f"\n--- CUSTOM URL ({url}): Could not fetch ({e}) ---\n"

@st.cache_data(ttl=3600, show_spinner=False)
def targeted_bpsc_search(query: str, search_scope: str) -> str:
    govt = "site:bpsc.bihar.gov.in OR site:state.bihar.gov.in OR site:pib.gov.in OR site:prdbihar.gov.in"
    inst = "site:drishtiias.com OR site:khanglobalstudies.com OR site:perfectionias.com OR site:eduteria.co.in OR site:studyiq.com"
    if search_scope == "Only Official Govt & BPSC Portals":
        filt = govt
    elif search_scope == "Top BPSC Institutes (Drishti, KGS, Perfection, Eduteria)":
        filt = inst
    else:
        filt = f"{govt} OR {inst}"
    try:
        with DDGS(timeout=6) as ddgs:
            results = list(ddgs.text(f"(BPSC Bihar {query}) ({filt})", max_results=5))
            if not results:
                return "No direct public article found on selected portals."
            return "\n".join([f"- [{r['title']}]: {r['body']} (Source: {r['href']})" for r in results])
    except Exception:
        return "Targeted search skipped due to timeout."

def call_gemini(system_prompt: str, user_prompt: str, engine_choice: str = "Auto (Smart Routing)") -> str:
    client = get_ai_client()
    flash_models, pro_models = get_valid_models()
    if "Pro" in engine_choice:
        models = pro_models + flash_models + ["gemini-3.8-pro", "gemini-3.8-flash"]
    else:
        models = flash_models + pro_models + ["gemini-3.8-flash", "gemini-3.8-pro"]
    seen = set()
    ordered = [x for x in models if not (x in seen or seen.add(x))]
    last_error = "No compatible model found."
    for model_name in ordered:
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(system_instruction=system_prompt, temperature=0.1)
            )
            return resp.text
        except Exception as e:
            last_error = str(e)
    st.error(f"Gemini API Error: {last_error}")
    st.stop()

def generate_notes_from_custom_sources(selected_sources: list, target_topic: str, subject_filter: str, engine_choice: str) -> str:
    compiled = ""
    for src in selected_sources:
        if src["type"] == "Website Link (URL)":
            compiled += fetch_custom_url_text(src["value"])
        else:
            compiled += f"\n--- SAVED SOURCE: {src['name']} ---\n{src['value']}\n"
    sys_prompt = (
        f"You are a BPSC CCE Teacher and Note-Maker. Generate notes ONLY from the Custom Sources below.\n"
        f"Subject: {subject_filter}\n"
        f"Format: 1. Syllabus & Priority, 2. Crisp Bullet Notes (bold dates/districts/schemes), "
        f"3. Prelims Trap Alert, 4. 3 Practice MCQs with Answer Key.\n\n[SOURCES]\n{compiled}"
    )
    prompt = f"Generate BPSC CCE Prelims notes on: {target_topic}" if target_topic.strip() else "Generate BPSC CCE Prelims notes from all selected sources."
    return call_gemini(sys_prompt, prompt, engine_choice)

def run_bpsc_agent(
    user_prompt: str,
    mode: str,
    subject_filter: str,
    uploaded_pages: list = None,
    use_web: bool = True,
    search_scope: str = "Combined (Govt Portals + Top BPSC Institutes)",
    engine_choice: str = "Auto (Smart Routing)"
) -> str:
    all_pages = index_permanent_library() + (uploaded_pages or [])
    book_ctx = search_relevant_pages(user_prompt, all_pages, top_k=8)
    web_ctx = targeted_bpsc_search(user_prompt, search_scope) if use_web else "Web search off."

    if "Auto" in engine_choice:
        engine = "Pro" if mode in ["PYQ Trend & High-Yield Analysis", "MCQ Generator (Prelims Pattern)"] else "Flash"
    else:
        engine = engine_choice

    tasks = {
        "Doubt Solver": "Teach clearly for BPSC CCE Prelims. Bold exact Bihar districts, dates, and facts. Cite page numbers or URLs.",
        "MCQ Generator (Prelims Pattern)": "Generate 5 hard BPSC CCE Prelims MCQs (4 options: A, B, C, D) with multi-statement and pair-matching traps. Include 1/3rd negative marking reminder, Answer Key, and explanations.",
        "Current Affairs & Bihar Budget Brief": "Extract Bihar Govt schemes, Budget, Economic Survey, and current affairs. Format: 1) Exact Figures, 2) Target Districts, 3) Static Syllabus Link.",
        "PYQ Trend & High-Yield Analysis": "Analyze how BPSC Prelims frames tricky questions on this topic. List repeated keywords, timelines, and elimination traps."
    }
    cats = ", ".join(BPSC_SYLLABUS_CATEGORIES)
    default_task = f"Segregate strictly per BPSC Prelims Syllabus: 1. Syllabus Tag ({cats}), 2. Prelims ROI (High/Med/Low), 3. Micro-Notes, 4. 3 Flashcards, 5. Spaced-Repetition Plan (Day 1, 3, 7)."
    task_instruction = tasks.get(mode, default_task)

    sys_prompt = (
        f"You are a veteran BPSC CCE Prelims Teacher. Subject: {subject_filter}.\n"
        f"STRICT RULE: No generic essays. Use ONLY the eBooks/PDFs and targeted sources below. Cite page numbers or URLs.\n\n"
        f"[TASK]\n{task_instruction}\n\n"
        f"[eBOOK & PDF LIBRARY]\n{book_ctx if book_ctx else 'No PDFs in bpsc_notes/ yet.'}\n\n"
        f"[TARGETED SEARCH ({search_scope})]\n{web_ctx}"
    )
    return call_gemini(sys_prompt, user_prompt, engine)

def create_study_alarm_ics(topic: str, subject: str, study_date, study_time, duration_mins: int = 45) -> str:
    start_dt = datetime.combine(study_date, study_time)
    end_dt = start_dt + timedelta(minutes=duration_mins)
    fmt = "%Y%m%dT%H%M%S"
    return (
        "BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//BPSC Mentor//EN\nBEGIN:VEVENT\n"
        f"SUMMARY:🎯 BPSC Study: {topic} ({subject})\n"
        f"DTSTART:{start_dt.strftime(fmt)}\nDTEND:{end_dt.strftime(fmt)}\n"









