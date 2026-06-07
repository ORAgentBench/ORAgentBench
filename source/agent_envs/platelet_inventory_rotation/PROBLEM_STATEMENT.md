# Platelet Inventory Rotation

A hospital network must manage platelet units with a short shelf life. Each hospital begins with inventory by age. Each day it can order fresh units, transfuse available units to meet demand, carry younger units forward, and record unavoidable expiration and shortages.

The plan should minimize ordering, holding, waste, and shortage cost while respecting supplier capacity, hospital storage capacity, daily reserve stock, demand service floors, and age-bucket inventory flow.

## Data

- `hospitals.csv`: storage capacity, daily reserve requirement, and cost parameters.
- `days.csv`: daily supplier capacity and waste penalty.
- `demand.csv`: hospital-day demand and service floor.
- `initial_inventory.csv`: starting platelet units by hospital and age.

## Submission Schema

Write `/app/submissions/solution.csv` with columns `row_type,day,hospital_id,age,value`. Use `order`, `transfuse`, `ending`, `waste`, and `shortage` rows.
