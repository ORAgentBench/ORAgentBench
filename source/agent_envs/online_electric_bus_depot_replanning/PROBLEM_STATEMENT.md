# Problem Statement

The depot must decide which visible trips to operate, which bus operates each trip, and when each bus charges at the depot. The schedule is revised online as new trips, charger faults, and grid limits are revealed.

The public data contains buses, chargers, bus-charger compatibility, fixed passenger trips, travel times between terminals, time-varying grid limits, charger outages, and reserve requirements. Trip times are fixed by the published service plan. Charging can only happen at the depot.

Hard operating rules:

- Every visible trip needs exactly one `trip` row.
- Critical trips must be operated. Non-critical trips may be canceled but incur a penalty.
- A bus may operate a trip only if its class and low-floor capability satisfy the trip.
- Each bus follows one chronological chain of trips and depot charging sessions. Include enough deadhead time between terminal locations and the depot.
- Battery state must never exceed the bus maximum or fall below its minimum. The bus must have at least the trip-specific start reserve before departure.
- A charger serves only one bus at a time, with its setup buffer between sessions. A bus can use only compatible chargers.
- Charging is forbidden during listed charger outages.
- Time-varying feeder and site caps limit simultaneous depot charging power.
- Event packets may add charger-session safety limits. These cap new charging starts and the number of fast chargers that can be active in a feeder or across the depot during the listed incident window.
- Event packets may add bus-level derating notices. A derated bus has a lower charging rate and may consume more energy on trips that overlap the notice.
- Reserve checkpoints require enough idle buses at the depot above the listed SOC threshold.
- Later replanning steps freeze near-term trip commitments and already-started charging sessions from the previous accepted plan.

The objective is to minimize total operating cost: service cancellation penalties, electricity purchases, carbon cost, battery-stress cost from high-power charging, and change penalties for modifying non-frozen previous commitments.

Data values are deliberately non-round because they represent telemetry and operating estimates rather than a cleaned classroom instance.
