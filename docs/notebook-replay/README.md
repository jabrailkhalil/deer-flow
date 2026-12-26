# Notebook Replay in DeerFlow

I opened the first notebook in DeerFlow and picked the second from disk. Replay read the saved outputs in the browser. The second file stayed local. Neither notebook needed special metadata.

## A wider plot, the same six values

I compared the [earlier version](https://github.com/plotly/plotlylab/blob/5afc3e2e7a5236125ed280fdcfcf36f1954b91c9/notebooks/2.%20Offline%20iplot%20and%20export.ipynb) and [later version](https://github.com/plotly/plotlylab/blob/9c42e9b26d8f263c1c56cc00b03c727d18596c54/notebooks/2.%20Offline%20iplot%20and%20export.ipynb) of Plotly Lab’s zoo example. The PNG grew from 713 to 1152 pixels wide. All six values in the saved Plotly data matched. Monkeys still led at both zoos, with 23 in San Francisco and 29 in Los Angeles.

![Replay showing the same three values for SF Zoo above the original PNGs at different widths](plotly.png)

[Plotly Lab license](LICENSE-plotly.txt)

## A result that crosses a threshold

I reran [Inria’s penguin regression](https://github.com/INRIA/scikit-learn-mooc/blob/3335e1195dc0f3782d4e084ae3de2fd4b627f716/notebooks/linear_regression_in_sklearn.ipynb) with the same code and increased the body masses in the second CSV by 10% as a control. The printed training error rose from 313.00 g to 344.30 g. I picked 330 g for this example. Replay compared the printed values in cell 14 without guessing numbers from the image.

![The first mean absolute error is within 330 grams and the second exceeds it](penguins.png)

Inria scikit-learn MOOC contributors, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Data from [Palmer Penguins](https://github.com/INRIA/scikit-learn-mooc/blob/3335e1195dc0f3782d4e084ae3de2fd4b627f716/datasets/penguins_regression.csv), Horst, Hill and Gorman (2020), CC0.

[Chromium run on my fork](https://github.com/jabrailkhalil/deer-flow/actions/runs/51921363869) · [Notebook runs](https://github.com/jabrailkhalil/deer-flow/actions/runs/51919436156)
