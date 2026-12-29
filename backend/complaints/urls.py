from django.urls import path

from complaints import views
from complaints.services import RULES

urlpatterns = [
    path("categories/", views.CategoryListView.as_view(), name="categories"),
    path("complaints/", views.ComplaintListView.as_view(), name="complaints"),
    path("complaints/<int:pk>/", views.ComplaintDetailView.as_view(), name="complaint"),
    *[
        path(f"complaints/<int:pk>/{action}/", views.ActionView.as_view(action=action), name=action)
        for action in RULES
    ],
    path("photos/<int:pk>/", views.PhotoView.as_view(), name="photo"),
]
