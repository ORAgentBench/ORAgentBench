# Agent Brief: Federated Learning Cohort Selection

You are helping an AI operations team choose privacy-preserving clients for a one-round federated learning sprint. Read `/app/PROBLEM_STATEMENT.md` and every file under `/app/data/`, build an optimization model, and submit all required files under `/app/submissions`.

# Federated Learning Cohort Selection

An AI operations team is preparing a federated learning sprint across privacy-sensitive edge clients. Each training stream needs enough participating clients, enough local examples, and a minimum number of clients with secure enclaves. A client can join at most one stream in this sprint.

The team wants to maximize expected model gain after accounting for privacy, GPU, and upload costs. The plan must stay within the sprint-level privacy, upload, and GPU-minute budgets.

## Data

- `config.json`: tolerance, sprint budgets, and unit operating costs.
- `clients.csv`: client region, device type, secure-enclave flag, privacy cost, reliability score, and typical upload size.
- `training_streams.csv`: stream description, minimum and maximum selected clients, minimum local examples, and secure-enclave coverage requirement.
- `client_stream_scores.csv`: eligible client-stream pairs with expected gain, examples, GPU minutes, and upload volume.

## Rules

Select only rows listed in `client_stream_scores.csv`. Each client may be assigned to at most one stream. Each stream must satisfy its client-count, local-example, and secure-enclave requirements, and cannot exceed its listed maximum client count. The selected cohort must stay within the total privacy, upload, and GPU-minute budgets.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`client_id,stream_id,selected`

Include selected pairs with `selected` equal to `1`.
