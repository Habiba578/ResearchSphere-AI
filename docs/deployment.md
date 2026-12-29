# Deployment Guide

This guide explains how to run ResearchSphere AI locally and documents the requirements for a future public deployment.

The current application uses:

- **React + TypeScript + Vite** for the frontend.
- **FastAPI** for the backend API.
- **LangGraph** for the multi-agent research workflow.
- **SQLite** for checkpointing and research history.
- **Ollama** for local LLM generation.

## 1. Local setup

### Prerequisites

Install the following:

- Python 3.12
- Node.js and npm
- Git
- [Ollama](https://ollama.com)
- An internet connection for collecting live academic and web sources.

### Install the Ollama model

Start Ollama and download the configured model:

```powershell
ollama pull llama3.2:latest
```

Keep the Ollama application or server running while using the research system.

### Install backend dependencies

From the project root:

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Run the Ollama configuration check:

```powershell
python scripts/check_ollama.py --prompt
```

### Start the FastAPI backend

Open a PowerShell terminal in the project root:

```powershell
python -m uvicorn research_system.api:app --app-dir src --host 127.0.0.1 --port 8000 --reload
```

The API will be available at:

- API: `http://127.0.0.1:8000`
- Interactive API documentation: `http://127.0.0.1:8000/docs`
- Health endpoint: `http://127.0.0.1:8000/api/health`

Keep this terminal running.

### Start the React frontend

Open a second PowerShell terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open the local frontend address:

`http://localhost:5173`

Keep both the backend and frontend running while using the application.

## 2. Using the application

1. Open the React frontend.
2. Enter a research topic in Research Workspace.
3. Start the research workflow.
4. Review the planned tool calls and respond to the tool approval request.
5. Allow the agents to collect and process research sources.
6. Review the generated draft in Human Review.
7. Approve or reject the draft and provide feedback when needed.
8. Open the completed report in Reports and download it.
9. Use History to inspect previous research workflows and Agent Activity to inspect execution events.

The workflow uses LangGraph checkpoints to support interruptions and resumptions.

## 3. CLI option

The command-line interface is also available:

```powershell
$env:PYTHONPATH = "src"
python -m research_system.cli "Your research topic"
```

The CLI uses the same research service and workflow.

## 4. Automated testing

The GitHub Actions workflow is defined in:

`.github/workflows/tests.yml`

It installs the project dependencies and runs the automated pytest suite.

Run tests locally from the project root:

```powershell
python -m pytest .\tests\ -v
```

The React frontend can be checked separately:

```powershell
cd frontend
npm run build
npm run lint
```

## 5. Public deployment requirements

The application is currently configured for local development. A public deployment requires separate hosting for the React frontend and FastAPI backend.

Before deployment, the following changes are necessary:

1. Make the frontend API base URL configurable instead of hard-coding `http://127.0.0.1:8000`.
2. Configure FastAPI CORS to allow the actual deployed frontend domain.
3. Deploy the FastAPI backend to a server that can run the required Python dependencies.
4. Deploy the React production build to a frontend hosting service.
5. Configure environment variables and secrets securely on the hosting platforms.
6. Provide persistent storage for SQLite checkpoints and research history if workflow state must survive server restarts.
7. Verify that all required external research services are reachable from the backend.

### LLM hosting considerations

The default LLM setup uses Ollama running locally.

A cloud-hosted backend cannot automatically access Ollama running on a user's laptop. Public deployment therefore needs an LLM endpoint accessible to the backend, such as a separately hosted model service or a supported OpenAI-compatible provider.

Any required API keys must be configured as secure environment variables on the hosting platform. Never commit real API keys or `.env` files to GitHub.

### Current deployment status

The project is configured for local React + FastAPI operation.

A public deployment has not been configured by this guide. A working public URL should only be shared after the frontend, backend, API connectivity, LLM configuration, and persistent storage have been deployed and tested.

## 6. Security and configuration

- Keep `.env` out of Git commits.
- Do not publish API keys, credentials, or private configuration.
- Use `.env.example` as a reference for environment variables.
- Do not expose the local Ollama server or development API unnecessarily.
- Configure production secrets through the hosting platform's environment-variable settings.
- Review CORS and network access before making the API public.
