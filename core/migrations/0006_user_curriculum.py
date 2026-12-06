from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0005_studycard'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='curriculum',
            field=models.CharField(choices=[('TW', '部定課本'), ('G7', '康橋 G7'), ('G8', '康橋 G8')], default='TW', max_length=8),
        ),
    ]
