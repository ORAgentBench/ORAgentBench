# Circular Packaging Replenishment

A meal-delivery platform operates reusable containers. Stores need enough clean containers to satisfy forecast orders, and used containers are returned to wash hubs before becoming clean inventory again. The operator wants to satisfy store service targets while controlling wash, transport, holding, and lost-order costs.

You are helping a reusable-packaging operator plan clean package replenishment and dirty package returns for a dense urban delivery network. Read `/app/PROBLEM_STATEMENT.md` and every file under `/app/data/`, build an optimization model, and write all required files under `/app/submissions`.

## Data

- `config.json`: cost weights and feasibility tolerance.
- `days.csv`: ordered planning days.
- `stores.csv`: store inventory, storage capacity, return rate, and service target.
- `wash_hubs.csv`: wash-hub initial inventory and daily washing capacity.
- `demand.csv`: forecast package demand by store and day.
- `store_hub_lanes.csv`: feasible store-hub lanes, distances, lane capacities, and transport costs.

## Rules

Clean shipments can only move on feasible lanes and are limited by lane capacity. Stores may serve less than forecast demand only within their service target. Store clean inventory carries over day to day and cannot exceed storage capacity. Dirty returns are tied to served orders and move back on feasible lanes. Wash hubs carry both clean and dirty inventory, can wash only dirty inventory on hand, and cannot exceed daily wash capacity.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`row_type,day,store_id,hub_id,value`

Use `row_type=clean_shipment` for clean packages sent from a hub to a store, `row_type=dirty_return` for dirty packages sent from a store to a hub, `row_type=wash` for hub washing quantities, and `row_type=unmet` for unmet store demand. Leave unused identifiers blank as appropriate.
