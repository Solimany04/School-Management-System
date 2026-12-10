import django_filters as filters

from .models import Student, Teacher


class TeacherFilter(filters.FilterSet):
    # ?classId=3: teachers who teach a lesson in class 3.
    classId = filters.NumberFilter(method="filter_class")

    class Meta:
        model = Teacher
        fields = []

    def filter_class(self, qs, name, value):
        return qs.filter(lessons__school_class=value).distinct()


class StudentFilter(filters.FilterSet):
    classId = filters.NumberFilter(field_name="school_class")
    parentId = filters.NumberFilter(field_name="parent")
    # ?teacherId=7: students in a class teacher 7 has a lesson in.
    teacherId = filters.NumberFilter(method="filter_teacher")

    class Meta:
        model = Student
        fields = []

    def filter_teacher(self, qs, name, value):
        return qs.filter(school_class__lessons__teacher=value).distinct()
