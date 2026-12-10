from django.urls import path

from apps.people.views import TeacherLookupView

from . import views

urlpatterns = [
    path("grades/", views.GradeLookupView.as_view(), name="lookup-grades"),
    path("subjects/", views.SubjectLookupView.as_view(), name="lookup-subjects"),
    path("classes/", views.SchoolClassLookupView.as_view(), name="lookup-classes"),
    path("lessons/", views.LessonLookupView.as_view(), name="lookup-lessons"),
    path("teachers/", TeacherLookupView.as_view(), name="lookup-teachers"),
]
