"""ACC Reality Check API. Reads only acc.db, which must sit next to this file."""
import os
import sqlite3
from contextlib import closing
from datetime import date
from statistics import median

from fastapi import FastAPI, HTTPException, Query

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "acc.db")
app = FastAPI(title="ACC Reality Check")


def query(sql, params=()):
    # mode=ro: a missing database raises an error instead of creating an empty one
    with closing(sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(sql, params)]


LATEST = "(SELECT MAX(snapshot_date) FROM ratings)"


def find_team(name):
    """Accept the ESPN or Torvik spelling, in any capitalization."""
    rows = query(
        "SELECT espn_id, espn_name, torvik_name, is_acc FROM team_crosswalk "
        "WHERE lower(espn_name) = lower(?) OR lower(torvik_name) = lower(?)",
        (name, name),
    )
    if not rows:
        raise HTTPException(404, f"no team named {name}")
    return rows[0]


def rating(team):
    rows = query(
        "SELECT snapshot_date, barthag, adjoe - adjde AS efficiency_margin "
        f"FROM ratings WHERE team = ? AND snapshot_date = {LATEST}",
        (team["torvik_name"],),
    )
    if not rows:
        raise HTTPException(404, f"no rating for {team['espn_name']}")
    return {"team": team["espn_name"], **rows[0]}


def summaries():
    rows = query(f"""
        SELECT c.espn_name AS team,
               COUNT(tg.game_id) AS games,
               COALESCE(SUM(tg.win), 0) AS wins,
               COUNT(tg.game_id) - COALESCE(SUM(tg.win), 0) AS losses,
               me.adjoe - me.adjde AS efficiency_margin,
               AVG(opp.barthag) AS avg_opponent_barthag
        FROM team_crosswalk c
        LEFT JOIN ratings me
               ON me.team = c.torvik_name AND me.snapshot_date = {LATEST}
        LEFT JOIN team_games tg ON tg.team_id = c.espn_id
        LEFT JOIN team_crosswalk oc ON oc.espn_id = tg.opponent_id
        LEFT JOIN ratings opp
               ON opp.team = oc.torvik_name AND opp.snapshot_date = {LATEST}
        WHERE c.is_acc = 1
        GROUP BY c.espn_id
        ORDER BY efficiency_margin DESC
    """)
    # Label: compare each schedule with the middle ACC schedule
    strengths = [r["avg_opponent_barthag"] for r in rows
                 if r["avg_opponent_barthag"] is not None]
    middle = median(strengths) if strengths else 0
    for r in rows:
        if not r["games"] or r["avg_opponent_barthag"] is None:
            r["label"] = "not enough data"
            continue
        winning = r["wins"] / r["games"] >= 0.75
        tough = r["avg_opponent_barthag"] >= middle
        r["label"] = {
            (True, True): "strong record, tough schedule",
            (True, False): "strong record, weaker schedule",
            (False, True): "tested by a tough schedule",
            (False, False): "mixed record, weaker schedule",
        }[(winning, tough)]
    return rows


@app.get("/teams")
def teams():
    return summaries()


@app.get("/teams/{team}")
def one_team(team: str):
    found = find_team(team)
    if not found["is_acc"]:
        raise HTTPException(404, f"{team} is not an ACC team")
    summary = next(r for r in summaries() if r["team"] == found["espn_name"])
    summary["last_five"] = query(
        "SELECT eastern_date, opponent, margin FROM team_games "
        "WHERE team_id = ? ORDER BY eastern_date DESC, game_id DESC LIMIT 5",
        (found["espn_id"],),
    )
    return summary


@app.get("/games")
def games(day: str = Query(None, alias="date")):
    try:
        date.fromisoformat(day)
    except (TypeError, ValueError):
        raise HTTPException(400, "use /games?date=YYYY-MM-DD")
    return query(
        "SELECT game_id, eastern_date, home, home_score, away, away_score, "
        "neutral_site FROM games WHERE eastern_date = ? ORDER BY game_id",
        (day,),
    )


@app.get("/matchup")
def matchup(a: str, b: str):
    first, second = rating(find_team(a)), rating(find_team(b))
    favorite = None
    if first["barthag"] != second["barthag"]:
        favorite = max(first, second, key=lambda t: t["barthag"])["team"]
    return {
        "a": first,
        "b": second,
        "favorite": favorite,
        "efficiency_margin_gap": abs(
            first["efficiency_margin"] - second["efficiency_margin"]),
    }


# Allowed stat names mapped to column names
STATS = {"points": "points", "rebounds": "reb", "assists": "ast",
         "steals": "stl", "blocks": "blk"}


@app.get("/leaders")
def leaders(stat: str = "points"):
    if stat not in STATS:
        raise HTTPException(400, f"stat must be one of: {', '.join(STATS)}")
    column = STATS[stat]  # safe: comes from the list above, not from the user
    return query(f"""
        SELECT player_name, team, COUNT(*) AS games,
               ROUND(AVG({column}), 1) AS per_game
        FROM player_games
        WHERE is_acc = 1
        GROUP BY player_id, team_id
        ORDER BY AVG({column}) DESC, player_name
        LIMIT ?
    """, (25,))
