# Reference Model

The reference model is an integer program over service-day and ingredient
indices.

- Integer service variables count 100 gram units of each ingredient on each day.
- Binary use variables indicate whether an ingredient appears on a day.
- The objective maximizes total protein grams.
- Ingredient parameters are assembled from public catalog, nutrition, cost,
  limit, and preparation-station tables.
- Daily constraints enforce budget caps, total service-unit bands, ingredient
  batch links, day overrides, station capacities, vegetable and protein variety,
  green and warm-color vegetables, and a maximum single-protein share.
- Weekly constraints enforce total budget, ingredient unit caps, ingredient
  appearance-day caps, seafood service days, and plant-protein service days.

The model uses only public data from `source/agent_envs/IndustryOR_14_medium/data`.
