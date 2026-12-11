from django.urls import path
from . import views

app_name = 'questions'

urlpatterns = [
    path('', views.index, name='index'),
    path('hot/', views.hot, name='hot'),
    path('tag/<str:tag_name>/', views.tag, name='tag'),
    path('question/<int:pk>/', views.question, name='question'),
    path('ask/', views.ask, name='ask'),
    path('question/<int:pk>/answer/', views.add_answer, name='add_answer'),
    path('ajax/like/question/<int:pk>/', views.ajax_like_question, name='ajax_like_question'),
    path('ajax/like/answer/<int:pk>/', views.ajax_like_answer, name='ajax_like_answer'),
    path('ajax/mark-correct/', views.ajax_mark_correct, name='ajax_mark_correct'),
    path('api/search/', views.search_suggestions, name='search_suggestions'), # Новый путь для поиска
]