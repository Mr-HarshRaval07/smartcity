from django.urls import path

from complaints import views

urlpatterns = [
    path("categories/", views.CategoryListView.as_view(), name="categories"),
    path("complaints/", views.ComplaintListView.as_view(), name="complaints"),
    path("complaints/<int:pk>/", views.ComplaintDetailView.as_view(), name="complaint"),
    path("photos/<int:pk>/", views.PhotoView.as_view(), name="photo"),
]
