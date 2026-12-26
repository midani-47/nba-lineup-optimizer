# Results

Written by `lineuplab train`; the next training run replaces this file. What the words mean and how the tests work is explained in [METHOD.md](METHOD.md).

* Tuning seasons: 2018-19 to 2022-23. The settings of the model were chosen on these.
* Test seasons: 2023-24 to 2026-27, through 23/12/2026.
* Every forecast uses only games that were over before its period began.
* ± is one standard error. Net ratings are points per 100 possessions.

## Forecasting games

Margin of a game, knowing who was on court but not the score. The typical miss is the root mean squared error in points. The gain is what a model explains on single possessions beyond season level and score, in thousandths of squared points.

| Model | Correlation, tuning | test | Typical miss, tuning | test | Gain, test |
| --- | ---: | ---: | ---: | ---: | ---: |
| Home court only | 0.000 | 0.000 | 14.71 | 16.02 | 0.14 |
| Raw plus-minus of the five, averaged | 0.293 | 0.358 | 13.94 | 15.04 | 1.97 |
| Adjusted plus-minus alone | 0.368 | 0.424 | 13.55 | 14.46 | 3.20 |
| Box-score expectation alone | 0.363 | 0.431 | 13.55 | 14.45 | 3.48 |
| Expectation and plus-minus combined | 0.392 | 0.459 | 13.40 | 14.19 | 4.05 |
| Combined, with the effects of playing together | 0.395 | 0.464 | 13.37 | 14.15 | 4.13 |

The side with the better chance won 67.3% of 4,410 test games, the home team 54.5%. Brier score of the win chances: 0.2076.

| Promised to the home team | Won | Games |
| --- | ---: | ---: |
| 16% | 10% | 134 |
| 26% | 22% | 335 |
| 35% | 34% | 535 |
| 45% | 43% | 708 |
| 55% | 55% | 837 |
| 65% | 65% | 784 |
| 75% | 77% | 660 |
| 85% | 85% | 417 |

## Points delivered for every point promised

Slope of the outcome on the forecast; 1 is ideal. *Between* compares games and teams. *Inside* asks what happens when a team changes its five against its own usual level.

|  | Tuning | Test |
| --- | ---: | ---: |
| All differences | 0.975 ± 0.018 | 1.037 ± 0.021 |
| Between | 0.978 ± 0.025 | 1.058 ± 0.027 |
| Inside | 0.989 ± 0.027 | 1.013 ± 0.032 |

## Are the ranges honest?

Share of 1,083 cases that ended inside the range stated beforehand. A case is a regular five in one third of a season.

| Range | Ended inside |
| --- | ---: |
| 50% | 48.1% |
| 80% | 75.5% |
| 95% | 94.2% |

On average these fives did +0.99 ± 0.59 against their forecast.

## Choosing a five

At the start of every period each rule picks one of the regular fives of every team. Shown is the net rating of its pick in the games that followed.

| Rule | Since 2017-18 | Test seasons only |
| --- | ---: | ---: |
| Favourite of the model | +9.58 ± 0.62 | +9.51 ± 0.99 |
| Most used five | +7.98 ± 0.52 | +8.97 ± 0.93 |
| Any regular five | +7.30 ± 0.33 | +8.01 ± 0.58 |
| Best record so far | +6.86 ± 0.90 | +7.38 ± 1.56 |
| Lead of the model over the most used five | +1.60 ± 0.70 | +0.54 ± 1.12 |
| Lead of the model over the best record | +2.72 ± 1.12 | +2.13 ± 1.76 |

Number of choices: 490 in all seasons, 176 in the test seasons.

## What players do to each other

| Effect on the offence of a five | Tuning | Test | In use |
| --- | ---: | ---: | ---: |
| Points lost per squared 10 usage points away from 100 | +0.316 ± 0.101 | +0.251 ± 0.106 | +0.248 ± 0.069 |
| Points gained per usage point of the first option, up to 28 | +0.169 ± 0.042 | +0.223 ± 0.050 | +0.163 ± 0.030 |
| Share of the offence above +4 that is lost | +0.407 ± 0.078 | +0.388 ± 0.088 | +0.421 ± 0.051 |

The values in use come from all seasons, including 2017-18, which is in neither set. Season by season:

| Season | One ball | First option | Surplus |
| --- | ---: | ---: | ---: |
| 2017-18 | -0.05 ± 0.21 | -0.05 ± 0.08 | +0.49 ± 0.11 |
| 2018-19 | -0.06 ± 0.23 | +0.08 ± 0.09 | +0.49 ± 0.14 |
| 2019-20 | +0.42 ± 0.26 | +0.24 ± 0.10 | +0.82 ± 0.23 |
| 2020-21 | +0.23 ± 0.25 | +0.31 ± 0.09 | +0.00 ± 0.18 |
| 2021-22 | +0.23 ± 0.20 | +0.11 ± 0.09 | +0.53 ± 0.19 |
| 2022-23 | +0.67 ± 0.21 | +0.14 ± 0.09 | +0.37 ± 0.19 |
| 2023-24 | +0.29 ± 0.21 | +0.30 ± 0.10 | +0.37 ± 0.18 |
| 2024-25 | +0.39 ± 0.23 | +0.26 ± 0.10 | +0.41 ± 0.16 |
| 2025-26 | +0.07 ± 0.18 | +0.20 ± 0.09 | +0.40 ± 0.16 |
| 2026-27 | +0.32 ± 0.26 | +0.00 ± 0.16 | +0.23 ± 0.29 |

Traits of a five, tested next to these three effects: points per 100 for one standard deviation more. Positive is good for the five that has the trait.

| Trait | Tuning | Test |
| --- | ---: | ---: |
| Usage of the first option | +0.47 ± 0.12 | +0.63 ± 0.14 |
| Threes taken | -0.20 ± 0.11 | -0.06 ± 0.13 |
| Players who hardly shoot threes | +0.13 ± 0.11 | -0.15 ± 0.13 |
| Assists | -0.07 ± 0.12 | +0.11 ± 0.15 |
| Best passer | -0.03 ± 0.12 | +0.30 ± 0.14 |
| Offensive rebounds | +0.25 ± 0.11 | +0.26 ± 0.13 |
| Height in attack | +0.28 ± 0.11 | +0.08 ± 0.13 |
| Weakest attacker | -0.10 ± 0.12 | -0.15 ± 0.15 |
| Height in defence | +0.08 ± 0.11 | +0.27 ± 0.13 |
| Best shot blocker | -0.10 ± 0.11 | +0.37 ± 0.13 |
| Steals | -0.05 ± 0.11 | +0.20 ± 0.13 |
| Weakest defender | -0.26 ± 0.11 | -0.02 ± 0.13 |

Fives of an unusual build against their forecast, both ends together.

| Build | Share of play | Possessions | Net against the forecast |
| --- | ---: | ---: | ---: |
| Shorter than the lower limit | 0.98% | 23,161 | -3.2 ± 1.1 |
| Three or more pure centres | 0.01% | 120 | +14.7 ± 15.4 |
| No guard | 0.17% | 3,982 | -2.1 ± 2.7 |
| Four or more bigs | 0.00% | 29 | +30.3 ± 29.6 |
| Taller than the upper limit | 0.02% | 480 | +11.4 ± 7.7 |
| Tall, but still allowed (the last 6 inches) | 0.54% | 12,685 | +0.4 ± 1.5 |
| Three bigs, still allowed | 0.50% | 11,658 | +4.3 ± 1.6 |

Fives by the number of possessions they had played together before.

| Together before | Net against the forecast | Possessions |
| --- | ---: | ---: |
| never | -0.35 ± 0.20 | 1,459,376 |
| 1 to 49 | -0.19 ± 0.20 | 1,434,928 |
| 50 to 199 | +0.06 ± 0.25 | 904,871 |
| 200 to 599 | +0.69 ± 0.34 | 487,714 |
| 600 or more | +0.91 ± 0.37 | 421,365 |

2,500 times a regular five played on in the next period. Correlation with its next net rating: forecast of the model 0.260, its record 0.092. Correlation of its surprise with its next surprise: 0.009, 95% range -0.026 to 0.042.

## Leads and tired legs

| Lead in points | Side in front against its rating | Possessions |
| --- | ---: | ---: |
| 1 to 3 | +0.0 ± 0.3 | 581,643 |
| 4 to 6 | -1.5 ± 0.3 | 461,520 |
| 7 to 9 | -3.9 ± 0.4 | 349,502 |
| 10 to 12 | -5.2 ± 0.5 | 256,607 |
| 13 to 15 | -6.9 ± 0.6 | 185,568 |
| 16 to 18 | -7.6 ± 0.7 | 130,414 |
| 19 to 21 | -8.9 ± 0.8 | 90,498 |
| 22 to 24 | -10.7 ± 1.0 | 60,795 |
| 25 or more | -11.0 ± 0.7 | 108,116 |

| Points per 100 possessions | Tuning | Test | All |
| --- | ---: | ---: | ---: |
| Attack, for every point ahead | -0.247 ± 0.010 | -0.184 ± 0.012 | -0.228 ± 0.007 |
| Five, for every minute beyond its usual load | -0.09 ± 0.10 | -0.20 ± 0.13 | -0.10 ± 0.08 |

The ratings use -0.220 ± 0.014 per point of lead. In fourth quarters an extra minute goes with -0.30 ± 0.11.

## What one more event per 100 possessions is worth

Points per 100 in the expectation for a player, before any plus-minus evidence.

| Event | Offence | Defence |
| --- | ---: | ---: |
| Made three | +1.93 ± 0.19 | -0.10 ± 0.23 |
| Missed three | -0.51 ± 0.11 | -0.11 ± 0.14 |
| Made two | +0.76 ± 0.06 | -0.01 ± 0.07 |
| Missed two | -0.59 ± 0.05 | -0.25 ± 0.07 |
| Made free throw | +0.54 ± 0.04 | +0.13 ± 0.05 |
| Missed free throw | -0.66 ± 0.11 | -0.08 ± 0.14 |
| Assist | +0.39 ± 0.03 | +0.18 ± 0.04 |
| Turnover | -0.60 ± 0.09 | -0.50 ± 0.11 |
| Offensive rebound | +0.71 ± 0.06 | +0.01 ± 0.07 |
| Defensive rebound | -0.06 ± 0.03 | +0.13 ± 0.04 |
| Steal | +0.45 ± 0.10 | +1.53 ± 0.12 |
| Block | -0.21 ± 0.08 | +0.88 ± 0.10 |
| Foul | -0.10 ± 0.06 | +0.20 ± 0.07 |

Weights learned before and since 2021-22 differ by 1.45 (offence) and 1.81 (defence) in units where 1 is pure chance. Home court went from 2.42 to 2.23 points per 100, the effect of one point of lead from -0.262 to -0.219.

## Check of the data

Plus-minus of every player in every game, rebuilt from the possessions and compared with the official figure.

| Season | Games | Used | Possessions | Exactly equal | Within 2 points |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2015-16 | 1,316 | 1,314 | 251,856 | 98.2% | 99.9% |
| 2016-17 | 1,309 | 1,308 | 251,895 | 98.3% | 99.9% |
| 2017-18 | 1,312 | 1,290 | 250,016 | 97.0% | 98.9% |
| 2018-19 | 1,312 | 1,300 | 259,314 | 97.8% | 99.5% |
| 2019-20 | 1,143 | 1,141 | 228,302 | 98.4% | 99.9% |
| 2020-21 | 1,171 | 1,165 | 230,179 | 98.6% | 99.7% |
| 2021-22 | 1,323 | 1,317 | 257,516 | 98.4% | 99.7% |
| 2022-23 | 1,320 | 1,316 | 260,392 | 98.5% | 99.8% |
| 2023-24 | 1,319 | 1,319 | 258,524 | 98.7% | 99.9% |
| 2024-25 | 1,321 | 1,320 | 260,281 | 99.4% | 100.0% |
| 2025-26 | 1,322 | 1,321 | 261,659 | 99.5% | 100.0% |
| 2026-27 | 453 | 450 | 87,944 | 98.9% | 99.7% |
