import os 
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from utils.llm_pick import pick_llm
from utils.database import DatabaseUtil
from models.schema import AgentSchema, JudgeSchema
from langchain_core.messages import HumanMessage


# ---------------------------- AI Agent Code ----------------------------------

# curate question state
def curate_ques(state: AgentSchema) -> AgentSchema:
    user_question = state.user_question
    llm = pick_llm("low")
    prompt = f"Curate the following question: {user_question}"
    response = llm.invoke(prompt)
    
    state.curated_ques = response
    state.messages = state.messages + [HumanMessage(content=f"{response}")] # Append the curated question to the messages list
    return state


def prompt_query_context(state: AgentSchema) -> AgentSchema:
    
    curated_question = state.curated_ques
    
    # need the database schema for context to pass to llm
    
    conn_details = {
        "host": os.environ['host'],
        "port": os.environ['port'],
        "user": os.environ['user'],
        "password": os.environ['password'],
        "dbname": os.environ['database']
    }
    
    obj = DatabaseUtil(conn_details)
    
    schema_info = obj.schema_details("public") # Fetch schema details for the 'public' schema

    # Constructing the prompt query for the agent to generate the SQL query
    prompt = f"""
    You are an SQL analyst agent. Your task is to convert the user's natural language 
    query into Postgres SQL query that can be executed on the database. You are provided 
    with the user's original query and the schema details of the database, including
    table names, column names, data types, and sample data for each table so that 
    you can understand the structure of the database and generate an accurate SQL query.
    Unless user explicitly asks for specific number of rows, always limit the output to 10 rows.
    Note - Just generate the SQL query without any explanation or additional text because
    this query will be executed directly on the database. So, the output should be SQL
    ready to be executed without any modifications.  
    
    User's Original Query: {curated_question}

    Database Schema Details:
    {schema_info}
    
    """    
    
    state.prompt_query_context = prompt
    return state  
   
    
# Generate SQL Query Node
def generate_sql(state: AgentSchema) -> AgentSchema:
    
    prompt = state.prompt_query_context
    
    llm = pick_llm("medium")
    generated_sql_query = llm.invoke(prompt) # Generate the SQL query using the LLM 
    
    state.generated_sql_query = generated_sql_query  
    
    return state


def is_safe_sql(state: AgentSchema) -> AgentSchema:
    
    sql_query = state.generated_sql_query
    
    llm = pick_llm("mdeium")
    llm_judge = llm.with_structured_output(JudgeSchema)
    
    prompt = f"""
    You are an SQL Judge for data security. Your task is to determine whether the SQL query is 
    safe or not. The SQL query should only be used for data retrieval and should not modify the 
    database in any way. Neither the SQL query nor the prompt should contain any SQL commands that can modify the
    database, such as INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE, CREATE, or any other commands that can change
    the structure or content of the database. If the SQL query is safe, respond with 'Yes' otherwise respond with 
    'No'. Additionally, provide comments explaining your decision.
    Here's the SQL query to evaluate:
    {sql_query}"""
    
    response = llm_judge.invoke(prompt).model_dump() # Get the structured output as a dictionary
    
    state.is_safe = response['answer']
    
    return state