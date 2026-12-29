# ResearchSphere AI — User Guide

## 1. Introduction

ResearchSphere AI is a multi-agent academic research assistant built with React, FastAPI, LangGraph and Ollama.

It helps users research academic topics, collect and verify sources, generate research reports and review the results through human approval stages.

## 2. Requirements

Before starting, make sure you have:

- Python 3.12
- Node.js and npm
- Ollama installed
- An internet connection for live research sources

## 3. Ollama setup

The default configuration uses a local Ollama model.

1. Install Ollama from https://ollama.com.
2. Open a terminal and download the configured model:

   ```powershell
   ollama pull llama3.2:latest
   ```

3. Verify the model:

   ```powershell
   ollama list
   ```

   Confirm that `llama3.2:latest` appears in the list.

4. Keep Ollama running while using the application. If necessary, start it with:

   ```powershell
   ollama serve
   ```

The first generation may take longer because the model needs to load. Research generation can take several minutes depending on the computer and source availability.

An internet connection is also required because research sources are collected from external academic and web services.

## 4. Backend setup

Open PowerShell in the project root.

Create and activate the virtual environment:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Check the Ollama configuration:

```powershell
python scripts/check_ollama.py --prompt
```

Resolve any reported configuration errors before starting research.

## 5. Start the application

The application has two components that must run separately.

### Start the FastAPI backend

In the first PowerShell terminal, run:

```powershell
python -m uvicorn research_system.api:app --app-dir src --host 127.0.0.1 --port 8000 --reload
```

The backend provides:

- API: `http://127.0.0.1:8000`
- API documentation: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/api/health`

Keep this terminal open.

### Start the React frontend

Open a second PowerShell terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open the frontend:

`http://localhost:5173`

Keep both terminals running while using ResearchSphere AI.

## 6. Using the React interface

The application provides the following sections.

### Overview

The Overview page provides the main application dashboard and system status information.

Check the backend connection before starting a research workflow.

### Research Workspace

1. Open Research Workspace.
2. Enter an academic research topic.
3. Start the research workflow.
4. Review the planned tool calls when the workflow requests approval.
5. Approve or reject tool execution.

When approved, the agents continue collecting and processing research sources.

### Agent Activity

Use Agent Activity to inspect workflow execution events and agent statuses.

This helps you understand the progress of the multi-agent research process.

### Human Review

Human Review provides the human-in-the-loop approval stages.

Depending on the workflow state:

- Review pending tool execution requests.
- Approve or reject the requested execution.
- Review the generated draft report.
- Approve the report or reject it with feedback.

If a draft is rejected, the workflow can use the feedback to revise the report, subject to its configured revision limit.

### Reports

Open Reports to access completed research reports.

The application provides report downloads through the backend, including PDF export.

### History

Use History to inspect previous research workflows and reopen their saved state when available.

## 7. CLI usage

A command-line interface is also available.

From the project root, activate the virtual environment and run:

```powershell
$env:PYTHONPATH = "src"
python -m research_system.cli "Your research topic"
```

The CLI uses the same research service and workflow.

## 8. Troubleshooting

### Backend connection error

- Confirm that the FastAPI terminal is running.
- Check `http://127.0.0.1:8000/api/health`.
- Restart the backend if it has stopped.

### Ollama connection error

- Confirm that Ollama is running.
- Run `ollama list` to verify the model is installed.
- Run `python scripts/check_ollama.py --prompt` to check the configuration.

### Frontend does not open

- Confirm that the terminal is inside the `frontend` directory.
- Run `npm install` if dependencies are missing.
- Start the frontend using `npm run dev`.

### Research takes time

Research requires local model generation and external source collection. Processing time depends on model performance, internet connectivity and source availability.

## 9. Important notes

- Keep Ollama running during local research.
- Keep both FastAPI and React development servers running.
- Do not share or commit real API keys or private environment files.
- The current frontend and backend configuration is intended for local development.
- Public hosting requires additional API URL, CORS, LLM and persistent-storage configuration.

