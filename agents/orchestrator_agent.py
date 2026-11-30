import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from agents import sql_analyst
from utils.llm_pick import pick_llm
from models.schema import RouterSchema, DataAgentSchema
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph import StateGraph, START, END
from agents.etl_analyst import etl_analyst
from agents.sql_analyst import sql_analyst


llm = pick_llm("claude")

llm_router = llm.with_structured_output(RouterSchema)


# ---------------------------- DATA AGENT GRAPH ---------------------------- #


def router_node(state:DataAgentSchema):

    message = state.messages[-1].content

    route_response_dict = llm_router.invoke(message).model_dump()

    route_response = route_response_dict['answer']

    state.route_response = route_response

    return state

def etl_node(state:DataAgentSchema):

    message = state.messages[-1].content

    response = etl_analyst.invoke(
             {"messages":[HumanMessage(content=f"""
            {message}
    """)]}
        ) 
    state.messages = state.messages + [response]

    return state

def sql_node(state:DataAgentSchema):

    message = state.messages[-1].content

    input_schema = {
        "messages": [],
        "user_question": f"{message}",
        "curated_ques": "",
        "prompt_query_context": "",
        "generated_sql_query": "",
        "is_safe": "No",
        "comments": "",
        "sql_query_execution_result": "",
        "final_answer": ""
    }

    response = sql_analyst.invoke(input_schema)

    state.messages = state.messages + [response]

    return state




orchestrator_agent = StateGraph(DataAgentSchema)

orchestrator_agent.add_node("router_node", router_node)
orchestrator_agent.add_node("etl_node", etl_node)
orchestrator_agent.add_node("sql_node", sql_node)

orchestrator_agent.add_edge(START, "router_node")

def route_edge(state: DataAgentSchema) -> str:
    if state.route_response == "sql":
        return "sql_node"
    elif state.route_response == "etl":
        return "etl_node"
    else:
        raise ValueError(f"Invalid route response: {state.route_response}")


orchestrator_agent.add_conditional_edges("router_node", route_edge,
                                      {
                                          "sql_node": "sql_node",
                                          "etl_node": "etl_node"
                                      })

orchestrator_agent.add_edge("etl_node", END)
orchestrator_agent.add_edge("sql_node", END)

orchestrator_agent = orchestrator_agent.compile()


if __name__ == "__main__":
    # Optional|
    from IPython.display import display, Image
    img = Image(orchestrator_agent.get_graph().draw_mermaid_png())
    with open("orchestrator_agent_graph.png", "wb") as f:
        f.write(img.data)
    
    response = orchestrator_agent.invoke(
        {"messages":[HumanMessage(content="What are the different types of Payment Methods we have in our database")],
         "route_response": ""}
    )

    print(response)