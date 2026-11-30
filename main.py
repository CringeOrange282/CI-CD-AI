from pathlib import Path

import streamlit as st

from agent import Agent
from agent.contracts import ModelError
from agent.data_tools import build_data_tools
from agent.gemini import GeminiAdapter
from front.agent_ui import AgentUI


def main() -> None:
    if "agent" not in st.session_state:
        try:
            model = GeminiAdapter.from_env(Path(__file__).resolve().with_name(".env"))
        except ModelError as error:
            st.error(str(error))
            return
        st.session_state.agent = Agent(model, build_data_tools())

    AgentUI(harness=st.session_state.agent).run()


if __name__ == "__main__":
    main()
