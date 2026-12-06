from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0005_studycard'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='scopes',
            field=models.JSONField(blank=True, default=list),
        ),
    ]
