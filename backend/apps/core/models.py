from django.db import models


class TimeStampedModel(models.Model):
    # abstract = no table of its own; subclasses get these columns.
    created_at = models.DateTimeField(auto_now_add=True)  # set once, on INSERT
    updated_at = models.DateTimeField(auto_now=True)  # refreshed on every save()

    class Meta:
        abstract = True


class Sex(models.TextChoices):
    MALE = "MALE", "Male"
    FEMALE = "FEMALE", "Female"


class Weekday(models.TextChoices):
    MONDAY = "MONDAY", "Monday"
    TUESDAY = "TUESDAY", "Tuesday"
    WEDNESDAY = "WEDNESDAY", "Wednesday"
    THURSDAY = "THURSDAY", "Thursday"
    FRIDAY = "FRIDAY", "Friday"
