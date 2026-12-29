from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('players', '0003_playerpricechangeprojection')]

    operations = [
        migrations.RemoveConstraint(
            model_name='playerprediction', name='unique_player_prediction',
        ),
        migrations.AddConstraint(
            model_name='playerprediction',
            constraint=models.UniqueConstraint(
                fields=('season', 'element', 'gameweek'),
                name='unique_player_prediction',
            ),
        ),
    ]
