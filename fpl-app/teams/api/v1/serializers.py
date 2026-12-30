from rest_framework import serializers

from common.utils import get_current_gameweek, get_next_n_games_fdr
from fpl.properties.properties import get_properties
from teams.models import Team

properties = get_properties()

class TeamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Team
        fields = ("id", "name", "short_name", "code")
        read_only_fields = fields

class TeamFdrSerializer(serializers.ModelSerializer):
    next_games = serializers.SerializerMethodField()

    class Meta:
        model = Team
        fields = ["id", "name", "short_name", "code", "next_games"]

    def get_next_games(self, team) -> list[dict]:
        next_gw = get_current_gameweek()
        return get_next_n_games_fdr(team, next_gw, properties.number_of_gameweeks)

class LeagueTableQuerySerializer(serializers.Serializer):
    gameweek = serializers.IntegerField(min_value=1, max_value=38, required=False)
    event_date = serializers.DateField(required=False)


class LeagueTableSerializer(serializers.Serializer):
    rank = serializers.IntegerField()
    id = serializers.IntegerField()
    name = serializers.CharField()
    played = serializers.IntegerField()
    wins = serializers.IntegerField()
    draws = serializers.IntegerField()
    losses = serializers.IntegerField()
    goals_for = serializers.IntegerField()
    goals_against = serializers.IntegerField()
    goal_difference = serializers.IntegerField()
    total_points = serializers.IntegerField()
