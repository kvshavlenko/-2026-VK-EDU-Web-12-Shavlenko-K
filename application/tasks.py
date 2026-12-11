from celery import shared_task
from django.core.cache import cache
from django.db.models import Count
from django.utils import timezone
from datetime import timedelta
from django.contrib.auth.models import User
from django.core.mail import send_mail
import requests
from django.conf import settings
# Импорты моделей зависят от твоих моделей, но мы используем строковые имена для надежности
from django.apps import apps

@shared_task
def update_popular_tags():
    Tag = apps.get_model('questions', 'Tag')
    Question = apps.get_model('questions', 'Question')
    
    three_months_ago = timezone.now() - timedelta(days=90)
    tags = (Tag.objects
            .filter(question__created_at__gte=three_months_ago)
            .annotate(num_questions=Count('question'))
            .order_by('-num_questions')[:10])
    data = [{'id': tag.id, 'name': tag.name, 'count': tag.num_questions} for tag in tags]
    cache.set('popular_tags', data, timeout=600)
    return data

@shared_task
def update_best_members():
    Answer = apps.get_model('questions', 'Answer')
    
    one_week_ago = timezone.now() - timedelta(days=7)
    users = (User.objects
             .filter(answer__created_at__gte=one_week_ago)
             .annotate(num_answers=Count('answer'))
             .order_by('-num_answers')[:10])
    data = [{'id': user.id, 'username': user.username, 'count': user.num_answers} for user in users]
    cache.set('best_members', data, timeout=600)
    return data

@shared_task
def send_new_answer_notification(question_id, answer_data):
    payload = {
        "method": "publish",
        "params": {
            "channel": f"questions:{question_id}",
            "data": answer_data
        }
    }
    headers = {
        "Authorization": f"apikey {settings.CENTRIFUGO_API_KEY}",
        "Content-Type": "application/json"
    }
    try:
        requests.post(settings.CENTRIFUGO_API_URL, json=payload, headers=headers)
    except Exception as e:
        print(f"Ошибка отправки в Centrifugo: {e}")

@shared_task
def send_answer_email(question_id, answer_text, answer_author):
    Question = apps.get_model('questions', 'Question')
    try:
        question = Question.objects.get(id=question_id)
        if question.author.email:
            subject = f'Новый ответ на ваш вопрос: {question.title}'
            message = f'Пользователь {answer_author} ответил: {answer_text}'
            send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [question.author.email])
    except Question.DoesNotExist:
        pass