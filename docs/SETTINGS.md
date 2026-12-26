# Settings

Written by `lineuplab trials`. Each setting of the model is changed by a factor of about two and the walk-forward test is run again on the tuning seasons, 2018-19 to 2022-23. [METHOD.md](METHOD.md) explains the settings.

The number is the gain over the settings in use, in thousandths of squared points per possession. For comparison: the whole model gains 3.40 over a forecast that knows only season level and score. Negative means that the settings in use are better.

| Trial | Gain |
| --- | ---: |
| Half-life of 365 days instead of 600 | +0.003 ± 0.011 |
| Half-life of 900 days | -0.014 ± 0.006 |
| Window of 1,000 days instead of 1,500 | -0.038 ± 0.014 |
| Window of 2,500 days | +0.002 ± 0.006 |
| Pull on offence 10,000 instead of 20,000 | -0.002 ± 0.007 |
| Pull on offence 40,000 | -0.010 ± 0.006 |
| Pull on defence 2,500 instead of 5,000 | -0.049 ± 0.014 |
| Pull on defence 10,000 | -0.023 ± 0.012 |
| Shrinkage of the box-score weights 100 instead of 1,000 | +0.000 ± 0.001 |
| Shrinkage of the box-score weights 10,000 | -0.006 ± 0.004 |
| Half of the padding in all rates | -0.006 ± 0.004 |
| Twice the padding | -0.001 ± 0.005 |
| New players adjusted for half as long | +0.006 ± 0.006 |
| New players adjusted for twice as long | -0.016 ± 0.007 |
