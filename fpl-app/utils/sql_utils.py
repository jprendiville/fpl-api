from datetime import date, datetime, time, timedelta, timezone

from django.db import connection


def get_league_table_by_gameweek(gameweek, event_date):
    """Rank completed fixtures through a gameweek or an inclusive UTC kickoff date."""
    cutoff, params = "", []
    if gameweek is not None:
        cutoff, params = "AND event <= %s", [gameweek]
    elif event_date is not None:
        if isinstance(event_date, str):
            event_date = date.fromisoformat(event_date)
        if event_date < date.max:
            tomorrow = datetime.combine(event_date + timedelta(days=1), time.min, timezone.utc)
            cutoff, params = "AND kickoff_time < %s", [tomorrow]
    sql = f"""
          WITH standings AS (
              SELECT
                  id,
                  name,
                  SUM(played)          AS played,
                  SUM(wins)            AS wins,
                  SUM(draws)           AS draws,
                  SUM(losses)          AS losses,
                  SUM(goals_for)       AS goals_for,
                  SUM(goals_against)   AS goals_against,
                  SUM(goal_difference) AS goal_difference,
                  SUM(points)          AS total_points
              FROM (
                       SELECT
                           pt.id,
                           pt.name,
                           CASE WHEN team_h = pt.id OR team_a = pt.id THEN 1 ELSE 0 END AS played,
                           CASE
                               WHEN team_h = pt.id AND team_h_score > team_a_score THEN 1
                               WHEN team_a = pt.id AND team_a_score > team_h_score THEN 1
                               ELSE 0
                               END AS wins,
                           CASE
                               WHEN (team_h = pt.id OR team_a = pt.id) AND team_h_score = team_a_score THEN 1
                               ELSE 0
                               END AS draws,
                           CASE
                               WHEN team_h = pt.id AND team_h_score < team_a_score THEN 1
                               WHEN team_a = pt.id AND team_a_score < team_h_score THEN 1
                               ELSE 0
                               END AS losses,
                           CASE WHEN team_h = pt.id THEN team_h_score ELSE team_a_score END AS goals_for,
                           CASE WHEN team_h = pt.id THEN team_a_score ELSE team_h_score END AS goals_against,
                           CASE
                               WHEN team_h = pt.id THEN team_h_score - team_a_score
                               WHEN team_a = pt.id THEN team_a_score - team_h_score
                               ELSE 0
                               END AS goal_difference,
                           CASE
                               WHEN team_h = pt.id AND team_h_score > team_a_score THEN 3
                               WHEN team_a = pt.id AND team_a_score > team_h_score THEN 3
                               WHEN (team_h = pt.id OR team_a = pt.id) AND team_h_score = team_a_score THEN 1
                               ELSE 0
                               END AS points
                       FROM teams_team pt
                                JOIN common_fixture ON (team_h = pt.id OR team_a = pt.id)
                       WHERE finished = TRUE AND team_h_score IS NOT NULL AND team_a_score IS NOT NULL
                       {cutoff}
                   ) AS results
              GROUP BY id, name
          )
          SELECT
              ROW_NUMBER() OVER (ORDER BY total_points DESC, goal_difference DESC,
                                         goals_for DESC, name, id) AS rank,
              id, name, played, wins, draws, losses, goals_for, goals_against, goal_difference, total_points
          FROM standings
          ORDER BY rank;
        """
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columns = [col[0] for col in cursor.description]
        return [
            dict(zip(columns, row))
            for row in cursor.fetchall()
        ]
