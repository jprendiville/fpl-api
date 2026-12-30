from django.db.models import Q

from players.models import Event, Fixture
from teams.api.v1.classes.opponent import Opponent


def get_last_completed_gameweek():
    """ Returned argument is last completed gameweek """
    return Event.objects.filter(finished=True).order_by('-id').first()

def get_last_gameweek():
    """ Returned argument is last gameweek """
    return Event.objects.filter(Q(is_current=True) | Q(is_next=True)).first()

def get_current_gameweek():
    """ Returned argument is current gameweek, or next if beginning of the season """
    current_gameweek_query = Event.objects.filter(
        (Q(is_current=True) & Q(finished=False)) | Q(is_next=True)
    )

    current_gameweek = current_gameweek_query.first()
    return current_gameweek if current_gameweek else get_last_completed_gameweek()

def get_active_gameweek():
    """ Return argument is the current active gameweek """
    return Event.objects.filter(Q(is_current=True) & Q(finished=False)).first()

def get_next_gameweek():
    """ Returned argument is current gameweek, or next if beginning of the season """
    return Event.objects.filter(is_next=True).first()

def get_gameweek(id):
    """ Returned argument is specified gameweek """
    return Event.objects.get(id=id)


def get_next_n_games_fdr(team, next_gameweek, number_of_gameweeks):
    """
    Function to get the next number_of_games for a team

    :param team: the team we are looking up
    :param next_gameweek: the next gameweek
    :param number_of_gameweeks: The number of gameweeks to lookup
    :return: A Dataframe of this teams next number_of_games games
    """

    # Get the next n gameweek events
    gameweeks = Event.objects.filter(id__gte=next_gameweek.id).order_by('id')[:number_of_gameweeks]

    results = []

    for gw in gameweeks.iterator():
        opponents = Opponent(gw.id)

        # Get fixtures for this team in this gameweek
        fixtures = Fixture.objects.filter(
            event=gw.id
        ).filter(Q(team_home_id=team.id) | Q(team_away_id=team.id))

        for fixture in fixtures:
            if fixture.team_away_id == team.id:
                oppo_str = f"{fixture.team_home.short_name} (A)"
                oppo_fdr = fixture.team_a_difficulty
            else:
                oppo_str = f"{fixture.team_away.short_name} (H)"
                oppo_fdr = fixture.team_h_difficulty

            opponents.add_team(oppo_str)
            opponents.color = oppo_fdr
            opponents.fdr += oppo_fdr

        results.append({
            "event": gw.id,
            "opponents": opponents.to_dict() if opponents.teams else None,
        })

    return results
