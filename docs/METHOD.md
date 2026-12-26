# How it works

Where the numbers of the app come from, how they were tested, and where they can be wrong. Current figures are in [RESULTS.md](RESULTS.md) and the comparison of model settings in [SETTINGS.md](SETTINGS.md). The program writes both, so they always belong to the ratings in use.

Four words come up all the time:

* A **five** is the five players that a team has on court.
* A **possession** is one attack of one team. It ends with a shot, free throws or a turnover.
* **Net rating** is points scored minus points allowed, per 100 possessions at each end.
* **Usage** is the share of the team's possessions that a player ends with a shot, free throws or a turnover while on court. The average is 20.

## 1. The question

How much better than an average five is a given five, and how should 48 minutes be split so that the final margin is as large as possible?

The record of a five cannot answer this. Points come in lumps of 0, 2 and 3, so a five that has played 200 possessions at each end carries a standard error of about 12 points per 100 from luck alone. That is about what separates the best team of the league from an average one. Players, on the other hand, appear in hundreds of different fives. So the model rates players, learns how players add up, and rates any five from that, including fives that have never played together.

## 2. The data

Play-by-play, the ten players on court at every event, box scores, rosters, schedules and injury reports come from the open releases of [SportsDataverse](https://github.com/sportsdataverse/sportsdataverse-data/releases). They cover every regular season, play-in, cup and playoff game since 2015-16: 2.9 million possessions.

Three rules turn events into "who was on court, and what happened":

1. A possession belongs to the ten players of its deciding event: the last shot, turnover or shooting foul. Taking the ten who started it would be wrong in about one possession out of twelve, because teams substitute at dead balls.
2. Free throws belong to the ten players on court when the foul was called, not to those who came in before the shots.
3. Technical free throws belong to nobody. They count for the score but not for any five.

As a check, the plus-minus of every player in every game is rebuilt from these possessions and compared with the official figure. It is exactly equal in 97% to 99.5% of cases, depending on the season. A game is left out when more than 6 points cannot be placed on a possession, or when more than a quarter of its players miss their official figure by more than 2.

The dots in the app are shots from the same events: the last 400 of every player, each where it was taken, without smoothing. Heaves from beyond half court are not drawn. Attempts, makes and threes are compared with the official box score at every update. In December 2026 they agreed in all 122,637 player games of the last five seasons; nine of the 5,735 games have no box score in the source. The dots are only there to look at. The ratings do not use the places.

## 3. The rating of a player

### 3.1 One equation

```
points on a possession = season average + home court + effect of the score
                         + offence of the five attackers - defence of the five defenders + luck
```

Every player has two numbers, one for each end. All of them are estimated together from the last 1,500 days, and a possession counts half as much after 600 days. Because the equation contains all ten players, a rating is corrected for teammates and opponents. This idea is known as adjusted plus-minus (Rosenbaum 2004).

It has a well-known weakness. Teammates share the court so often that their effects blur, and the estimates jump around. Pulling all ratings towards the average helps a lot (Sill 2010). This model goes one step further and pulls every rating towards what the box score suggests for that player.

### 3.2 The starting point: what the box score suggests

There are twenty inputs per player:

* per 100 possessions: threes tried and made, twos tried and made, free throws tried and made, assists, turnovers, offensive rebounds, defensive rebounds, steals, blocks and fouls;
* minutes per game and share of games started;
* age (as a curve), height, and for new players a term for the draft position and one for being new. The last two fade over a player's first few thousand possessions.

Rates are weighted like the possessions, with a half-life of 600 days. Thin samples are pulled to the league average by adding 300 average possessions, and 200 threes, 100 twos and 40 free throws for the shooting percentages.

What an input is worth is learned **from later games only**. Each season is cut into three periods. What was known on the day before a period is matched with the points scored in that period. Learning on the same games would count a lucky streak twice, once in the box score and once in the plus-minus. In an early version of the model this change alone raised the gain in the tuning seasons from 2.49 to 2.60 (the unit is explained in section 5.3).

One more detail matters for honest uncertainty. A player who is better than the box score says is so on every possession of the season, so these possessions are not independent evidence. The weights are therefore estimated with a deviation for every player and season, which is integrated out.

### 3.3 The evidence: the scoreboard

The ratings minimise

```
sum over possessions of (points - forecast)^2
    + 20,000 * sum over players of (offence - expected offence)^2
    +  5,000 * sum over players of (defence - expected defence)^2
```

In words: on offence the box score counts as much as 20,000 possessions of plus-minus, on defence as much as 5,000. The box score describes scoring well and defending poorly, so on defence the scoreboard gets its way sooner.

This is a Bayesian regression with a normal prior. Its result is a probability distribution over all ratings at once, including how the errors of teammates hang together: if two players always play together and one is rated too high, the other is probably rated too low. This matters for the uncertainty of a five. The uncertainty of the box-score weights is part of it.

Zero is the average five on court in the running season.

### 3.4 Leads melt

The side in front plays below its rating, by about 0.22 points per 100 at each end for every point it is ahead. The data cannot say whether it eases off or the other side fights harder. The random walk of Gabel and Redner (2012) contains the same effect: the side in front scores a little more slowly.

It matters twice. First, good teams lead more often. Without this term their players look worse than they are. With it, a rating describes play at a level score. The effect is capped at a lead of 25 points.

Second, an advantage does not simply add up. Let `net` be the net rating of one side against the other, `b` the effect of one point of lead (about -0.22) and `m` the margin after `k` possessions at each end. Then

```
dm/dk = (net + 2 * b * m) / 100

final margin = net * N / 100 * kept      kept = (1 - exp(-x)) / x      x = -2 * b * N / 100
```

With the 97 possessions of a game about 81% of the simple sum is kept.

There is a trap in measuring this. It is tempting to add up all possessions of the same ten players and to compare their points with their average lead. But the average lead contains the points they have just scored, so a five on a hot streak seems to score because it leads. The effect then comes out far too weak, or even with the wrong sign. So the model works with exact sums over single possessions, each with the score at its beginning.

The effect also shows up without any regression. If all possessions were independent, luck alone would spread the final margins by 16.6 points. With leads that melt at this rate a simulation gives 13.7. The real margins spread around their forecasts by 14.2, and some of that has to be errors in the ratings.

### 3.5 Home court

Home court is estimated together with the box-score weights. It has become weaker over the years, and so has the melting of leads. For these two, recent seasons count more, with the usual half-life of 600 days. For the box-score weights all seasons count equally.

## 4. A five is more than five players

On defence the ratings of five players add up. On offence they do not quite, and three corrections make up the difference:

```
net = O + D - 0.25 * (q(U) - average)          one ball
            + 0.16 * (min(T, 28) - average)    first option
            - 0.42 * (max(O - 4, 0) - average) stars overlap

O, D   offence and defence of the five, added up
U      usage of the five, added up;  q(U) = ((U - 100) / 10)^2
T      usage of the most used player
```

* **One ball.** If the usual shares of five players add up to 100%, all of them can play their usual game. Five scorers who are used to 120% together have to give something up, and five helpers with 80% have to do things they are not good at. Skinner (2010) describes why more shots for a player usually mean worse shots.
* **First option.** Somebody has to create the shots. A five gains with the usage of its most used player, up to 28%.
* **Stars overlap.** Up to a combined offence of +4 the ratings add up. Beyond that about 40% of every further point is lost.

Every term is shifted so that it is zero for the average five. Beyond the usage of real fives (75% to 130%) the first curve goes on as a straight line, and the app marks such fives.

**How they were found.** The first and the third showed up when the misses of the simple sum were sorted by usage and by offence. The first option came out of a scan of 25 traits at both ends of the court. The strongest signal in the tuning seasons was how unequally the usage is spread within a five (4.2 standard errors), and it held in the test seasons (3.5). A closer look at the tuning seasons showed that the most used player is what matters, and that 28% is enough. All seasons were visible during these searches. So the test seasons confirm size and direction, but they are not untouched evidence for the form of these curves.

**Do they hold every year?** A single season measures them only roughly. The season 2017-18, which belongs to neither set, shows the overlap of stars but nothing of the other two. Over all ten seasons each of the three effects varies no more than chance explains. [RESULTS.md](RESULTS.md) lists every season.

**What did not make it.** Shooting, passing, height, rim protection, the weakest defender and other traits were tested next to the three corrections, and [RESULTS.md](RESULTS.md) lists them. They matter through the players who bring them, but the mix adds next to nothing. The closest call is offensive rebounding, with about two standard errors in both halves. Among this many tests a signal of that size turns up by chance somewhere, so it is not in the model.

**Chemistry.** Does a five that beat its forecast do so again in the next period? The correlation is close to zero and [RESULTS.md](RESULTS.md) gives the range. So no five has a bonus of its own. A recent method for line-up ratings gives every line-up its own deviation from the sum of its players and is compared with raw line-up ratings (Petridis and Pelechrinis 2026). In the present data such deviations do not last.

There is one hint of something else: fives with 600 or more possessions together did about one point better than forecast, fives that had never played together a little worse. This may be familiarity, or coaches keeping what works. It is shown in the app but not part of the ratings. If it is familiarity, a comparison between a five that has never played together and one that has all season flatters the new one by about one point.

## 5. The tests

### 5.1 Walking forward

The test repeats what a forecaster would have done. Each season since 2017-18 is cut into three periods: until 15 December, until 15 February, and the rest including the playoffs (other dates in 2019-20 and 2020-21). Before every period the box-score weights, the ratings and the three corrections are learned again from scratch, from earlier games only. Then the period is forecast, given who was on court.

The seasons 2018-19 to 2022-23 are **tuning seasons**. Half-life, pull strengths and similar settings were compared there. The seasons since 2023-24 are **test seasons** and played no part in that. The only exceptions are the forms of the curves for the score and for the three corrections, as explained above. Their strength is learned at every step from earlier games, their form is not an independent finding.

[SETTINGS.md](SETTINGS.md) shows what happens when each setting is changed by a factor of about two or more. None of the changes helps by more than chance.

### 5.2 A trap: lucky fives play more

A five that starts well stays on court, and a five that starts badly does not. A filter such as "fives with at least 100 possessions in the test period" therefore selects lucky fives, and makes every honest model look too timid. In these tests a five is only ever chosen by what was known *before* the games on which it is judged, or not chosen at all, so that every possession counts.

### 5.3 What is measured

* **Margins.** Forecast and real margin of every test game, knowing who was on court but not the score. This is a test of the ratings and not a betting model, because before a game nobody knows who will play how long.
* **Gain.** How much of the squared error on single possessions a model explains beyond season level and score, in thousandths of squared points. The numbers look small because one possession is almost pure luck.
* **Points delivered per point promised.** The slope of outcome on forecast. For an optimiser one version matters most: when a team changes its five against its own usual level, does the change deliver what the ratings promise?
* **Ranges.** How often the net rating of a regular five ended inside the 50%, 80% and 95% range that was stated beforehand. Regular means at least 50 possessions at each end in earlier periods of the season.
* **Choices.** At the start of every period different rules pick one of the regular fives of a team: the model, the coach's most used five, the best record so far. Then their picks are followed through the next games.
* **Win chances.** How often a team won when the model gave it 20%, 50% or 80%.

Standard errors of slopes and effects treat games, not possessions, as independent. Those of simple group averages count the luck on every possession.

## 6. Finding the best

### 6.1 Best five of a team

A roster of 18 has 8,568 possible fives, one of 20 has 15,504. All are rated.

### 6.2 Best five of the league

More than 500 players make hundreds of billions of fives, so the search uses a proof. Without the three corrections the best five would simply be the five highest scores. Two of the corrections are concave, and a concave curve lies below each of its tangents. The third can be at most what the most used player of the pool would bring. With tangents and that maximum in their place every player gets a fixed score, and the sum of five scores can never be below the true rating. The search goes through the players in order of that score. As soon as the best remaining players could not beat what has been found, everything after them is skipped. The answer is exact, although only about a thousand fives have to be rated.

### 6.3 Best 48 minutes

A rotation is a linear programme. The unknowns are the minutes of every possible five. The goal is the largest expected margin. The conditions are 48 minutes in total and a range of minutes for every player.

Without such ranges the answer would be five players for 48 minutes. The model cannot support that, because it was only tested on line-ups that coaches chose. So every player stays within what coaches do when it matters most: given the usual minutes of a player, the range runs from the 10th to the 90th percentile of the average playoff minutes of 2,398 playoff runs since 2016. Injured players have no lower limit. When injuries leave no solution, the ranges are widened in steps of 2 minutes, and the app says so.

The exact solution often contains fives that play only for a moment. The app leaves out those with less than a minute and a half and solves the programme again. Where a full game could not be covered that way, all limits stretch by as little as necessary, at most by half a minute. The app shows the rating before and after.

The programme also tells what one more minute of each player would be worth.

The order of the fives in the timeline is a different matter. The most used five starts and the best one finishes, because leads melt and points scored late are worth a little more. In between, few substitutions are weighed against regular breaks, by simulated annealing. The yardstick is the playoffs again: 26,805 times a player with 32 minutes or more in the game came on, and stayed for 8.2 minutes in the median. Nine in ten of these spells ended within 12.0 minutes, a full quarter. Half-time counts as a break. The result is a sensible suggestion, not an optimum.

### 6.4 Which fives are allowed

A model that learned from real fives should not be asked about five centres. By default a suggested five has

* at least one guard,
* at most three bigs (players who play centre, at least at times), of whom at most two play nothing else,
* a total height of 382 to 410 inches, which is 6 feet 4 to 6 feet 10 on average.

About 99% of real play this season is inside these limits. Shorter fives did about three points per 100 worse than forecast. Of the other kinds there are too few to learn from. The rule can be switched off for a single five.

### 6.5 From net rating to a chance of winning

```
chance = Phi((net + home court) * possessions / 100 * kept / 14.2)
```

`Phi` is the normal distribution function and 14.2 the spread of real margins around the forecasts in the test seasons.

### 6.6 How sure is it?

The range of a five combines the uncertainty of all ratings involved, with their correlations, and that of the three corrections. In a comparison of two fives the shared players cancel out, and so does their uncertainty. That is why the app can be sure that one five is better than another and still be vague about how good both are. The chance that a five is truly the best of its team comes from 2,000 random draws of all ratings.

## 7. Tried and left out

| Idea | Finding |
| --- | --- |
| Replace made and missed shots by their expected points, to remove shooting luck | No better: gain 2.46 against 2.47 in an early version, tuning seasons |
| Leave out minutes in which the game was decided | -0.015 ± 0.010 |
| An extra term for the last minutes of close and decided games | +0.001 |
| Team effects on top of the players | No better: 2.47 against 2.49 in an early version |
| Different box-score weights for tall and small players | No better: 2.48 against 2.49 in an early version |
| Recent seasons count more for the box-score weights | 0.000 ± 0.004 with a half-life of 900 days |
| A player who beats the box score on offence probably does so on defence | +0.035 ± 0.027, too uncertain for one more setting |
| A second option next to the first | No sign that it helps: 1.8 standard errors, and towards worse |
| A curve for the assists of a five, like the one for usage | Clear in the seasons to 2020-21 (3.2 standard errors), not in the three after (1.3) |
| Tired legs | -0.10 ± 0.08 points per 100 for every minute beyond the usual load. The app states what a plan would cost, but does not subtract it |

The numbers are changes of the gain in the tuning seasons unless stated otherwise. They were measured once, in December 2026.

## 8. Where to be careful

* **The ranges are slightly too narrow.** About 48%, 76% and 94% of regular fives ended inside their 50%, 80% and 95% ranges.
* **The form of four curves was chosen with all seasons in view.** See section 4.
* **Basketball changes.** Box-score weights learned before and since 2021-22 differ by more than chance explains, above all on defence.
* **Match-ups are not modelled.** A five is rated against average opponents, not against one particular team.
* **Reasons are unknown.** Coaches decide who plays with whom. The model corrects for teammates, opponents, home court and score, but not for reasons that the data do not show, such as foul trouble, illness, travel or a game plan.
* **New players stay close to what is typical for their type**, with wide ranges.
* **Steals are more than steals.** The box-score weights are good for forecasting, but they are not causes. A steal is worth so much because it marks defenders who also do a lot that nobody counts.
* **Positions and heights** come from the rosters. Gaps are filled with the usual height of the position.

## 9. Sources

* Data: SportsDataverse (sportsdataverse.org), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [releases](https://github.com/sportsdataverse/sportsdataverse-data/releases) and [terms of use](https://github.com/sportsdataverse/sportsdataverse-data/blob/main/DATA-USE.md). The program stores address, time and checksum of every file it downloads in `data/sources.json`.
* D. T. Rosenbaum (2004). [Measuring How NBA Players Help Their Teams Win](https://www.82games.com/comm30.htm). 82games.com.
* J. Sill (2010). [Improved NBA Adjusted +/- Using Regularization and Out-of-Sample Testing](https://www.sloansportsconference.com/research-papers/improved-nba-adjusted-using-regularization-and-out-of-sample-testing). MIT Sloan Sports Analytics Conference.
* B. Skinner (2010). [The Price of Anarchy in Basketball](https://doi.org/10.2202/1559-0410.1217). Journal of Quantitative Analysis in Sports 6(1).
* A. Gabel and S. Redner (2012). [Random Walk Picture of Basketball Scoring](https://doi.org/10.1515/1559-0410.1416). Journal of Quantitative Analysis in Sports 8(1).
* C. Petridis and K. Pelechrinis (2026). [Lineup Regularized Adjusted Plus-Minus (L-RAPM): Basketball Lineup Ratings with Informed Priors](https://arxiv.org/abs/2601.15000). arXiv 2601.15000.
