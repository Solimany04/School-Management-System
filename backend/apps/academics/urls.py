from rest_framework.routers import SimpleRouter

from . import views

# A router turns one ViewSet into /grades/ (list, create) and
# /grades/<id>/ (get, put, patch, delete).
router = SimpleRouter()
router.register("grades", views.GradeViewSet)
router.register("subjects", views.SubjectViewSet)
router.register("classes", views.SchoolClassViewSet)
router.register("lessons", views.LessonViewSet)
router.register("exams", views.ExamViewSet)
router.register("assignments", views.AssignmentViewSet)
router.register("results", views.ResultViewSet)
router.register("attendance", views.AttendanceViewSet)

urlpatterns = router.urls
