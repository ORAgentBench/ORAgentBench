# Instructor Notes

Source inspiration combines dynamic liner slot allocation with empty-container inventory/repositioning, online booking acceptance, and sequential empty-container control. The public task is anonymized and synthetic; future event data appears only in step workdirs.

Key hidden checks: exact CSV schema, one decision per visible booking, no invisible future bookings, contiguous time-feasible booking paths, capacity sharing between laden and empty containers, reefer plug and DG1 limits, empty stock conservation with lease caps, daily gate limits, service floors, event-specific protected slot blocks, reefer/DG1 transfer limits, direct-sailing medical reefer rules, mandatory medical reefers, frozen previous commitments, and change penalties for non-frozen replans.

The final instance has 6 ports, 20 vessel legs, 128 final visible bookings, 2 container types, 15 planning days, and 3 online decision steps. It is designed to require path-based network reasoning plus heuristic repair under a five-minute solve limit. The reference oracle now uses multi-start construction plus evaluator-screened empty-repositioning local search; the final step reference replaces most emergency leases with feasible empty moves and keeps `best_bound: null`.
