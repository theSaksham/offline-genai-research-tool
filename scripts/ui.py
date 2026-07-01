import streamlit as st
import time
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from app import ResearchTool

st.set_page_config(
    page_title="Protein Research Assistant",
    page_icon="#",
    layout="centered",
    initial_sidebar_state="expanded"
)

CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Source+Serif+4:wght@600;700&family=Inter:wght@400;500;600&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }

    .main {
        background-color: #FAF9F6;
    }

    .app-title {
        font-family: 'Source Serif 4', serif;
        font-size: 2.1rem;
        font-weight: 700;
        color: #1B3A34;
        margin-bottom: 0.1rem;
    }

    .app-subtitle {
        font-size: 0.95rem;
        color: #5C6B68;
        margin-bottom: 1.6rem;
    }

    .stChatMessage {
        background-color: #FFFFFF;
        border: 1px solid #E5E1D8;
        border-radius: 12px;
        padding: 0.4rem 0.2rem;
    }

    div[data-testid="stChatInput"] {
        border-radius: 10px;
    }

    .badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 20px;
        font-size: 0.72rem;
        font-weight: 600;
        margin-left: 8px;
    }

    .badge-cache {
        background-color: #E4F2E1;
        color: #2C6B2F;
    }

    .badge-live {
        background-color: #FCEFD9;
        color: #8A5A12;
    }

    .footer-note {
        text-align: center;
        font-size: 0.78rem;
        color: #9A9A9A;
        margin-top: 2.5rem;
    }

    section[data-testid="stSidebar"] {
        background-color: #F1EFE9;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


@st.cache_resource
def load_tool():
    return ResearchTool()


def main():
    # st.markdown('<div class="app-title">🧬 Protein Research Assistant</div>', unsafe_allow_html=True)
    st.markdown('<div class="app-title">Protein Research Assistant</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="app-subtitle">Ask questions about 20,000+ human proteins, '
        'answered locally, offline, with no external API calls.</div>',
        unsafe_allow_html=True
    )

    with st.spinner("Starting up local model and database connection..."):
        tool = load_tool()

    if "messages" not in st.session_state:
        st.session_state.messages = []

    with st.sidebar:
        st.markdown("### About")
        st.markdown(
            "This assistant runs entirely on local infrastructure: "
            "**PostgreSQL** for protein data, **Ollama** for local LLM inference, "
            "and a **LoRA fine-tuned model** for domain-specific answers.\n\n"
            "No data leaves this machine."
        )
        st.markdown("---")
        st.markdown("### Try asking")
        example_questions = [
            "What is the function of TP53?",
            "Which proteins are located in the nucleus?",
            "How many proteins are longer than 1000 amino acids?",
            "What proteins are associated with the BRCA1 gene?",
            "What is the subcellular location of EGFR?",
        ]
        for q in example_questions:
            if st.button(q, use_container_width=True):
                st.session_state.pending_question = q

        st.markdown("---")
        if st.button("Clear conversation", use_container_width=True):
            st.session_state.messages = []
            tool.memory.clear()
            st.rerun()

        if st.button("Show cache stats", use_container_width=True):
            st.session_state.show_stats = True

        if st.session_state.get("show_stats"):
            hits = tool.cache.hits
            misses = tool.cache.misses
            total = hits + misses
            rate = (hits / total * 100) if total else 0
            st.metric("Cache hit rate", f"{rate:.0f}%")
            st.caption(f"{hits} hits · {misses} misses")

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("badge"):
                badge_class = "badge-cache" if msg["badge"] == "cached" else "badge-live"
                label = "cached" if msg["badge"] == "cached" else f"{msg['time']:.1f}s"
                st.markdown(
                    f'<span class="badge {badge_class}">{label}</span>',
                    unsafe_allow_html=True
                )

    question = st.chat_input("Ask about a protein, gene, or biological function...")

    if "pending_question" in st.session_state:
        question = st.session_state.pop("pending_question")

    if question:
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            placeholder = st.empty()
            placeholder.markdown("Thinking...")
            start = time.time()
            answer = tool.ask(question)
            elapsed = time.time() - start

            was_cached = answer.startswith("[Cached]")
            clean_answer = answer.replace("[Cached]", "").replace("###", "").strip()

            placeholder.markdown(clean_answer)
            badge_class = "badge-cache" if was_cached else "badge-live"
            label = "cached" if was_cached else f"{elapsed:.1f}s"
            st.markdown(
                f'<span class="badge {badge_class}">{label}</span>',
                unsafe_allow_html=True
            )

        st.session_state.messages.append({
            "role": "assistant",
            "content": clean_answer,
            "badge": "cached" if was_cached else "live",
            "time": elapsed
        })

    st.markdown(
        '<div class="footer-note">Running fully offline · No data sent externally</div>',
        unsafe_allow_html=True
    )


if __name__ == "__main__":
    main()
    