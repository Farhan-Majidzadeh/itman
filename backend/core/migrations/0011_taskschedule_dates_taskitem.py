from django.db import migrations, models
import django.db.models.deletion
import uuid

class Migration(migrations.Migration):
    dependencies = [('core', '0010_branch_active')]
    operations = [
        migrations.AddField(model_name='taskschedule', name='start_date', field=models.DateField(null=True, blank=True)),
        migrations.AddField(model_name='taskschedule', name='end_date', field=models.DateField(null=True, blank=True)),
        migrations.AddField(model_name='taskschedule', name='interval_weeks', field=models.PositiveIntegerField(default=1)),
        migrations.CreateModel(
            name='TaskItem',
            fields=[
                ('id', models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ('title', models.CharField(max_length=240)),
                ('description', models.TextField(blank=True)),
                ('order', models.IntegerField(default=0)),
                ('status', models.CharField(max_length=20, choices=[('pending','pending'),('in_progress','in_progress'),('done','done'),('needs_review','needs_review')], default='pending')),
                ('notes', models.TextField(blank=True)),
                ('completed_at', models.DateTimeField(null=True, blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('task', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='core.task')),
            ],
            options={'ordering': ['order', 'created_at']},
        ),
    ]
