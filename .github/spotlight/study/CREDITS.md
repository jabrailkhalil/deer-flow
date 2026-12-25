# Controlled plot comparisons

These are experimental derivatives. The authors of the original examples did not choose the interventions or decision thresholds.

* [Trapezoid Rule](https://github.com/ipython/ipython-in-depth/blob/b2f9442aa52118dec44ccb0ee749ea63ac578bba/examples/IPython%20Kernel/Trapezoid%20Rule.ipynb) by the Jupyter Development Team. Code BSD 3-Clause, examples and text CC BY 4.0. All ten cells remain.
* [Scatter histogram](https://github.com/rasbt/mlxtend/blob/1aee767ef57b84a8191511a08955c583b65de382/docs/sources/user_guide/plotting/scatter_hist.ipynb) by Sebastian Raschka and mlxtend contributors. The example uses Fisher's Iris measurements from mlxtend. BSD 3-Clause with a separate figure notice. The notice states CC BY 4.0 and links to [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Adapted Iris figures are shared under CC BY-SA 4.0. Only the final cell that prints an external API reference was omitted. All five analysis cells remain.

Original notices accompany these files. All outputs were replaced and metadata added. The analysis source text is unchanged. An external IPython startup hook changes the environment in specified runs and captures the actual plotted arrays and axis descriptors immediately before the inline display formatter renders the figure. Opening the notebook alone does not reproduce those interventions.

## What was measured

For Trapezoid, the decision tests whether the absolute relative error against SciPy quadrature is at most 1 percent. The approximate area is independently checked against the five upper vertices of the filled polygon. For Iris, the decision tests whether the Pearson correlation between the 150 plotted sepal length and width pairs is negative. These criteria concern one property of each example. They cannot establish that all conclusions from a chart are unchanged.

## Interventions fixed before execution

Each dataset has eight independent runs. The reference is base. The repeat run uses the same settings. The dpi and font runs set Matplotlib figure DPI to 150 and default font size to 14 points respectively in separate runs. The axis run reverses the main y-axis before rendering, including shared axes. The underlying data and decisions remain unchanged in these three interventions.

For Trapezoid, shift, flip and tiny add 0.03, 0.50 and 0.00000001 respectively to the first interior x coordinate, originally 2.75, after the sample array has been created. The hook recomputes all five sampled y coordinates with the original function before plotting. The analytic function and exact integration bounds stay fixed.

For Iris, shift and flip wrap the dataset loader in memory. They add 0.02 and 0.20 respectively times the centered sepal length to sepal width in centimetres. The tiny variant adds 0.00000001 cm to the first width only. These modified measurements are deliberate perturbations.

Two additional files per dataset are metadata-only derivatives. The rule copy of base changes only the threshold to 0.9 percent for Trapezoid or −0.15 for Iris. The untagged copy of dpi removes replay_v1. Neither involved another kernel. The independent expected.json manifest lists the predicted outcomes.

## Limits

The numeric data digest includes all line coordinates, filled polygon vertices and path codes, scatter offsets and histogram rectangles present in these examples. The axis digest covers scales, inversion, fixed limits, visibility, labels, titles, legend strings and annotation strings and positions. Automatic limits and ticks vary with data or style and are excluded. Both use SHA-256 over Python JSON with sorted keys, compact separators, ASCII escapes and no non-finite numbers. The PNG digest covers decoded bytes. The captured arrays and axis fields are provided in separate JSON files for independent checks. The digests bind this evidence to the output but do not authenticate its origin. This protocol is specific to the two reviewed examples.
