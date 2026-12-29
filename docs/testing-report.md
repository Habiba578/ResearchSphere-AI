# Testing Report

## Environment Used for Verification

- Python 3.12
- LangGraph-based research workflow
- FastAPI backend
- React + TypeScript + Vite frontend
- Ollama local LLM integration
- SQLite checkpoint and history persistence
- Pytest test framework

The automated test suite uses injected test dependencies (`FakeLLM` and `FakeSearchTool`) from `tests/fakes.py`. This allows workflow and API tests to run without requiring a live Ollama server or external search services.

These fakes are used only in tests. The application itself does not include a fake or demonstration mode.

## Automated Test Results

Latest recorded full test-suite result:

```text
104 passed
```

**Verification date:** 2026-12-29

The result covers the current automated Python test suite after removal of the Streamlit-specific tests.

## Test Coverage

### 1. State and Configuration

File: `tests/test_state_and_config.py`

- Initial research-state defaults.
- Empty research-topic rejection.
- Source-merge reducer and duplicate removal.
- Ollama as the default LLM provider.
- Default Ollama URL and model configuration.
- Provider aliases and configuration validation.
- Environment-variable parsing.
- Invalid numeric configuration handling.
- Confirmation that no demo provider is configured.

### 2. Search Tools

File: `tests/test_tools.py`

- HTML text cleaning.
- Citation formatting.
- DuckDuckGo result parsing and invalid redirect URL filtering.
- Wikipedia response parsing and HTTP request structure.
- arXiv Atom feed parsing.
- Tavily response parsing.
- Composite search result merging and de-duplication.
- Handling partial search-backend failures.
- Reporting errors when all search backends fail.
- Default search-backend selection.
- HTTP retry behavior.

External HTTP behavior is mocked in the automated tests.

### 3. Ollama Provider

File: `tests/test_ollama.py`

- Default Ollama provider selection.
- ChatOllama configuration using the selected model and URL.
- Ollama `/api/tags` response parsing.
- Missing model and unavailable server errors.
- Model-name matching.
- Generation-time connection and model errors.
- Friendly setup guidance when Ollama is unavailable.
- Prevention of fake output when the local model cannot be reached.

### 4. Agents and Workflow

File: `tests/test_agents.py`

- Supervisor routing.
- Research-question parsing.
- Research-agent execution.
- Search failure propagation.
- Summarization draft generation.
- Draft revision.
- References section containing collected source URLs.

### 5. Academic Tools, Validation, History and PDF

File: `tests/test_academic_and_more.py`

- Semantic Scholar and Crossref response parsing.
- Author, publication-year and DOI extraction.
- Pydantic input and source validation.
- DOI lookup and reference verification.
- Matching, mismatching and unresolved DOI cases.
- arXiv metadata extraction.
- DOI-based source de-duplication.
- Supervisor retry routing.
- Bounded graph retry behavior.
- SQLite history persistence and reopening.
- PDF generation and PDF byte validation.
- Optional Gemini-provider configuration errors.
- Empty LLM response handling.

### 6. FastAPI Backend

File: `tests/test_api.py`

Nine API tests cover:

- Health endpoint response.
- Starting research and pausing for tool approval.
- Approving research tools and then approving the draft.
- Rejecting tool approval.
- Requiring feedback when rejecting a draft.
- Retrieving research by thread ID.
- Retrieving research history.
- Returning 404 for an unknown research thread.
- Downloading the final PDF report after approval.

The tests use FastAPI's `TestClient` and an injected fake-backed research service.

### 7. Tool Approval

File: `tests/test_tool_approval.py`

- Workflow pauses before research tools execute.
- Approval allows the planned tools to execute.
- Rejection prevents tool execution and records reviewer feedback.
- Tool-approval checkpoint survives a restart using the same SQLite database.

### 8. End-to-End Workflow Integration

File: `tests/test_integration.py`

- Complete research workflow.
- Initial tool-approval interruption.
- Human-review interruption after research.
- Draft, sources and research questions in the review state.
- Final report generation after approval.
- Activity-log verification.
- Reject, revise and approve workflow.
- Revision limit enforcement.
- Checkpoint persistence and resume after service restart.
- Thread isolation between concurrent research topics.
- Invalid resume-decision handling.

### 9. DOI Verification Integration

File: `tests/test_doi_verification_integration.py`

- No search or verification calls before approval.
- No research execution when tool approval is rejected.
- Planned-tools listing.
- DOI verification enrichment after approval.
- Summary and activity-log updates.
- Bounded verification attempts.
- Honest recording of verification failures.
- Duplicate-source metadata enrichment.
- Citation marker handling.
- Checkpoint persistence across separate processes.
- Long-report PDF regression coverage.

### 10. Citation Validation

File: `tests/test_citation_validation.py`

This test module covers citation and reference validation behavior.

## Additional Verification Performed

### Search and DOI Verification

Previous live verification exercises included:

- Crossref, arXiv and Wikipedia search through the tool implementations.
- DOI lookup and reference verification against returned metadata.
- Handling of Semantic Scholar rate limits.
- Composite search continuing when an individual backend fails.

These checks are separate from the automated mocked test suite.

### Ollama Client Integration

A local fake Ollama HTTP server was used to exercise the ChatOllama client integration, including:

- `/api/tags` model preflight.
- `/api/chat` generation requests.
- Multiple generation calls.
- Human-review interruption.
- Approval and final report completion.

This verifies the client integration path, not the quality of a real-model response.

### Ollama Availability Check

The Ollama verification script was tested with no server running. It correctly reported the unavailable service and returned a failure exit code with setup guidance.

### CLI Error Handling

The CLI was tested without an available Ollama server. It returned a friendly setup error and did not produce a fake research report.

### CI Installation

The project installation command used by CI was verified:

```powershell
pip install -e ".[dev]"
```

## Not Verified / Known Limitations

- **Real-model performance:** A successful client integration test does not establish the speed or quality of every real Ollama model on every machine.
- **External search availability:** DuckDuckGo, Semantic Scholar, Crossref, arXiv, Wikipedia and Tavily availability depends on external services, network conditions and API limits.
- **Live Tavily search:** A real API-key-backed search should be verified separately.
- **Live Gemini generation:** Requires a valid Google API key and separate runtime verification.
- **React production build:** Must be verified using `npm run build` after the latest frontend changes.
- **Frontend lint:** Must be verified using `npm run lint` after the latest frontend changes.
- **GitHub Actions:** A successful local test run does not by itself prove that the remote GitHub Actions workflow has passed.
- **Public deployment:** No public deployment is claimed by this report. Hosting, environment variables, CORS configuration, persistent storage and an accessible LLM endpoint must be configured and tested separately.

## Conclusion

The latest recorded automated Python test run completed with **104 passing tests**. The suite covers the LangGraph workflow, agent behavior, search tools, Ollama integration, approval interruptions, checkpoint persistence, FastAPI endpoints, citation validation and PDF generation.

The current application interface is React + TypeScript, with FastAPI providing the backend API. The previous Streamlit interface and its dedicated tests are no longer part of the current application.