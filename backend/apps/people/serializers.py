from rest_framework import serializers

from .models import Teacher


class PersonSummarySerializer(serializers.Serializer):
    """`{id, name, surname}` for embedding a person in another resource.

    Name and surname live on User (ADR-011); the API calls them name/surname.
    """

    id = serializers.IntegerField(source="pk", read_only=True)
    name = serializers.CharField(source="user.first_name", read_only=True)
    surname = serializers.CharField(source="user.last_name", read_only=True)


class TeacherLookupSerializer(PersonSummarySerializer):
    class Meta:
        model = Teacher
