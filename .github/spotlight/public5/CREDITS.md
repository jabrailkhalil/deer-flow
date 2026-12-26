# Stored charts without Replay metadata

Four projects supplied the original notebooks. The four files ending in `-source.ipynb`, `zoo-old.ipynb` and `zoo-new.ipynb` are intact downloads. [sources.json](sources.json) records each immutable commit, filename and SHA-256, including the license notices.

| Project | Notebook snapshot | Attribution and license |
| --- | --- | --- |
| Denosaurs Netsaur | [XOR visualizer](https://github.com/denosaurs/netsaur/blob/b0b6fb6fad1fb770b144460a31283478ed6ae029/examples/visualize.ipynb) | © 2024 Denosaurs, [MIT](LICENSE-xor.txt) |
| display.js | [Vega-Lite example](https://github.com/rgbkrk/display.js/blob/c698698a5b322731f9f48ab3b58fd2505df1d749/test-notebooks/vegalite.ipynb) | © 2023 Kyle Kelley, [BSD 3-Clause](LICENSE-vega.txt) |
| Plotly Lab | [Earlier Offline iplot](https://github.com/plotly/plotlylab/blob/5afc3e2e7a5236125ed280fdcfcf36f1954b91c9/notebooks/2.%20Offline%20iplot%20and%20export.ipynb), [later Offline iplot](https://github.com/plotly/plotlylab/blob/9c42e9b26d8f263c1c56cc00b03c727d18596c54/notebooks/2.%20Offline%20iplot%20and%20export.ipynb) | © 2016–2018 Plotly, Inc, [MIT](LICENSE-zoo.txt) |
| GTSAM | [Earlier Chebyshev2](https://github.com/borglab/gtsam/blob/0050254548453fc43d0270af6d9bcec9cd5468cf/gtsam/basis/doc/Chebyshev2.ipynb), [later Chebyshev2](https://github.com/borglab/gtsam/blob/5cc17cbcf9420416e00c8ba5df69cd7414467899/gtsam/basis/doc/Chebyshev2.ipynb) | © 2010 Georgia Tech Research Corporation, [BSD notice](LICENSE-gtsam.txt). See the [upstream license index](https://github.com/borglab/gtsam/blob/5cc17cbcf9420416e00c8ba5df69cd7414467899/LICENSE) for third-party components. |

## What can be inferred

For each series the control asks which sampled x values (or nominal categories for horizontal bars) attain the greatest plotted value. A tie includes every maximizer. This is a question about the saved arrays only. In particular a tiny change in the ranking of XOR probabilities does not imply a change in predicted labels, and a sampled maximum does not identify a continuous function's maximum. The authors of these notebooks did not choose or endorse the controls.

The GTSAM and Plotly Lab historical pairs each use two independently sourced files. In GTSAM the only difference is a Markdown link. Their stored code and results are identical, so this does not demonstrate separate kernel runs.

Plotly Lab gives a genuine change in saved outputs. Cell 6 contains a 713 × 450 PNG in the earlier revision and a 1152 × 450 PNG in the later one. Both embed exactly the same categories and bar heights, with monkeys first in each zoo. Generated series identifiers change and a Plotly export configuration appears. Cell 4's text representation also contains the changed series identifiers. Python changed from 3.6.7 to 3.7.2. The same source, chart and category totals do not establish which setting caused the difference in rendering.

The remaining pairs use controlled saved-output edits. No notebook code ran and no Replay records were added. In the Vega-Lite controls both sides omit the PNG fallback so that the test compares just the inline chart specification. The original source includes its PNG. The Netsaur baseline equals the original byte for byte. Repeat controls reserialize the original results. Font controls change the display configuration. Shift and flip controls change one plotted number. Axis controls deliberately change scale direction. Dynamic controls use a Plotly transform or replace inline Vega-Lite rows with an external URL using the reserved .invalid domain. Do not fetch it. For GTSAM the flip control changes one little-endian float64 ordinate in the 301-sample interpolant, and the invalid control removes one byte from the vector.

The [manifest](manifest.json) records the exact interventions and expected results. Each pair retains the same notebook code, kernel record and language metadata. The independent Python checks inspect the stored arrays and calculate the sets of maxima. They do not execute Python or TypeScript cells, import plotting libraries, or render active content.

## Reproduction

Run `python -B prepare.py --verify` to validate all distributed files offline against pinned sources and independently reconstruct the controls in memory. In an empty folder containing only `prepare.py` and `sources.json`, run `python -B prepare.py --fetch` with GitHub CLI to retrieve missing inputs and produce the same fixtures. No writes to GitHub are performed.

Keep the accompanying copyright and license notices with all originals and their derivatives.
