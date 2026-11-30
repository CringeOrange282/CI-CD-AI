from pathlib import Path

import streamlit as st

from agent import Agent
from agent.contracts import ModelError
from agent.data_tools import build_data_tools
from agent.gemini import GeminiAdapter
from agent.observability import EventLog
from agent.workspace import Workspace, runtime_dir
from front.agent_ui import AgentUI


def main() -> None:
    st.set_page_config(page_title="Дата-агент", layout="wide")
    chat_id = Workspace.chat_id(st.query_params.get("chat", ""))
    if st.query_params.get("chat") != chat_id:
        st.query_params["chat"] = chat_id
    workspace = Workspace(chat_id)
    dataset = workspace.dataset()
    history = workspace.history()
    stamp = (chat_id, dataset.id, dataset.dictionary_path)
    agent = st.session_state.get("agent")
    if agent is None or st.session_state.get("agent_stamp") != stamp or len(agent.history) != len(history):
        try:
            model = GeminiAdapter.from_env(Path(__file__).resolve().with_name(".env"))
        except ModelError as error:
            st.session_state.agent = None
            st.session_state.model_error = str(error)
        else:
            tools = build_data_tools(dataset.db_path, dataset.dictionary_path, source=dataset.source,
                                     bank_schema=dataset.bank_schema)
            st.session_state.agent = Agent(
                model, tools, history=history, source=dataset.source, dataset_id=dataset.id,
                event_log=EventLog(runtime_dir() / "events.jsonl"),
            )
            st.session_state.model_error = ""
        st.session_state.agent_stamp = stamp

    AgentUI(st.session_state.agent, workspace, dataset, history, st.session_state.model_error).run()


if __name__ == "__main__":
    main()
