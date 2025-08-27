from django.urls import path
from . import views

urlpatterns = [
    path('', views.index_view, name='index_view'),
    path('telegram_login/', views.telegram_login, name='telegram_login'),
    path('get_user_data/', views.get_user_data, name='get_user_data'), # Re-added this line
    path('get_tasks/', views.get_tasks, name='get_tasks'),
    path('get_referrals/', views.get_referrals, name='get_referrals'),
    path('request_withdrawal/', views.request_withdrawal, name='request_withdrawal'),
    path('add_user_task/', views.add_user_task, name='add_user_task'),
    path('verify_tg_task/<int:task_id>/', views.verify_tg_task, name='verify_tg_task'),
    path('verify_social_media_task/<int:task_id>/', views.verify_social_media_task, name='verify_social_media_task'),
    path('telegram-webhook/', views.telegram_webhook, name='telegram_webhook'),
]
