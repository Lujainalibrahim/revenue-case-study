"""The screen of the chatbot. Run: python -m streamlit run app.py"""
import altair as alt
import streamlit as st

from chatbot import answer

GREEN, RED = "#12716B", "#C8452F"  # same colors as the Power BI dashboard

EXAMPLES = [
    "Which product categories earn the most net revenue?",
    "Show net revenue by month in 2026",
    "What is the net revenue per signup for each signup channel?",
    "كم عدد العملاء النشطين في نوفمبر 2026؟",
    "How much did we spend on marketing?",
]

st.set_page_config(page_title="Wallet data assistant", page_icon="📊")

if "history" not in st.session_state:
    st.session_state.history = []


# ===== Draw a chart when the result has one text or date column and at least one number column =====
# Returns True if it drew a chart
def draw_chart(table):
    labels = table.select_dtypes(exclude="number").columns
    numbers = table.select_dtypes(include="number").columns
    if len(table) < 3 or len(labels) != 1 or len(numbers) == 0 or table[labels[0]].duplicated().any():
        return False
    label, number = labels[0], numbers[-1]
    data = table[[label, number]].dropna().copy()
    data.columns = ["label", "value"]
    data["label"] = data["label"].astype(str).str.replace(" 00:00:00", "")
    is_time = data["label"].str.match(r"^20\d\d-\d\d").all()

    if is_time:
        chart = alt.Chart(data).mark_line(color=GREEN, strokeWidth=3, point=alt.OverlayMarkDef(color=GREEN)).encode(
            x=alt.X("label:N", title=None), y=alt.Y("value:Q", title=number),
            tooltip=[alt.Tooltip("label:N", title=label), alt.Tooltip("value:Q", title=number, format=",.2f")])
    else:
        chart = alt.Chart(data).mark_bar(cornerRadius=3).encode(
            y=alt.Y("label:N", sort="-x", title=None, axis=alt.Axis(labelLimit=200)), x=alt.X("value:Q", title=number),
            color=alt.condition("datum.value < 0", alt.value(RED), alt.value(GREEN)),
            tooltip=[alt.Tooltip("label:N", title=label), alt.Tooltip("value:Q", title=number, format=",.2f")])
    st.altair_chart(chart.properties(height=300))
    return True


def show(question, result):
    st.chat_message("user", avatar="👤").write(question)
    with st.chat_message("assistant", avatar="📊"):
        st.write(result["text"])
        if result["table"] is not None:
            dates = result["table"].select_dtypes(include="datetime").columns
            settings = {name: st.column_config.DateColumn() for name in dates}
            if draw_chart(result["table"]):
                with st.expander("See the numbers"):
                    st.dataframe(result["table"], hide_index=True, column_config=settings)
            else:
                st.dataframe(result["table"], hide_index=True, column_config=settings)
        if result["sql"]:
            with st.expander("Query used"):
                st.code(result["sql"], language="sql", wrap_lines=True)


# ===== Side panel =====
question = None
with st.sidebar:
    st.subheader("Try a question")
    for example in EXAMPLES:
        if st.button(example, width="stretch"):
            question = example
    st.subheader("How it works")
    st.markdown("1. Gemini writes a SQL query\n2. The query runs on the clean data\n3. You see the answer and the query")
    st.caption("🔒 Read-only. No customer emails, IDs or birth years are sent.")
    if st.button("Clear chat", type="tertiary"):
        st.session_state.history = []

# ===== Main page =====
st.title("Wallet data assistant")
st.caption("Ask about payments, revenue, customers or merchants, in English or Arabic. January 2025 to November 2026. Amounts in SAR.")

for old_question, old_result in st.session_state.history:
    show(old_question, old_result)

question = st.chat_input("Ask a question about the data") or question
if question:
    try:
        with st.spinner("Checking the data"):
            result = answer(question)
    except Exception as error:
        code = getattr(getattr(error, "response", None), "status_code", None)
        help_text = {400: "Check the key in the .env file.",
                     401: "Check the key in the .env file.",
                     403: "Check the key in the .env file.",
                     404: "Check the model name in the .env file.",
                     429: "The free limit was reached. Wait a minute and try again.",
                     503: "Gemini is busy. Wait a minute and try again."}.get(code, "Something went wrong.")
        result = {"text": f"{help_text} (Error: {code or type(error).__name__})", "sql": None, "table": None}
    st.session_state.history.append((question, result))
    show(question, result)
