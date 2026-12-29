# ResearchSphere AI — Multi-Agent Academic Research Assistant

ResearchSphere AI is an AI-powered academic research assistant built with **Python, LangGraph, LangChain, FastAPI, and React**. A **Supervisor Agent** coordinates a **Research Agent** and a **Summarization Agent** through a LangGraph workflow with a custom state schema, **SQLite checkpointing**, and **Human-in-the-Loop (HITL)** approval stages.

The React + TypeScript frontend communicates with the FastAPI backend, allowing users to enter research topics, inspect agent activity, approve planned tool execution, review generated reports, and approve or reject drafts with feedback.

**The default LLM runs locally through [Ollama](https://ollama.com)** — no API key is required for the default setup. Google Gemini and OpenAI-compatible providers are optional alternatives.

**Research uses real academic and general sources**, including Semantic Scholar, Crossref, arXiv, Wikipedia, and DuckDuckGo. Available authors, publication dates, DOIs, and source URLs are collected and used in the research workflow.

The shipped application does not use a demo or fake-generation mode. Tests use test doubles only at the testing boundary. If Ollama is unavailable, the application reports the problem instead of presenting fake generation as real output.

---

## How It Works

```mermaid
flowchart TD
    START([User enters topic]) --> SUP[Supervisor Agent]
    SUP -->|plan_research| PLAN[Research Agent - planning]
    PLAN --> SUP
    SUP -->|tool_approval| TAPPR[Human approval before tool execution]
    TAPPR --> SUP
    SUP -->|research| RES[Research Agent - source collection]
    SUP -->|summarize| SUM[Summarization Agent]
    SUP -->|human_review| HITL[Human review interrupt]
    SUP -->|revise| REV[Summarization Agent - revision]
    SUP -->|finalize| FIN[Finalize report]
    RES --> SUP
    SUM --> SUP
    HITL --> SUP
    REV --> SUP
    FIN --> END([Final Markdown/PDF report])
    RES -.-> TOOLS[Academic and general research tools]
    RES -.-> VERIFY[DOI lookup and reference verification]
    SUP -.-> DB[(SQLite checkpoint and history)]
```

### Workflow Explanation

1. **Supervisor Agent:** Inspects the shared state after every workflow step and decides what happens next using rule-based routing. If a step fails transiently, it allows a bounded retry using `MAX_RETRIES`. If the retry budget is exhausted, the actual error is raised rather than hidden.

2. **Research Agent:** Plans research questions using the configured LLM. Planning does not execute external tools. After human approval, it collects real academic and general sources using the research tools, with Pydantic validation.

3. **DOI Verification:** The workflow checks collected DOI references using Crossref, with doi.org CSL-JSON as a fallback. Verification checks registered metadata against collected records. Sources can receive statuses such as verified, metadata mismatch, unresolved, or not checked. Verification failures are reported honestly.

4. **Summarization Agent:** Converts collected findings into a structured Markdown report containing an executive summary, key findings, source analysis, limitations or research gaps, conclusion, and numbered citations. References are rebuilt from the collected sources.

5. **Human-in-the-Loop:** The workflow pauses at two approval stages:
   - **Tool approval:** Planned research tools and queries are shown to the user before execution. Approved plans proceed; rejected plans stop without executing the planned research tools.
   - **Report review:** The user reviews the draft report and can approve it or reject it with feedback for revision. Revisions are bounded by `MAX_REVISIONS`.

6. **SQLite Checkpointing:** Workflow state is checkpointed in SQLite using a thread ID. Paused approval and review stages can be resumed after an application restart.

---

## Setup (Step by Step)

### 1. Install Ollama and Download the Model

Install Ollama from:

https://ollama.com

Open a terminal and download the default model:

```powershell
ollama pull llama3.2:latest
```

Verify installation:

```powershell
ollama list
```

You should see `llama3.2:latest` in the list.

Make sure Ollama is running before using the application. You can open the Ollama application or run:

```powershell
ollama serve
```

The default model is `llama3.2:latest`. Model performance and memory requirements depend on the available hardware. The project uses configurable context and output limits to keep generation manageable.

Other Ollama models can be used by downloading them first and changing the model configuration in `.env`.

### 2. Install the Python Backend

From the project root:

```powershell
python -m venv .venv
```

Activate the environment on Windows:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

If you use the project test dependencies:

```powershell
pip install -e ".[dev]"
```

### 3. Install the Frontend Dependencies

Open a terminal in the project root:

```powershell
cd frontend
npm install
```

Return to the project root when needed:

```powershell
cd ..
```

### 4. Check Ollama Setup

From the project root:

```powershell
python scripts/check_ollama.py
```

To also send a test prompt:

```powershell
python scripts/check_ollama.py --prompt
```

The checker reports whether the Ollama server and configured model are available.

### 5. Run the Application

The application has two components. Start them in separate terminals.

**Terminal 1 — FastAPI Backend**

From the project root, with the Python virtual environment activated:

```powershell
python -m uvicorn research_system.api:app --app-dir src --host 127.0.0.1 --port 8000 --reload
```

Backend API:

`http://127.0.0.1:8000`

Interactive API documentation:

`http://127.0.0.1:8000/docs`

**Terminal 2 — React Frontend**

From the project root:

```powershell
cd frontend
npm run dev
```

Open the application:

`http://localhost:5173`

Keep both terminals running while using the application.

### 6. CLI Usage

A command-line interface is also available:

```powershell
$env:PYTHONPATH = "src"
python -m research_system.cli "Your research topic"
```

---

## Configuration

The default Ollama setup does not require an API key.

To change configuration, copy `.env.example` to `.env` and edit the required values.

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama` (default), `gemini` (optional), or `openai-compatible` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama server address |
| `MODEL_NAME` | `llama3.2:latest` | Model for the selected provider |
| `OLLAMA_MODEL` | — | Optional Ollama model override |
| `OLLAMA_NUM_CTX` | `4096` | Ollama context window |
| `OLLAMA_NUM_PREDICT` | `1024` | Maximum output tokens per generation |
| `GOOGLE_API_KEY` | — | API key for optional Gemini provider |
| `LLM_API_KEY` | — | API key for an OpenAI-compatible provider |
| `LLM_BASE_URL` | — | Hosted API endpoint |
| `LLM_MODEL` | `gpt-4o-mini` | Hosted model name |
| `TAVILY_API_KEY` | — | Optional Tavily search integration |
| `SEMANTIC_SCHOLAR_API_KEY` | — | Optional key to increase Semantic Scholar rate limits |
| `DATABASE_PATH` | `data/checkpoints.db` | SQLite checkpoint and history database |
| `MAX_REVISIONS` | `2` | Maximum human-feedback revision rounds |
| `MAX_SOURCES` | `6` | Maximum sources collected per run |
| `MAX_RETRIES` | `1` | Bounded retries per failed workflow step |

Secrets are read from environment variables and must never be hard-coded. The `.env` file is excluded from Git through `.gitignore`.

---

## Teacher Requirements — Where Each Is Implemented

Assignment: *Project 3: LangGraph Multi-Agent System with Human-in-the-Loop.*

| Requirement | Implementation |
|---|---|
| Supervisor-based multi-agent workflow | `agents/supervisor.py` coordinates workflow steps and routes execution |
| LangGraph | `graph.py` implements a StateGraph with nodes, conditional edges, and workflow transitions |
| Persistent checkpointing | SQLite checkpointer in `graph.py`, configured through `DATABASE_PATH`, with thread IDs and resume support |
| Custom state schemas | `state.py` defines the TypedDict state and reducers |
| Data validation | Pydantic validation in `schemas.py` and API schemas |
| Manual approval for critical tool execution | `tool_approval` interrupt pauses the workflow before planned research tool execution |
| Human report review | `human_review` interrupt allows the user to approve or reject a draft report |
| Feedback-based revision | Rejected drafts return to the Summarization Agent for bounded revision |
| Persistent workflow resume | SQLite checkpoints preserve interrupted workflow state across application restarts |

**Note:** SQLite is the implemented persistence mechanism. Redis is not currently used.

---

## Optional: Google Gemini Provider

Ollama is the default provider and does not require an API key.

To use Gemini instead:

1. Obtain an API key from Google AI Studio:

   https://aistudio.google.com/apikey

2. Copy `.env.example` to `.env` and configure:

```env
LLM_PROVIDER=gemini
GOOGLE_API_KEY=your_api_key
MODEL_NAME=gemini-2.5-flash
```

3. Run the application using the normal backend and frontend commands.

Selecting Gemini without the required API key results in a configuration error. Never commit `.env` to GitHub.

An OpenAI-compatible provider is also supported through the relevant environment variables.

---

## Research Tools and API Limits

| Tool | API / Library | Key Needed | Purpose |
|---|---|---|---|
| Semantic Scholar | `api.semanticscholar.org/graph/v1` | Optional | Academic paper search and metadata |
| Crossref | `api.crossref.org/works` | No | Academic publication search and DOI metadata |
| DOI lookup | Crossref and doi.org CSL-JSON | No | DOI resolution and reference verification |
| arXiv | `export.arxiv.org/api` | No | Scientific papers and preprints |
| Wikipedia | `en.wikipedia.org/w/api.php` | No | General background information |
| DuckDuckGo | `ddgs` package | No | General web search |
| Tavily | Tavily API | Optional | Alternative web search integration |

Research tools validate their inputs and outputs, use timeouts, and apply bounded retries for transient failures.

Individual source services can be unavailable or rate-limited. The application reports source collection and verification problems rather than silently treating failed sources as verified.

---

## Interface Sections

The React frontend provides the following main sections:

- **Overview:** Application overview and research activity information.
- **Research Workspace:** Enter a research topic and initiate a research workflow.
- **Agent Activity:** Inspect workflow progress and agent activity.
- **Human Review:** Review pending approvals, approve planned tool execution, and review or reject draft reports with feedback.
- **Reports:** Access generated research reports and available downloads.
- **History:** Access previous research sessions and their saved workflow information.

The frontend communicates with the backend through the FastAPI API.

---

## Architecture Diagram

```mermaid
flowchart LR
    UI[React + TypeScript Frontend] --> API[FastAPI Backend]
    API --> SVC[ResearchService]
    SVC --> GRAPH[LangGraph Workflow]

    GRAPH --> SUP[Supervisor Agent]
    GRAPH --> RES[Research Agent]
    GRAPH --> SUM[Summarization Agent]

    RES --> TOOLS[Academic and General Search Tools]
    RES --> VERIFY[DOI Lookup and Reference Verification]

    RES --> LLM[LLM Layer]
    SUM --> LLM

    LLM --> OLLAMA[Ollama - Default]
    LLM -.-> GEMINI[Gemini - Optional]
    LLM -.-> HOSTED[OpenAI-Compatible - Optional]

    GRAPH --> DB[(SQLite Checkpoints)]
    SVC --> HIST[(SQLite History)]

    API --> PDF[Markdown and PDF Report Endpoints]
    UI --> PDF
```

### Main Components

| Component | Responsibility |
|---|---|
| React frontend | User interface and interaction |
| FastAPI | Backend API and frontend communication |
| ResearchService | Application-level workflow operations |
| LangGraph | Multi-agent workflow orchestration |
| Supervisor Agent | Workflow routing and coordination |
| Research Agent | Research planning and source collection |
| Summarization Agent | Report generation and revision |
| SQLite | Workflow checkpointing and research history |
| Ollama | Default local LLM provider |

---

## Limitations

- Research quality depends on the selected LLM. Smaller local models can produce incomplete or incorrect information.
- Generated research reports should be reviewed before academic use.
- Source APIs may rate-limit requests or become temporarily unavailable.
- DOI verification depends on available registration metadata and external services.
- PDF export uses the fonts supported by the PDF implementation; some Unicode characters may not render as expected.
- A cloud-hosted backend cannot automatically access Ollama running on a personal laptop.
- Public deployment requires a separately accessible backend, frontend configuration, and a reachable LLM provider.

---

## Troubleshooting

**Could not reach the Ollama server**

Make sure Ollama is running. Open the Ollama application or run:

```powershell
ollama serve
```

Then check:

```powershell
python scripts/check_ollama.py
```

**Model is not downloaded**

Download the configured model:

```powershell
ollama pull llama3.2:latest
```

Check installed models:

```powershell
ollama list
```

**Generation is slow**

Local model generation can take time, especially on CPU. Close unnecessary applications and check available system resources.

**Could not collect real sources**

Check your internet connection and the availability of academic search services. Some APIs may be rate-limited or temporarily unavailable.

**Frontend cannot connect to backend**

Make sure the FastAPI backend is running on port `8000` and the frontend is using the correct backend API configuration.

**Python command is not recognized**

On Windows, try `py` instead of `python`, or reinstall Python with the PATH option enabled.

**Frontend dependencies are missing**

From the frontend directory, run:

```powershell
npm install
```

---

## Project Structure

```text
ResearchSphere-AI/
│
├── .github/
│   └── workflows/
│       └── tests.yml
│
├── frontend/
│   ├── public/
│   ├── src/
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.ts
│
├── scripts/
│   └── check_ollama.py
│
├── src/
│   └── research_system/
│       ├── agents/
│       │   ├── supervisor.py
│       │   ├── research.py
│       │   └── summarization.py
│       │
│       ├── __init__.py
│       ├── academic_tools.py
│       ├── api.py
│       ├── api_schemas.py
│       ├── cli.py
│       ├── config.py
│       ├── graph.py
│       ├── history.py
│       ├── llm.py
│       ├── report_pdf.py
│       ├── schemas.py
│       ├── service.py
│       ├── state.py
│       └── tools.py
│
├── tests/
│
├── docs/
│   ├── architecture.md
│   ├── deployment.md
│   ├── user-guide.md
│   ├── testing-report.md
│   └── verification-report.md
│
├── data/
├── .env.example
├── .gitignore
├── pyproject.toml
├── requirements.txt
└── README.md
```

---

## Running the Tests

Install development dependencies:

```powershell
pip install -e ".[dev]"
```

Run the test suite:

```powershell
python -m pytest .\tests\ -v
```

The test suite covers workflow state, search tools, agents, supervisor routing, LLM provider configuration, graph execution, human approval paths, feedback-based revisions, and checkpoint resume.

Tests use test doubles at external service boundaries, so the test suite does not require a running Ollama server or live research API calls.

### Frontend Build

From the frontend directory:

```powershell
cd frontend
npm run build
```

To run frontend lint checks:

```powershell
npm run lint
```

---

## Deployment

The local application uses React + FastAPI and Ollama. Public deployment is a separate configuration task.

**Important:** A cloud-hosted backend cannot connect to Ollama running on your personal laptop automatically.

A public deployment requires:

1. A hosted FastAPI backend.
2. A separately hosted React frontend.
3. Correct frontend API base URL configuration.
4. CORS configuration for the deployed frontend domain.
5. A cloud-accessible LLM provider or a separately hosted Ollama service.
6. Secure environment variables for API keys.
7. Persistent storage for SQLite databases and workflow checkpoints.

The local development setup is documented in [docs/deployment.md](docs/deployment.md).

**A public deployment URL should only be shared after the deployed application has been tested successfully.** This README does not claim that a public deployment is already configured.

---

## Technologies

Python · FastAPI · React · TypeScript · Vite · LangGraph · LangChain · Ollama · Google Gemini (optional) · OpenAI-Compatible Providers (optional) · Semantic Scholar · Crossref · arXiv · Wikipedia · DuckDuckGo · Pydantic · SQLite · fpdf2 · Pytest · GitHub Actions

---

## License

No license has been chosen yet. Before publishing the repository, the project owner should select a license, such as MIT for permissive reuse, or leave the project without a license to retain all rights.

Third-party libraries are used through their respective licenses.