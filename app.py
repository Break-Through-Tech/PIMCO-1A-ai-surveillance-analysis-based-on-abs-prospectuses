"""Run from the repository root: python -m streamlit run app.py."""

import os
import random
import re
import sys
from html import escape
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from ask import label
from embed import load_env
from query_job import QueryJob
from semantic_search import load_deals


st.set_page_config(page_title="ABS Prospectus Assistant", page_icon="📄", layout="wide")
load_env()

# Keep styling small and scoped; layout and controls remain native Streamlit.
st.markdown("""
<style>
/* The bottom container has a data-testid, but no stBottomBlockContainer class. */
[data-testid="stMainBlockContainer"], [data-testid="stBottomBlockContainer"] {
    width: 100%; max-width: 1120px; box-sizing: border-box;
    margin-inline: auto; padding-inline: 2rem;
}
.stMainBlockContainer { padding-top: 4.5rem; padding-bottom: 8rem; }
/* Keep our own header in the page flow, below Streamlit's 3.75rem toolbar.
   Its width follows the main area automatically when the sidebar changes. */
/* Streamlit wraps each container: stick the header's wrapper, so its own
   short height doesn't constrain the sticky element's travel. */
[data-testid="stLayoutWrapper"]:has(> .st-key-app_header) {
    position: sticky; top: 3.75rem; z-index: 10;
    background: #FFFFFF;
}
.st-key-app_header {
    background: #FFFFFF; border-bottom: 1px solid #E6EDF5;
    padding-block: 0.75rem 1.25rem;
}
.st-key-app_header h1 { margin: 0; padding: 0; color: #004C97; }
[data-testid="stMain"] { scroll-padding-top: 9rem; }
h1 { font-size: 23px !important; font-weight: 700 !important;
    line-height: 1.5 !important; letter-spacing: -0.02em; text-align: left; }
[data-testid="stChatMessage"] { background: transparent; padding: 1rem 0; }
[data-testid="stChatMessageAvatarAssistant"] { display: none; }
.st-key-new_chat_row button { justify-content: flex-start; text-align: left; min-height: 2.5rem;
    padding: 0.5rem 0.75rem; border: 1px solid #DCE4ED; border-radius: 8px;
    background: transparent; color: #16283D; }
.st-key-new_chat_row button [data-testid="stMarkdownContainer"] { text-align: left; }
.st-key-new_chat_row button:hover { background: #F1F5F9; }
.st-key-clear_conversation button { justify-content: flex-start; color: #516278; }
.st-key-clear_conversation button p { font-size: 0.85rem; }
.welcome-headline { display: block; width: 100%; text-align: center;
    font-size: clamp(24px, 2.3vw, 28px) !important;
    font-weight: 500; line-height: 1.35; letter-spacing: -0.015em;
    max-width: none; margin: clamp(2rem, 7vh, 4.5rem) 0 1.75rem;
    padding: 0; overflow-wrap: break-word; }
@keyframes welcome-fade { from { opacity: 0; } to { opacity: 1; } }
.query-progress { display: flex; align-items: center; gap: 0.6rem; }
.query-spinner { width: 1rem; height: 1rem; flex: 0 0 1rem;
    border: 2px solid #DCE4ED; border-top-color: #004C97; border-radius: 50%;
    animation: query-spin 0.8s linear infinite; }
@keyframes query-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) {
    .welcome-headline { animation: none !important; }
    .query-spinner { animation: none; }
}
.st-key-recent_chats button { justify-content: flex-start; text-align: left;
    min-height: 2rem; padding: 0.35rem 0.6rem; border: 0;
    background: transparent; color: #16283D; }
.st-key-recent_chats button p { white-space: nowrap; overflow: hidden;
    text-overflow: ellipsis; text-align: left; }
.st-key-recent_chats button [data-testid="stMarkdownContainer"] { min-width: 0; width: 100%; }
.st-key-recent_chats button[kind="primary"] { background: #E6EDF5; color: #16283D; }
.st-key-recent_chats button:hover { background: #F1F5F9; }
[class*="st-key-user_message_"] [data-testid="stChatMessage"] {
    width: fit-content; max-width: 85%; margin-left: auto;
    background: #EDF2F7; border: 1px solid #DCE4ED; border-radius: 16px;
    padding: 0.85rem 1.1rem; color: #16283D;
}
[class*="st-key-user_message_"] [data-testid="stChatMessageAvatarUser"] { display: none; }
[data-testid="stChatInput"] { border: 1px solid #8295AB; border-radius: 14px; }
.st-key-examples button { text-align: left; justify-content: flex-start;
    min-height: 4rem; height: auto; white-space: normal;
    border: 1px solid #DCE4ED; border-radius: 12px; padding: 0.65rem 0.8rem; }
.st-key-examples button p { white-space: normal; overflow-wrap: anywhere; }
.st-key-examples button:hover { border-color: #004C97; background: #F1F5F9; }
@media (max-width: 640px) {
    [data-testid="stMainBlockContainer"], [data-testid="stBottomBlockContainer"] { padding-inline: 1rem; }
    .welcome-headline { margin-top: 2rem; }
    [class*="st-key-user_message_"] [data-testid="stChatMessage"] { max-width: 95%; }
    .st-key-examples [data-testid="stHorizontalBlock"] { flex-direction: column; }
    .st-key-examples [data-testid="stColumn"] { width: 100% !important; flex: auto; }
}
</style>
""", unsafe_allow_html=True)


@st.cache_data
def deal_catalog():
    return load_deals()


# UI selections, kept separately from immutable settings attached to each answer.
FILTER_DEFAULTS = {"issuer": "All", "year": "All", "asset": "All",
                   "retrieval": "Semantic", "top_k": 8}

WELCOME_HEADLINES = [
    "What would you like to know about an ABS prospectus?",
    "What can we find in the filings today?",
    "Which deal would you like to explore?",
    "What would you like to uncover in the prospectuses?",
]

# Drawn from the existing examples and the collection's due-diligence questions.
SAMPLE_QUESTIONS = [
    "Who holds the collateral and in what capacity?",
    "Are the files custodied in paper form?",
    "Where are collections initially deposited?",
    "Has legal title to the receivables been transferred via a true sale at each step?",
    "Is the collateral serviced by a third party?",
    "How are documents custodied?",
    "Is there a mix of paper and electronic collateral files?",
    "Is the collateral free and clear of liens?",
    "What happens to collections in a servicer bankruptcy?",
    "Are collections segregated in a specific account?",
    "How long can collections stay in a servicer account?",
    "Who controls liquidation timing and method after default?",
]


def initialize_welcome():
    """Choose once per session, never on ordinary widget reruns or new chats."""
    if "welcome_content" not in st.session_state:
        st.session_state.welcome_content = {
            "headline": random.choice(WELCOME_HEADLINES),
            "questions": random.sample(SAMPLE_QUESTIONS, 3),
        }
        st.session_state.welcome_animation_shown = False


def save_filters():
    st.session_state.chats[st.session_state.active_chat]["filters"] = {
        name: st.session_state[f"filter_{name}"] for name in FILTER_DEFAULTS
    }


def search_filter_controls(deals):
    """Keep the existing keyed widgets and per-chat callbacks in one sidebar panel."""
    with st.expander("Search filters", expanded=False):
        st.caption("Applies to your next question only. Earlier answers retain their original settings. Selections are remembered for each chat.")
        issuer = st.selectbox("Depositor / issuer", ["All"] + sorted(deals.depositor_name.unique()),
                              key="filter_issuer", on_change=save_filters)
        year = st.selectbox("Filing year", ["All"] + sorted(deals.filing_year.unique(), reverse=True),
                            key="filter_year", on_change=save_filters)
        asset = st.selectbox("Asset class", ["All"] + sorted(deals.asset_class.unique()),
                             key="filter_asset", on_change=save_filters)
        st.caption(f"{len(deals)} filings in the collection")
        backend_name = st.selectbox("Retrieval", ["Semantic", "Keyword baseline"],
                                    key="filter_retrieval", on_change=save_filters)
        top_k = st.slider("Passages to retrieve", 1, 15, key="filter_top_k", on_change=save_filters)
    return issuer, year, asset, backend_name, top_k


def md(text):
    """Escape filing text for use inside markdown, so names render literally."""
    return re.sub(r"([\\`*_\[\]<>#|])", r"\\\1", str(text))


def relevant_deals(result):
    """One row per deal across the cited passages, in first-cited order.

    Boilerplate passages repeat across many filings, so the same deal can back
    several citations; the table lists it once with every citation it supports.
    """
    rows = {}
    for number in result["cited"]:
        for deal in result["passages"][number - 1]["deals"]:
            row = rows.setdefault((deal.get("accession", ""), label(deal)), {
                "Deal": label(deal), "Filed": deal.get("filing_date", ""),
                "Asset class": deal.get("asset_class", ""), "Cited in": [],
                "Prospectus": deal["doc_url"]})
            row["Cited in"].append(f"[{number}]")
    return [{**row, "Cited in": " ".join(row["Cited in"])} for row in rows.values()]


def deal_links(hit):
    """Every filing a passage appears in, one compact line each."""
    st.markdown("\n".join(
        f"- [{md(label(deal))}]({deal['doc_url']}) · filed {deal.get('filing_date', '')}"
        f" · prospectus p. {deal.get('page', '')}" for deal in hit["deals"]))


def passage_title(number, hit):
    title = f"[{number}] {hit['section_title']} · {label(hit['deals'][0])}"
    others = hit.get("n_deals", len(hit["deals"])) - 1
    return title + (f" +{others} more" if others > 0 else "")


def show_result(result):
    # Answers saved before the named-deal filter have no "named_deal" key.
    if result.get("named_deal"):
        several = len(result.get("named_deals") or []) > 1
        st.caption(f"Searched within {result['named_deal']}, the deal{'s' if several else ''} "
                   f"named in your question.")
    st.markdown(result["answer"])
    validation = result["citation_validation"]
    if validation["issues"]:
        st.warning("Some citations need review.")
        for issue in validation["issues"]:
            st.write(issue)

    passages, cited = result["passages"], result["cited"]
    if cited:
        st.divider()
        st.markdown("#### Relevant deals")
        st.caption("Filings that contain the passages cited above.")
        st.dataframe(relevant_deals(result), hide_index=True, width="stretch",
                     column_config={"Prospectus": st.column_config.LinkColumn(
                         "Prospectus", display_text="Open on SEC")})
        st.markdown("#### Supporting SEC passages")
        st.caption("Expand a citation to read the passage and open the original filing.")
    for number in cited:
        hit = passages[number - 1]
        with st.expander(passage_title(number, hit)):
            with st.container(border=True):
                # st.text keeps source text literal and wraps long passages.
                st.text(hit["text"])
            deal_links(hit)

    # Uncited passages matter most when the answer says something is missing.
    uncited = [n for n in range(1, len(passages) + 1) if n not in cited]
    if uncited:
        label_text = f"{len(uncited)} other retrieved passage{'s' if len(uncited) > 1 else ''}, not cited"
        with st.expander(label_text):
            st.caption("Retrieved for this question but not used in the answer.")
            for number in uncited:
                hit = passages[number - 1]
                st.markdown(f"**{md(passage_title(number, hit))}**")
                with st.container(border=True):
                    st.text(hit["text"])
                deal_links(hit)


def show_applied_filters(scope):
    """Show only corpus filters, including for answers already in this session."""
    active = [part for part in scope.split(" · ")
              if part.startswith(("Issuer: ", "Year: ", "Asset: "))
              and part.split(": ", 1)[1] != "All"]
    st.caption("Filters applied: " + (" · ".join(active) if active else "None"))


def submit_question(filters, scope):
    """Capture this turn before rerendering, so the welcome disappears immediately."""
    question = (st.session_state.question_input or "").strip()
    if question and "active_query" not in st.session_state:
        chat = st.session_state.chats[st.session_state.active_chat]
        if not st.session_state.messages:
            chat["title"] = question[:55] + ("…" if len(question) > 55 else "")
        st.session_state.messages.append({"role": "user", "content": question})
        st.session_state.pending_question = {"question": question, "filters": filters, "scope": scope,
                                             "chat_id": st.session_state.active_chat}


def initialize_chats():
    """Keep a messages alias so the rest of the UI can use the active list."""
    if "chats" not in st.session_state:
        messages = st.session_state.get("messages", [])
        first_question = next((m["content"] for m in messages if m["role"] == "user"), "New chat")
        title = first_question[:55] + ("…" if len(first_question) > 55 else "")
        st.session_state.chats = {0: {"title": title, "messages": messages}}
        st.session_state.active_chat = 0
        st.session_state.next_chat_id = 1
    st.session_state.messages = st.session_state.chats[st.session_state.active_chat]["messages"]
    for chat in st.session_state.chats.values():
        chat.setdefault("filters", dict(FILTER_DEFAULTS))
    for name, value in st.session_state.chats[st.session_state.active_chat]["filters"].items():
        if f"filter_{name}" not in st.session_state:
            st.session_state[f"filter_{name}"] = value


def new_chat():
    chat_id = st.session_state.next_chat_id
    st.session_state.next_chat_id += 1
    st.session_state.chats[chat_id] = {"title": "New chat", "messages": [], "filters": dict(FILTER_DEFAULTS)}
    open_chat(chat_id)


def open_chat(chat_id):
    st.session_state.active_chat = chat_id
    st.session_state.messages = st.session_state.chats[chat_id]["messages"]
    st.session_state.question_input = ""
    for name, value in st.session_state.chats[chat_id]["filters"].items():
        st.session_state[f"filter_{name}"] = value


def clear_conversation():
    active = st.session_state.get("active_query")
    if active and active["chat_id"] == st.session_state.active_chat:
        stop_query()
    # Clear in place: this list is also the current chat's stored message list.
    st.session_state.messages.clear()
    st.session_state.chats[st.session_state.active_chat]["title"] = "New chat"
    st.session_state.pop("pending_question", None)
    st.session_state.question_input = ""


QUERY_ERROR = "The request could not be completed. Check your API access and local index using SETUP.md, then submit the question again."


def stop_query():
    active = st.session_state.pop("active_query", None)
    if active:
        active["job"].close()
        st.session_state.chats[active["chat_id"]]["messages"].append(
            {"role": "assistant", "stopped": True, "scope": active["scope"]})


@st.fragment(run_every=0.5)
def query_progress():
    active = st.session_state.get("active_query")
    if not active:
        return
    job = active["job"]
    show_applied_filters(active["scope"])
    st.markdown('<div class="query-progress" role="status">'
                '<span class="query-spinner" aria-hidden="true"></span>'
                '<span>Searching prospectuses and preparing a cited answer…</span></div>',
                unsafe_allow_html=True)
    if st.button("Stop generating", icon=":material/stop_circle:", key="stop_query"):
        stop_query()
        st.rerun()
    if job.done():
        message = {"role": "assistant", "scope": active["scope"]}
        try:
            message["result"] = job.result()
        except Exception:
            message["error"] = QUERY_ERROR
        finally:
            job.close()
        st.session_state.chats[active["chat_id"]]["messages"].append(message)
        del st.session_state.active_query
        st.rerun()


def main():
    initialize_welcome()
    initialize_chats()

    if not (ROOT / "data/deal_index.csv").exists():
        st.error("The deal catalog is missing. Follow SETUP.md to prepare the local data.")
        st.stop()
    deals = deal_catalog()
    with st.sidebar:
        with st.container(key="new_chat_row"):
            st.button("New chat", icon=":material/add:", key="new_chat", type="tertiary",
                      use_container_width=True, on_click=new_chat)
        issuer, year, asset, backend_name, top_k = search_filter_controls(deals)
        st.markdown("#### Recent chats")
        with st.container(key="recent_chats"):
            for chat_id, chat in reversed(list(st.session_state.chats.items())):
                # Draft/cleared chats stay out of navigation until a question is sent.
                if not any(message["role"] == "user" for message in chat["messages"]):
                    continue
                st.button(chat["title"], key=f"recent_{chat_id}", use_container_width=True,
                          type="primary" if chat_id == st.session_state.active_chat else "secondary",
                          help=chat["title"], on_click=open_chat, args=(chat_id,))
        st.divider()
        st.button("Clear conversation", key="clear_conversation", type="tertiary", use_container_width=True, on_click=clear_conversation)

    welcome = not st.session_state.messages
    with st.container(key="app_header"):
        st.title("ABS Prospectus Assistant")
    # Explicitly clear the whole welcome area before rendering a pending response.
    # Otherwise old suggestion widgets can linger as stale elements during a slow call.
    welcome_panel = st.empty()
    if not welcome:
        welcome_panel.empty()

    if not welcome:
        # No fixed height: messages and open sources use the normal page scroll.
        with st.container(border=False, key="transcript"):
            for index, message in enumerate(st.session_state.messages):
                with st.container(key=f"{message['role']}_message_{index}"):
                    with st.chat_message(message["role"]):
                        if "result" in message:
                            show_applied_filters(message["scope"])
                            show_result(message["result"])
                        elif "error" in message:
                            show_applied_filters(message.get("scope", ""))
                            st.error(message["error"])
                        elif message.get("stopped"):
                            show_applied_filters(message.get("scope", ""))
                            st.caption("Stopped")
                        else:
                            st.write(message["content"])
            # Reserve a response position after the latest user message.
            response_slot = st.empty()

    backend = "openai" if backend_name == "Semantic" else "tfidf"
    ready = bool(os.environ.get("OPENAI_API_KEY"))
    vector_files = [ROOT / f"data/vectors/{backend}.pkl"]
    if backend == "openai":
        vector_files.append(ROOT / "data/vectors/openai.npy")
    if not ready:
        st.info("Add OPENAI_API_KEY to the local .env file, then restart the app.")
    if not all(path.exists() for path in vector_files):
        st.info("The selected search index is missing. Follow SETUP.md to build or obtain it.")
        ready = False

    filters = dict(issuer=None if issuer == "All" else issuer,
                   year=None if year == "All" else year,
                   asset_class=None if asset == "All" else asset,
                   backend=backend, top_k=top_k)
    scope = " · ".join([f"Issuer: {issuer}", f"Year: {year}", f"Asset: {asset}", backend_name, f"{top_k} passages requested"])

    if welcome:
        # All welcome widgets share one replaceable area, removed immediately on send.
        with welcome_panel.container():
            # Only the first welcome render in a session gets the animation style.
            animation = '' if st.session_state.welcome_animation_shown else ' style="animation: welcome-fade 320ms ease-out both;"'
            headline = escape(st.session_state.welcome_content["headline"])
            st.markdown(f'<h2 class="welcome-headline"{animation}>{headline}</h2>',
                        unsafe_allow_html=True, width="stretch")
            st.session_state.welcome_animation_shown = True
            with st.container(border=True):
                st.chat_input("Ask about a deal, provision, or collateral…", key="question_input",
                              disabled=not ready or "active_query" in st.session_state, max_chars=4000,
                              on_submit=submit_question, args=(filters, scope))
            with st.container(key="examples"):
                columns = st.columns(3, gap="small")
                for index, example in enumerate(st.session_state.welcome_content["questions"]):
                    with columns[index]:
                        st.button(example, key=f"example_{index}", use_container_width=True,
                                  disabled=not ready or "active_query" in st.session_state, on_click=fill_question, args=(example,))
    else:
        # At the top level, Streamlit pins its native chat input to the viewport bottom.
        st.chat_input("Ask another question — include the deal and context…", key="question_input",
                      disabled=not ready or "pending_question" in st.session_state or "active_query" in st.session_state, max_chars=4000,
                      on_submit=submit_question, args=(filters, scope))

    # Only this session accepts worker results; stopped workers cannot append answers.
    pending = st.session_state.pop("pending_question", None)
    if pending:
        try:
            pending["job"] = QueryJob(pending["question"], **pending["filters"])
            st.session_state.active_query = pending
        except Exception:
            st.session_state.chats[pending["chat_id"]]["messages"].append(
                {"role": "assistant", "error": QUERY_ERROR, "scope": pending["scope"]})
        st.rerun()
    if "active_query" in st.session_state:
        if not welcome:
            with response_slot.container():
                query_progress()
        else:
            query_progress()


def fill_question(example):
    st.session_state.question_input = example


if __name__ == "__main__":
    main()
