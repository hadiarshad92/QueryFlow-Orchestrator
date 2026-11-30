# QueryFlow-Orchestrator

A multi-agent AI data orchestration system built with **LangGraph** and **LangChain** that routes natural-language requests between an automated **SQL Analyst** (with LLM-as-Judge safety guardrails) and an **ETL Analyst** (for API extraction and Pandas-based data transformation).

---

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [Architecture](#architecture)
  - [1. Orchestrator Agent](#1-orchestrator-agent)
  - [2. SQL Analyst Agent](#2-sql-analyst-agent)
  - [3. ETL Analyst Agent](#3-etl-analyst-agent)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Database Schema](#database-schema)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
  - [Environment Variables](#environment-variables)
  - [Database Setup](#database-setup)
- [Usage](#usage)
  - [Run the Orchestrator](#run-the-orchestrator)
  - [Run Individual Agents](#run-individual-agents)
- [Security & Guardrails](#security--guardrails)
- [Author](#author)

---

## Overview

**QueryFlow-Orchestrator** provides a unified natural-language interface for querying relational data and executing lightweight ETL workflows. Given a user prompt, a top-level router classifies the intent (`sql` or `etl`) using structured LLM output and delegates execution to the corresponding LangGraph sub-graph:

- **SQL queries** are refined, enriched with live PostgreSQL schema metadata and sample rows, translated into SQL, audited by an LLM-as-Judge security node to enforce read-only access, executed against PostgreSQL, and summarized into plain English.
- **ETL requests** are handled by a tool-calling agent capable of extracting JSON payloads from REST APIs, persisting datasets in `csv`, `json`, or `parquet` formats, and generating/executing Pandas transformation pipelines.

---

## Key Features

- **Intent-Based Multi-Agent Routing**: Automatically classifies incoming requests into `sql` or `etl` workflows using Pydantic-validated structured output (`RouterSchema`).
- **Schema-Aware Text-to-SQL**: Dynamically introspects PostgreSQL `information_schema` tables, columns, data types, and sample rows (`DatabaseUtil.schema_details`) before generating queries.
- **LLM-as-Judge SQL Safety Guardrail**: Evaluates every generated SQL query (`JudgeSchema`) to block mutating or destructive statements (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `CREATE`) prior to execution.
- **Automated API Extraction & Transformation**: Supports REST API extraction (`extract_load_tool`) and LLM-driven Pandas code generation/execution (`transform_load_tool`) across CSV, JSON, and Parquet formats.
- **Multi-Tier LLM Selection**: Centralized model factory (`utils/llm_pick.py`) supporting OpenAI and Anthropic models tailored to task complexity.
- **Reproducible Rideshare Dataset**: Includes a 5-table PostgreSQL schema and CSV seed loader (`feed_db.py`) for immediate local testing.

---

## Architecture

QueryFlow-Orchestrator is composed of three compiled LangGraph `StateGraph` workflows backed by Pydantic state models (`models/schema.py`).

### 1. Orchestrator Agent

**Entry point**: `agents/orchestrator_agent.py` | **State**: `DataAgentSchema`

1. **`router_node`**: Invokes Anthropic `claude-sonnet-5` with structured output (`RouterSchema`) to classify the user's message as `sql` or `etl`.
2. **Conditional Routing (`route_edge`)**: Dispatches the request to either `sql_node` or `etl_node`.
3. **Sub-Agent Execution**: Runs the selected compiled graph (`sql_analyst` or `etl_analyst`) and appends the response to `state.messages`.

![Orchestrator Agent Graph](orchestrator_agent_graph.png)

---

### 2. SQL Analyst Agent

**Entry point**: `agents/sql_analyst.py` | **State**: `AgentSchema`

A deterministic, multi-stage pipeline for safe natural-language-to-SQL analytics:

1. **`curate_ques`**: Refines and clarifies the raw user question (`pick_llm("low")`).
2. **`prompt_query_context`**: Connects to PostgreSQL via `DatabaseUtil`, inspects the `public` schema (tables, columns, types, and 5 sample rows per table), and builds the SQL generation prompt.
3. **`generate_sql`**: Produces a PostgreSQL query (`pick_llm("medium")`), defaulting to `LIMIT 10` unless otherwise specified.
4. **`is_safe_sql`**: An LLM-as-Judge node (`JudgeSchema`) verifies that the query is strictly read-only.
5. **Conditional Execution (`is_query_safe_condition`)**:
   - **`execute_sql`** (if `Yes`): Executes the query via `DatabaseUtil.execute_sql` and captures results.
   - **`canceled_sql`** (if `No`): Aborts execution and returns the judge's reasoning.
6. **`represent_final_answer`**: Converts raw query results into a concise, non-technical natural-language response.

![SQL Analyst Graph](sql_analyst_graph.png)

---

### 3. ETL Analyst Agent

**Entry point**: `agents/etl_analyst.py` | **State**: `ETLAgentSchema`

A ReAct-style tool-calling agent powered by `claude-sonnet-5` with two custom LangChain `@tool` bindings wrapping `utils/etl_tools.py`:

- **`llm_node`**: Reasons over the conversation history and decides whether to invoke an ETL tool or return the final response.
- **`tool_node`** (`ToolNode`): Executes `extract_load_tool` (REST API → CSV/JSON/Parquet) or `transform_load_tool` (samples the input file's top 3 rows, generates Pandas transformation code via LLM, and runs it).
- Loops back from `tool_node` to `llm_node` until `tools_condition` routes to `END`.

![ETL Analyst Graph](etl_analyst_graph.png)

---

## Tech Stack

| Category | Technology | Details |
| :--- | :--- | :--- |
| **Language** | Python `>=3.14` | Specified in `.python-version` & `pyproject.toml` |
| **Agent Framework** | LangGraph `>=1.2.24`, LangChain `>=1.5.2` | Stateful graph orchestration & tool-calling |
| **LLM Providers** | `langchain-openai` `>=1.8.5`, `langchain-anthropic` `>=1.7.13` | `gpt-5.6-luna` (low), `gpt-5.6-terra` (medium), `gpt-5.6-sol` (high), `claude-sonnet-5` (claude) |
| **Data Validation** | Pydantic `>=2.14.4` | Graph state & structured LLM output schemas |
| **Database** | PostgreSQL, `psycopg2-binary` `>=2.9.13` | Relational storage & `COPY` bulk loading |
| **Data Processing** | Pandas `>=3.1.1`, `requests` | DataFrame transformations & HTTP extraction |
| **Package Management** | `uv` | `pyproject.toml` & `uv.lock` |
| **Utilities** | `dotenv` `>=0.9.9`, `ipython` `>=9.19.1` | Environment loading & Mermaid graph rendering |

---

## Project Structure

```text
QueryFlow-Orchestrator/
├── agents/
│   ├── orchestrator_agent.py      # Top-level router StateGraph (SQL vs. ETL)
│   ├── sql_analyst.py             # Text-to-SQL pipeline with LLM-as-Judge safety check
│   └── etl_analyst.py             # Tool-calling ETL agent (extract/load & transform/load)
├── models/
│   └── schema.py                  # Pydantic state & structured output schemas
├── utils/
│   ├── database.py                # DatabaseUtil for PostgreSQL schema inspection & execution
│   ├── etl_tools.py               # ETLTools for API extraction, sampling & Pandas execution
│   └── llm_pick.py                # Multi-tier OpenAI & Anthropic LLM factory
├── data/                          # Sample rideshare CSV datasets
│   ├── users.csv
│   ├── vehicles.csv
│   ├── rides.csv
│   ├── payments.csv
│   └── ratings.csv
├── feed_db.py                     # Creates PostgreSQL tables/indexes & bulk-loads CSVs
├── main.py                        # Application entry point invoking orchestrator_agent
├── pyproject.toml                 # Project metadata & dependency specifications
├── uv.lock                        # Locked dependency tree
├── .env.example                   # Template for required environment variables
├── .python-version                # Target Python version (3.14)
├── orchestrator_agent_graph.png   # Exported LangGraph diagram for Orchestrator
├── sql_analyst_graph.png          # Exported LangGraph diagram for SQL Analyst
├── etl_analyst_graph.png          # Exported LangGraph diagram for ETL Analyst
└── test_schema_details.txt        # Example schema context output from DatabaseUtil
```

---

## Database Schema

The included `feed_db.py` script provisions a rideshare analytics schema in PostgreSQL (`public` schema) with foreign-key constraints and indexes across five tables:

| Table | CSV Source | Description |
| :--- | :--- | :--- |
| `public.users` | `data/users.csv` | Rider and driver profiles (`user_id`, `user_type`, `city`, `province`, `signup_date`, `is_active`) |
| `public.vehicles` | `data/vehicles.csv` | Driver vehicles linked to `users(user_id)` (`make`, `model`, `year`, `license_plate`) |
| `public.rides` | `data/rides.csv` | Trip records linking `rider_id` and `driver_id` with timestamps, coordinates, `distance_km`, `fare`, `surge_multiplier`, and `status` |
| `public.payments` | `data/payments.csv` | Payment transactions linked to `rides(ride_id)` and `users(user_id)` (`amount`, `payment_method`, `payment_status`) |
| `public.ratings` | `data/ratings.csv` | Ride ratings (`1`–`5` check constraint) and comments linked to rides, riders, and drivers |

---

## Getting Started

### Prerequisites

- **Python 3.14+**
- **PostgreSQL** (local or remote instance)
- **[uv](https://docs.astral.sh/uv/)** (recommended) or `pip`
- API keys for **OpenAI** and **Anthropic**

### Installation

1. **Clone the repository**

   ```bash
   git clone <repository-url>
   cd QueryFlow-Orchestrator
   ```

2. **Install dependencies**

   Using `uv` (recommended):

   ```bash
   uv sync
   ```

   Or using `pip`:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -e .
   ```

### Environment Variables

Copy `.env.example` to `.env` and populate your credentials:

```bash
cp .env.example .env
```

| Variable | Description | Example |
| :--- | :--- | :--- |
| `OPENAI_API_KEY` | OpenAI API key for `gpt-5.6-*` models | `sk-...` |
| `ANTHROPIC_API_KEY` | Anthropic API key for `claude-sonnet-5` | `sk-ant-...` |
| `host` | PostgreSQL server hostname | `localhost` |
| `port` | PostgreSQL server port | `5432` |
| `database` | Target PostgreSQL database name | `db-name` |
| `user` | PostgreSQL username | `postgres` |
| `password` | PostgreSQL password | `your-password` |

### Database Setup

Ensure your target PostgreSQL database exists, then run `feed_db.py` to create the tables, indexes, and bulk-load the CSV datasets from `data/`:

```bash
uv run python feed_db.py
```

---

## Usage

### Run the Orchestrator

`main.py` invokes `orchestrator_agent` with a natural-language prompt:

```bash
uv run python main.py
```

Example prompts handled by the orchestrator:

- **SQL Route**: `"What are the different types of Payment Methods we have in our database"`
- **ETL Route**: `"I want to extract the data from the API endpoint 'https://pokeapi.co/api/v2/pokemon' and save it to data/extract folder in the csv format"`

### Run Individual Agents

Each agent module also includes a standalone `__main__` block that exports its LangGraph Mermaid diagram (`*.png`) and runs a sample invocation:

```bash
# Run Orchestrator directly
uv run python agents/orchestrator_agent.py

# Run SQL Analyst directly
uv run python agents/sql_analyst.py

# Run ETL Analyst directly
uv run python agents/etl_analyst.py
```

---

## Security & Guardrails

- **SQL Read-Only Enforcement**: All LLM-generated SQL queries pass through `is_safe_sql` (`JudgeSchema`) before reaching PostgreSQL. Any query containing mutating DDL/DML commands is intercepted and routed to `canceled_sql`.
- **Credential Management**: Database credentials and LLM API keys are loaded from `.env` via `python-dotenv` and excluded from version control via `.gitignore`.
- **Dynamic Code Execution Note**: `ETLTools.execute_code` runs LLM-generated Pandas code via Python's `exec()`. If deploying in a multi-tenant or production environment, run ETL execution inside an isolated sandbox/container.

---

