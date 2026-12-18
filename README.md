# ACC Reality Check

DS2002 Capstone, Fall 2026 - Team HMKD

Do ACC men's basketball teams' records match how good they actually are? We combine Bart Torvik's team ratings with ESPN's game data, load everything into one SQLite database (`acc.db`), answer six questions with SQL, and publish the results through a small API.

## Team

| Person | Part |
|---|---|
| Henna Panjshiri | Torvik CSV and the team name crosswalk |
| Kaavya Indrayan | ESPN pulls and box scores |
| Maya Yonathan | SQLite schema and queries |
| Dina Belete | API |

## Links

- **Presentation video**: https://www.youtube.com/watch?v=tuS4Y6hADAo 
- Live API: https://amranbeleteuva.pythonanywhere.com
- Interactive API docs: https://amranbeleteuva.pythonanywhere.com/docs

## Data sources and pull dates

| Source | URL | Pulled |
|---|---|---|
| Torvik team ratings (CSV) | https://barttorvik.com/2027_team_results.csv | Snapshots saved 2026-12-09, 2026-12-14, 2026-12-16 and 2026-12-17 |
| ESPN scoreboard and game summary (JSON) | https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball | 2026-12-17, covering games from 2026-11-01 through 2026-12-16 |

Torvik blocks Colab (403), so each snapshot was downloaded in a browser on the date in its file name. A snapshot is the file as it looked that day. ESPN stops at Dec 16 on purpose, because the Dec 17 Torvik file only counts games through Dec 16, which lets us check our game counts against Torvik's records.

## Repository contents

```
README.md
ACC_Reality_Check.ipynb   the full pipeline, queries, charts and answers (run once, outputs saved)
crosswalk.py              ESPN to Torvik team name matching (imported by the notebook)
acc.db                    the SQLite database built by the notebook
api/
  main.py                 the API
  requirements.txt        packages the API needs
raw/
  torvik_YYYY-MM-DD.csv   the four saved Torvik snapshots
processed/
  decision_log.csv        every decision that changed the data, with rows affected
```

`raw/scoreboard/` and `raw/summary/` (the ESPN JSON) are left out because they are large. The notebook pulls them again from ESPN and saves them there.

## How to run the notebook

1. Open `ACC_Reality_Check.ipynb` in Colab and upload `crosswalk.py` and the four `raw/torvik_YYYY-MM-DD.csv` files next to it. File names need dashes, for example `torvik_2026-12-09.csv`.
2. Choose Runtime, then Restart and run all. The first run makes about 260 ESPN requests (a couple of minutes) and saves each response to `raw/`. A rerun reads the saved copies.
3. The notebook builds `acc.db` from scratch, loads it twice to show the row counts do not change, answers Q1 to Q6, and draws charts 1 to 3. Chart 4 is drawn from the live API (section 6).

Python packages: `pandas`, `numpy`, `requests`, `matplotlib`. Everything else is the standard library.

## Database tables (`acc.db`)

| Table | One row per | Primary key |
|---|---|---|
| `teams` | team (ESPN id, name, conference, ACC flag) | `team_id` |
| `team_crosswalk` | ESPN team, with its matching Torvik name and how it matched | `espn_id` |
| `ratings` | team per Torvik snapshot (adjoe, adjde, barthag, sos, adjt, record) | `(snapshot_date, team)` |
| `games` | game, with the Eastern game date | `game_id` |
| `team_games` | team per game (score, margin, box score totals, possessions, efficiency) | `(game_id, team_id)` |
| `player_games` | player per game | `(game_id, team_id, player_id)` |

`team_games` and `player_games` have a foreign key to `games`. Every load uses `INSERT OR REPLACE`, and the notebook proves a second load leaves every table's row count unchanged.

## API routes

Base address: https://amranbeleteuva.pythonanywhere.com

| Route | Returns |
|---|---|
| `/teams` | Statistics for all 18 ACC teams |
| `/teams/{team}` | A team's summary and its last five games |
| `/games?date=YYYY-MM-DD` | Games and scores for a date |
| `/matchup?a=...&b=...` | Compares two teams and names the favorite |
| `/leaders?stat=...` | Ranks ACC players by a statistic |

Chart 4 in the notebook is drawn from the JSON that `/teams` returns.

## Questions answered

All answers, with their SQL and charts, are in section 4 of the notebook.

1. Record versus rating
2. Strength of the opponents so far
3. Close games and recent form
4. Pace and points per possession
5. Who carries each team
6. Does the rating predict the winner? Each game uses the latest Torvik snapshot taken strictly before the game date.

## Decision log

Section 5 of the notebook, also saved as `processed/decision_log.csv`, lists each decision that changed the data and the number of rows it affected.

## Reflection

### 1. The crosswalk. Which names failed to match, how did you fix them, and what would have happened to your answers if one ACC school had gone unmatched?

After the automatic pass, 10 ESPN names had no Torvik match: Adams State, American University, Long Island University, Loyola Maryland, Miami, Ole Miss, SE Louisiana, Texas A&M-Corpus Christi, UAlbany and UConn. Most differ only in wording, like UConn and Connecticut or Ole Miss and Mississippi. I fixed 9 by adding them to a manual list in crosswalk.py. The tenth, Adams State, is D2 and has no rating, so I kept it as unrated. Miami was concerning because it is an ACC school and Torvik calls it Miami FL. If it had gone unmatched, Miami would have dropped out of Q1 and Q4, been counted as an unrated opponent in Q2, and been skipped in Q6. Nothing would have errored, and the answers would have been wrong. That is why the crosswalk asserts that all 18 ACC schools matched.

### 2. A pipeline decision. Choose one decision, such as how you handled unrated opponents, how you estimated possessions, or how you assigned game dates. What else could you have done, and how might your results have changed?

I chose how we handled unrated opponents. Only 1 team, Adams State, has no Torvik rating, and it appears in 1 of 215 ACC team-games. I kept that game and used a LEFT JOIN, so the game counts but its missing rating is left out of the opponent average instead of being treated as 0. The notebook reports how many such games there are. The other options were worse. Deleting the game would have made our counts disagree with Torvik's records, which currently match for all 18 teams. Giving Adams State a very low rating would have invented a number nobody measured. I would rather leave one rating out and say so.

### 3. Trust. If your pipeline ran automatically every morning for the rest of the season, what would break first, and how would you find out?

The first thing I would expect to break is something from one of our outside data sources, especially if ESPN changed the structure of its API response or Torvik changed team names or columns. Since our pipeline depends on both sources matching the format we expect, even a small change could cause missing data or failed joins. I would catch this by keeping the validation checks we already use, such as checking that all 18 ACC teams match correctly, comparing game and player totals, checking for unexpected missing values, and making sure row counts stay reasonable. I would also have the pipeline clearly report any failed assertions or unusual changes so we would notice the problem before trusting the updated results.

### 4. Your numbers and Torvik's. Describe a place where your own calculation and Torvik's rating told different stories. Which did you believe, and why?

Louisville is the biggest gap. Our raw efficiency margin for Louisville is only 10.8 points per 100 possessions, but Torvik's adjusted margin is 23.6, a difference of nearly 13 points. The reason is schedule. Louisville's opponents had the highest average Barthag in the ACC (0.727), so its raw numbers are held down by strong opponents. Torvik adjusts for that, and ours doesn't. The reverse happened at Wake Forest and Syracuse. Their raw margins (22.5 and 21.9) are well above Torvik's (14.1 and 13.6), and they played two of the weakest schedules (Barthag 0.452 and 0.422).We believed Torvik's adjusted numbers, because a raw average treats a game against a top team and a game against a weak one as equal. Our raw numbers are still useful, since they show what actually happened on the court.

### 5. Teamwork. How did your team divide the work, and what would you change with another week?

We divided the work based on the different components of the data pipeline. I was responsible for pulling ESPN game data and box scores, while other team members handled the Torvik ratings and name crosswalk, SQLite database integration and SQL queries, and API development and deployment. We also collaborated on interpreting the results, creating visualizations, and preparing the final presentation.

With another week, we would focus on integrating our individual components earlier rather than working on them independently for most of the project. This would give us more time to troubleshoot data inconsistencies, standardize column names, validate our SQL outputs, and test the pipeline collectively. We would also prioritize automating data collection and saving more frequent ratings snapshots to improve the reliability of our analysis. Overall, the project taught us that effective teamwork in data science requires not only dividing responsibilities but also maintaining communication and ensuring that each component works seamlessly with the others.
