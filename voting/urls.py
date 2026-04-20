from django.urls import path
from . import views

urlpatterns = [
    path('', views.user_login, name='login'),
    path('logout/', views.user_logout, name='logout'),
    path('face-verify/', views.face_verify, name='face_verify'),
    path('face-verify/ajax/', views.face_verify_ajax, name='face_verify_ajax'),
    path('vote/', views.vote, name='vote'),
    path('results/', views.results, name='results'),
]
