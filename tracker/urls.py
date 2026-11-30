from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('signup/', views.signup_view, name='signup'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('issues/', views.issues, name='issues'),
    path('report/', views.report, name='report'),
    path('issues/edit/<int:issue_id>/', views.edit_issue, name='edit_issue'),
    path('manage/', views.manage_master_data, name='manage_master_data'),
    path('manage/building/delete/<int:building_id>/', views.delete_building, name='delete_building'),
    path('manage/category/delete/<int:category_id>/', views.delete_category, name='delete_category'),
    path('clear-preferences/', views.clear_preferences, name='clear_preferences'),
    path('api/resolve/<int:issue_id>/', views.api_resolve_issue, name='api_resolve_issue'),
    path('issues/download/<int:issue_id>/', views.download_attachment, name='download_attachment'),
    path('issues/delete/<int:issue_id>/', views.delete_issue, name='delete_issue'),
]