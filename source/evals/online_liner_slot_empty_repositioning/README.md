# Online Liner Slot and Empty Container Repositioning Eval

Hidden evaluator for the multi-step liner shipping task. It validates booking decisions, time-feasible vessel paths, vessel TEU and reefer capacity, DG1 segregation, empty-container inventory, lease limits, port-day gate limits, service floors, protected service blocks, transfer handling caps, medical reefer direct-sailing commitments, frozen replanning, and change-cost accounting.

The objective is profit maximization. Multi-step rewards use feasibility plus continuous quality calibrated from the heuristic reference objective and a poor feasible benchmark for each step.
