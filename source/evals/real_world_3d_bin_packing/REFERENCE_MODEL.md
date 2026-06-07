# Reference Model: Real-World 3D Bin Packing

This reference formulation is a mixed-integer linear model for the public
`3dBPP_11` instance.

## Sets

- \(I\): expanded physical cases from `data/cases.csv`.
- \(B\): available bins.
- \(O_i\): six axis-aligned orientations for case \(i\).
- \(P\): unordered pairs of cases.
- \(R\): q=6 above/below item-category pairs.
- \(A^+\): positive-affinity item-category pairs.
- \(A^-\): incompatible item-category pairs.

## Variables

- \(a_{ib}\in\{0,1\}\): case \(i\) is assigned to bin \(b\).
- \(u_b\in\{0,1\}\): bin \(b\) is used.
- \(r_{io}\in\{0,1\}\): case \(i\) uses orientation \(o\).
- \(x_i,y_i,z_i\ge 0\): local lower-left-back coordinates in the assigned bin.
- \(d^x_i,d^y_i,d^z_i\): effective dimensions induced by orientation.
- \(s_{ikbq}\in\{0,1\}\): separation relation \(q\) holds for pair
  \((i,k)\) in bin \(b\).
- \(H_b\ge 0\): packed height of bin \(b\).
- Auxiliary linearization variables for the mass-moment load-balance objective.

## Constraints

- Each case is assigned to exactly one bin.
- Each case selects exactly one orientation.
- Boundary constraints keep every oriented cuboid inside a bin.
- Pairwise non-overlap requires at least one of six separation relations for
  every pair assigned to the same bin.
- Bin-use and symmetry constraints activate bins and prefer lower-index bins.
- Weight capacity limits total case weight in each bin.
- Positive-affinity pairs force all cases of the listed item categories into a
  single shared bin.
- Incompatibility pairs prevent the listed item categories from sharing any bin.
- q=6 rules force the first listed category to be above the second listed
  category whenever the two physical cases share a bin.

## Objective

The model minimizes used bins first with a large coefficient, then compactness
through total bin height and average case top height. A small mass-moment term
encourages load balance near the published center-of-mass target.

The hidden evaluator computes the exact reported score from a submitted
coordinate solution.
