"""Position-specific FPL point forecasts using pre-gameweek features."""
import logging

import numpy as np
import pandas as pd
from django.db import transaction
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline

from common.models.fixture import Fixture
from common.models.season import Season
from fpl.properties.properties import get_properties
from players.models import Player, PlayerHistory, PlayerPrediction
from teams.models import TeamPreviousPosition
from utils.sql_utils import get_league_table_by_gameweek

logger = logging.getLogger(__name__)

STATS = [
    'minutes', 'starts', 'total_points', 'goals_scored', 'assists', 'clean_sheets',
    'goals_conceded', 'own_goals', 'penalties_saved', 'penalties_missed', 'saves',
    'yellow_cards', 'red_cards', 'bonus', 'bps', 'value', 'ict_index', 'influence',
    'creativity', 'threat', 'expected_goals', 'expected_assists',
    'expected_goal_involvements', 'expected_goals_conceded', 'recoveries',
    'tackles', 'defensive_contribution', 'clearances_blocks_interceptions',
    'selected', 'transfers_in', 'transfers_out', 'transfers_balance',
]
PER_90 = [
    'expected_goals', 'expected_assists', 'expected_goal_involvements',
    'expected_goals_conceded', 'saves', 'defensive_contribution',
]


def calc_stats(rows, window):
    """Return features indexed like rows, freezing form before each gameweek."""
    ordered = rows.sort_values(['element', 'round', 'kickoff_time'])
    stats = ordered[STATS].astype(float)
    stats['played_60'] = stats.minutes.ge(60).astype(float)
    rolling = stats.groupby(ordered.element).rolling(window, min_periods=1)
    form = rolling.mean().droplevel(0)
    # Use the same fixtures for numerator and minutes when a stat is missing.
    for field in PER_90:
        minutes = stats.minutes.where(stats[field].notna())
        denominator = minutes.groupby(ordered.element).rolling(
            window, min_periods=1
        ).mean().droplevel(0)
        form[field + '_per_90'] = 90 * form[field] / denominator.where(denominator > 0)

    prior = form.groupby(ordered.element).shift()
    # Both legs of a double gameweek must use the first leg's pre-match data.
    keys = ['element', 'round']
    first = ~ordered.duplicated(keys)
    snapshots = ordered.loc[first, keys].join(prior).set_index(keys)
    features = rows[keys].join(snapshots, on=keys).drop(columns=keys).add_prefix('recent_')
    kickoff = pd.to_datetime(rows.kickoff_time, utc=True)
    features['kickoff_hour'] = kickoff.dt.hour
    features['age'] = (kickoff - pd.to_datetime(rows.birth_date, utc=True)).dt.days / 365.25
    tenure = (kickoff - pd.to_datetime(rows.team_join_date, utc=True)).dt.days
    features['days_at_club'] = tenure.where(tenure >= 0)
    return features


def fixture_rows(players, week):
    fixtures = Fixture.objects.filter(event=week).values('team_h', 'team_a', 'kickoff_time')
    matches = []
    for fixture in fixtures:
        for home, team, opponent in [(1, 'team_h', 'team_a'), (0, 'team_a', 'team_h')]:
            matches.append(dict(team=fixture[team], opponent_team=fixture[opponent],
                                was_home=home, kickoff_time=fixture['kickoff_time'], round=week))
    if not matches:
        return pd.DataFrame()
    return players.merge(pd.DataFrame(matches), on='team')


def build_features(rows, season, window):
    features = calc_stats(rows, window)
    positions = dict(TeamPreviousPosition.objects.filter(
        season=season - 1).values_list('team', 'position'))
    features['team_last_position'] = rows.team.map(positions)
    features['opponent_last_position'] = rows.opponent_team.map(positions)
    features['round'] = rows['round']
    features['was_home'] = rows.was_home
    features['team_rank'] = features['opponent_rank'] = np.nan
    for week, group in rows.groupby('round'):
        if week > 1:
            ranks = {r['id']: r['rank'] for r in get_league_table_by_gameweek(int(week) - 1, None)}
            features.loc[group.index, 'team_rank'] = group.team.map(ranks)
            features.loc[group.index, 'opponent_rank'] = group.opponent_team.map(ranks)
    return features.astype(float)


def predict_points(rows, features, week):
    if week == 1:
        # No prior matches. Use the two-point appearance baseline for everyone.
        return rows.loc[rows['round'] == 1].assign(prediction=2.0)
    predictions = []
    for position in range(1, 5):
        group = rows[rows.element_type == position]
        train = group[(group['round'] < week) & group.total_points.notna()]
        target = group[group['round'] == week].copy()
        if train.empty or target.empty:
            continue
        model = make_pipeline(
            SimpleImputer(keep_empty_features=True),
            RandomForestRegressor(random_state=0, max_depth=8, n_estimators=1000, n_jobs=-1),
        )
        model.fit(features.loc[train.index], train.total_points)
        target['prediction'] = model.predict(features.loc[target.index])
        predictions.append(target)
    return pd.concat(predictions) if predictions else pd.DataFrame()


def forecast_records(this_gameweek, *, completed_only=False):
    """Forecast every player with a fixture, training only on earlier rounds."""
    week = this_gameweek.id
    properties = get_properties()
    history = PlayerHistory.objects.filter(round__lte=week, element__isnull=False)
    if completed_only:
        from common.models.event import Event
        history = history.filter(round__in=Event.objects.filter(finished=True).values("id"))
    fields = ['element', 'round', 'kickoff_time', 'opponent_team', 'was_home',
              'team_h_score', 'team_a_score', *STATS]
    rows = pd.DataFrame.from_records(history.values(*fields))
    if rows.empty and (this_gameweek.finished or week != 1):
        return
    if rows.empty:
        rows = pd.DataFrame(columns=fields)
    deadline = this_gameweek.deadline_time or rows.kickoff_time.max()
    season = deadline.year + int(deadline.month > 6)
    kickoff = pd.to_datetime(rows.kickoff_time, utc=True)
    rows = rows[kickoff.dt.year + (kickoff.dt.month > 6).astype(int) == season]
    players = pd.DataFrame.from_records(Player.objects.values(
        'id', 'element_type', 'team', 'birth_date', 'team_join_date', 'status'
    )).rename(columns={'id': 'element'})
    if players.empty:
        return
    rows = rows.merge(players, on='element')
    if not this_gameweek.finished:
        rows = pd.concat([rows[rows['round'] < week], fixture_rows(players, week)],
                         ignore_index=True)
    if rows.empty or not rows['round'].eq(week).any():
        return
    features = None if week == 1 else build_features(rows, season, properties.rolling_average)

    results = predict_points(rows, features, week)
    if results.empty:
        return
    # PlayerPrediction has one row per player/week. Keep the final fixture's
    # opponent and score for display, but sum points across all fixtures.
    results = results.sort_values('kickoff_time')
    totals = results.groupby('element')[['prediction', 'total_points']].sum(min_count=1)
    records = []
    for row in results.drop_duplicates('element', keep='last').itertuples():
        records.append(PlayerPrediction(
            element=row.element, player_id=row.element, season_id=season, gameweek_id=week,
            prediction=round(totals.at[row.element, 'prediction'], 2),
            total_points=(int(totals.at[row.element, 'total_points'])
                          if pd.notna(totals.at[row.element, 'total_points']) else None),
            opponent_id=row.opponent_team, was_home=int(row.was_home),
            team_h_score=None if pd.isna(row.team_h_score) else row.team_h_score,
            team_a_score=None if pd.isna(row.team_a_score) else row.team_a_score,
            finished=this_gameweek.finished,
        ))
    return records


def get_predictions(this_gameweek):
    records = forecast_records(this_gameweek)
    if not records:
        return
    week, season = this_gameweek.id, records[0].season_id
    with transaction.atomic():
        Season.objects.get_or_create(season=season)
        PlayerPrediction.objects.filter(season_id=season, gameweek_id=week).delete()
        PlayerPrediction.objects.bulk_create(records)
    logger.info("Saved %s predictions for gameweek %s", len(records), week)
    return len(records)
