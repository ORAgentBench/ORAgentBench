# Instructor Notes

This task is based on a real sterile-processing/surgery-scheduling planning
setting, with synthetic medium-scale data. The important modeling burden is the
interaction between common case scheduling and scenario-specific tray recourse:
an apparently valid OR schedule can fail because trays are not sterile in time,
washer/assembly/sterilizer resources overlap, loaners arrive too late, or
emergency cycles violate specialty policy.

Intended differentiators:

- common first-stage OR schedule plus scenario recourse;
- reusable tray inventory with dirty returns and reprocessing lead times;
- batch processing on three serial resource layers;
- case-cart delivery windows through limited sterile elevators;
- specialty assembly skills and robotic tray eligibility;
- implant quarantine and wet-pack-sensitive sterilizer risk;
- loaner tray arrival, credentialing, quantity, and check-in workload;
- limited emergency sterilization with large risk penalties.

A direct MIP is possible but bulky. Strong agents should build feasibility
first, then improve with decomposition, rolling horizon, local repair, or a
small exact model around selected cases and batches.
