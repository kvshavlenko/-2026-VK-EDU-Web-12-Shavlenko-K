from django.db import models
from django.db.models import Q
from django.contrib.auth.models import User
from django.contrib.postgres.search import SearchVectorField, SearchVector
from django.db.models.signals import post_save
from django.dispatch import receiver
from core.models import Tag


class BasePost(models.Model):
    """Абстрактная базовая модель для Question и Answer."""
    text = models.TextField(max_length=10000, verbose_name='Текст')
    author = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='Автор')
    rating = models.IntegerField(default=0, verbose_name='Рейтинг')
    is_active = models.BooleanField(default=True, verbose_name='Активен')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Дата создания')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='Дата обновления')

    class Meta:
        abstract = True


class QuestionManager(models.Manager):
    def new_questions(self):
        return (
            self.filter(is_active=True)
            .select_related('author')
            .prefetch_related('tags')
            .order_by('-created_at')
        )

    def hot_questions(self):
        return (
            self.filter(is_active=True)
            .select_related('author')
            .prefetch_related('tags')
            .order_by('-rating', '-created_at')
        )

    def by_tag(self, tag_name):
        return (
            self.filter(is_active=True, tags__name=tag_name)
            .select_related('author')
            .prefetch_related('tags')
            .order_by('-created_at')
        )


class AnswerManager(models.Manager):
    def active(self):
        return self.filter(is_active=True).select_related('author')


class Question(BasePost):
    title = models.CharField(max_length=255, verbose_name='Заголовок')
    tags = models.ManyToManyField(Tag, related_name='questions', verbose_name='Теги')
    answer_cnt = models.IntegerField(default=0, verbose_name='Количество ответов')
    search_vector = SearchVectorField(null=True, blank=True)

    objects = QuestionManager()

    class Meta:
        verbose_name = 'Вопрос'
        verbose_name_plural = 'Вопросы'

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('questions:question', kwargs={'pk': self.pk})

    def answers_with_likes(self):
        return (
            Answer.objects.active()
            .filter(question=self)
            .order_by('-is_correct', '-rating', 'created_at')
        )


@receiver(post_save, sender=Question)
def update_search_vector(sender, instance, **kwargs):
    Question.objects.filter(pk=instance.pk).update(
        search_vector=SearchVector('title', weight='A', config='simple')
        + SearchVector('text', weight='B', config='simple')
    )


class Answer(BasePost):
    question = models.ForeignKey(
        Question, on_delete=models.CASCADE, related_name='answers', verbose_name='Вопрос'
    )
    is_correct = models.BooleanField(default=False, verbose_name='Правильный ответ')

    objects = AnswerManager()

    class Meta:
        verbose_name = 'Ответ'
        verbose_name_plural = 'Ответы'

    def __str__(self):
        return f'Ответ на вопрос "{self.question.title}"'


class QuestionLike(models.Model):
    LIKE = 1
    DISLIKE = -1
    VALUE_CHOICES = [(LIKE, 'Лайк'), (DISLIKE, 'Дизлайк')]

    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='Пользователь')
    question = models.ForeignKey(Question, on_delete=models.CASCADE, verbose_name='Вопрос')
    value = models.SmallIntegerField(choices=VALUE_CHOICES, verbose_name='Значение')

    class Meta:
        unique_together = ('user', 'question')
        verbose_name = 'Лайк вопроса'
        verbose_name_plural = 'Лайки вопросов'
        constraints = [
            models.CheckConstraint(check=Q(value__in=[1, -1]), name='question_like_value_check')
        ]


class AnswerLike(models.Model):
    LIKE = 1
    DISLIKE = -1
    VALUE_CHOICES = [(LIKE, 'Лайк'), (DISLIKE, 'Дизлайк')]

    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='Пользователь')
    answer = models.ForeignKey(Answer, on_delete=models.CASCADE, verbose_name='Ответ')
    value = models.SmallIntegerField(choices=VALUE_CHOICES, verbose_name='Значение')

    class Meta:
        unique_together = ('user', 'answer')
        verbose_name = 'Лайк ответа'
        verbose_name_plural = 'Лайки ответов'
        constraints = [
            models.CheckConstraint(check=Q(value__in=[1, -1]), name='answer_like_value_check')
        ]