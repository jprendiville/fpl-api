from django.db import models
from utils.model_utils import BaseModel
from players.models import Player

class PlayerPriceChangeProjection(BaseModel):
    """Class to store player price change projections."""

    player = models.ForeignKey(
        Player,
        on_delete=models.CASCADE,
        related_name="price_change_projections"
    )
    offset = models.IntegerField()
    projected_percent = models.DecimalField(max_digits=6, decimal_places=2)
    likelihood = models.IntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["player", "offset"],
                name="unique_player_price_change_projection"
            )
        ]