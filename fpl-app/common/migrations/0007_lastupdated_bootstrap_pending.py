from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('common', '0006_alter_phase_name')]
    operations = [
        migrations.AddField(
            model_name='lastupdated', name='bootstrap_pending',
            field=models.BooleanField(default=False),
        ),
    ]
