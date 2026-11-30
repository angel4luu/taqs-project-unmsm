# ADR-0008: Python tooling: uv and ruff

- **Status:** Accepted (confirmed in feature 001 plan, 2026-11-30)
- **Date:** 2026-11-02
- **Deciders:** Group 9

## Context

Five developers need reproducible environments and consistent style with minimal setup.

## Decision

- **uv** manages Python and dependencies. `pyproject.toml` is the single config file, and
  `uv.lock` is committed. The Docker image installs from the lockfile.
- **ruff** handles linting and formatting (replacing flake8, isort and black), configured in
  `pyproject.toml`.
- **pre-commit** runs ruff and basic hygiene hooks before each commit.
- Python version: **3.12** (pinned in `.python-version` and the Docker base image).

## Consequences

- Fast installs and one command (`uv sync`) to set up.
- Developers need to install uv (one command, works on Linux, macOS and Windows).

## Alternatives considered

- **pip + requirements.txt**: no lockfile for transitive dependencies unless pip-tools is added.
- **Poetry**: works, but is slower and has more configuration than uv.
