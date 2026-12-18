# AGENTS.md

## Project

Leadflow is an AI-powered lead qualification and automation
workflow for the Prewise Digital AI Engineer assessment.

The objective is to build a small, reliable, measurable and
explainable AI system.

## Context loading

At the beginning of a development session:

1. Read PLAN.md.
2. Read PROGRESS.md.
3. Inspect git status and relevant existing code.
4. Read the documentation relevant to the current task.

Additional context:

- Business requirements: docs/REQUIREMENTS.md
- System architecture: docs/ARCHITECTURE.md
- Engineering decisions: docs/DECISIONS.md
- Scoring rules: docs/SCORING.md
- Evaluation methodology: docs/EVALUATION.md

The original assignment is the source of truth.

## Engineering principles

- Prefer simple and maintainable implementations.
- Use Python type hints.
- Use Pydantic for external data validation.
- Keep business logic independent of infrastructure.
- Separate LLM reasoning from action execution.
- Enforce business rules deterministically.
- Avoid unnecessary abstractions.
- Never hardcode secrets.
- Use synthetic customer data only.

## Development workflow

For each task:

1. Understand the requirements.
2. Inspect existing implementations.
3. Explain the proposed approach.
4. Implement the smallest complete change.
5. Write relevant tests.
6. Run tests and verify behaviour.
7. Explain important implementation decisions.
8. Update project documentation and progress.

Do not silently expand the scope of a task.

## Learning preferences

The developer is learning production AI engineering.

- Explain important concepts from first principles.
- Explain why a solution was chosen.
- Discuss meaningful alternatives and trade-offs.
- Highlight failure scenarios.
- Avoid generating large unexplained implementations.
- Prepare the developer to defend design decisions.

## Definition of done

A task is complete when:

- Required functionality is implemented.
- Relevant tests pass.
- Failure cases are considered.
- Documentation reflects the implementation.
- PROGRESS.md is updated.
- Remaining limitations are explicitly documented.

## Verification

Never fabricate test results or evaluation metrics.
Distinguish mocked tests from live integrations.
Report any checks that could not be executed.