from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('core', '0009_task_schedule')]
    operations = [migrations.AddField(model_name='branch', name='active', field=models.BooleanField(default=True))]
