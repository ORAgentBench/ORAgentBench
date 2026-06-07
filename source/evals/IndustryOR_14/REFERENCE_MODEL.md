# Reference Mathematical Model

Designer-facing summary: maximize served protein over five service days with
integer serving, prep, and carryover quantities. Binary variables link positive
serving and prep quantities to ingredient-use and prep-use decisions. Additional
binaries open prep stations, trigger allergen cleanout buffers, activate
suppliers, and mark supplier receiving days.

Constraint families include daily tray weight, daily prep budget, variety,
protein dominance, ingredient availability, prep batch bounds, carryover
balance and Friday cleanout, station capacity and open-station limits,
allergen cleanout capacity buffers, weekly ingredient unit/day caps, seafood
and plant-protein day rules, supplier weekly order and delivery-day limits,
supplier receiving windows, and storage-zone dock capacities.
