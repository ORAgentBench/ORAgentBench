# Instructor Notes

This task is intended to be the harder named IndustryOR_36 task, above
IndustryOR_36_medium. The seed is a classic VRP with hard time windows; the
expansion adds realistic CBD rule tables that make a plain capacitated VRPTW
formulation insufficient without making the instance a pure large computational
stress test.

The main traps are appointment selection, low-emission zone eligibility, dock
capacity groups, return pickups that require load propagation along each route,
vehicle route-distance limits, time-dependent travel periods, forbidden
zone-to-zone movements, driver breaks inferred from waiting time, and the
escort pairs that combine same-vehicle assignment with service ordering. The
public prompt discloses every rule checked by the evaluator. Hidden files
should not be copied into public Harbor app files.
