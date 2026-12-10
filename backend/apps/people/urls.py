from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("teachers", views.TeacherViewSet)
router.register("students", views.StudentViewSet)
router.register("parents", views.ParentViewSet)

urlpatterns = router.urls
