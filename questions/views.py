from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.core.cache import cache
from django.contrib.postgres.search import SearchQuery, SearchVector
from .utils import paginate
from .models import Question, Answer, QuestionLike, AnswerLike
from .forms import QuestionForm, AnswerForm
from core.models import Tag
from .tasks import send_answer_email, send_new_answer_notification, update_popular_tags, update_best_members


def index(request):
    questions = Question.objects.new_questions()
    page_obj = paginate(questions, request, per_page=20)
    popular_tags = cache.get('popular_tags')
    if popular_tags is None:
        update_popular_tags.delay()
        popular_tags = []
    best_members = cache.get('best_members')
    if best_members is None:
        update_best_members.delay()
        best_members = []
    return render(request, 'questions/index.html', {
        'page_obj': page_obj, 'empty': not questions.exists(),
        'popular_tags': popular_tags, 'best_members': best_members
    })


def hot(request):
    questions = Question.objects.hot_questions()
    page_obj = paginate(questions, request, per_page=20)
    return render(request, 'questions/hot.html', {'page_obj': page_obj, 'empty': not questions.exists()})


def tag(request, tag_name):
    questions = Question.objects.by_tag(tag_name)
    page_obj = paginate(questions, request, per_page=20)
    return render(request, 'questions/tag.html', {'page_obj': page_obj, 'tag_name': tag_name, 'empty': not questions.exists()})


def question(request, pk):
    q = get_object_or_404(Question, pk=pk, is_active=True)
    answers = q.answers_with_likes()
    page_obj = paginate(answers, request, per_page=30)
    return render(request, 'questions/question.html', {'question': q, 'page_obj': page_obj, 'empty': not answers.exists()})


@login_required
def ask(request):
    if request.method == 'POST':
        form = QuestionForm(request.POST)
        if form.is_valid():
            question = form.save(commit=False)
            question.author = request.user
            question.save()
            tags_str = form.cleaned_data.get('tags', '')
            if tags_str:
                for name in [t.strip() for t in tags_str.split(',') if t.strip()]:
                    tag_obj, _ = Tag.objects.get_or_create(name=name)
                    question.tags.add(tag_obj)
            return redirect('questions:question', pk=question.pk)
    else:
        form = QuestionForm()
    return render(request, 'questions/ask.html', {'form': form})


@login_required
def add_answer(request, pk):
    question = get_object_or_404(Question, pk=pk, is_active=True)
    if request.method == 'POST':
        form = AnswerForm(request.POST)
        if form.is_valid():
            answer = form.save(commit=False)
            answer.question = question
            answer.author = request.user
            answer.save()
            # Денормализация: инкремент счётчика ответов
            question.answer_cnt += 1
            question.save(update_fields=['answer_cnt'])
            send_answer_email.delay(question.pk, answer.text, answer.author.username)
            send_new_answer_notification.delay(question.pk, {
                'id': answer.pk, 'text': answer.text,
                'author': answer.author.username,
                'created_at': answer.created_at.strftime('%Y-%m-%d %H:%M:%S')
            })
            return redirect(f'/question/{pk}/#answer-{answer.pk}')
    return redirect('questions:question', pk=pk)


def search_suggestions(request):
    query = request.GET.get('q', '')
    if len(query) < 2:
        return JsonResponse({'suggestions': []})
    vector = SearchVector('title', config='simple') + SearchVector('text', config='simple')
    search_query = SearchQuery(query, config='simple')
    results = (Question.objects
               .filter(is_active=True)
               .annotate(search=vector)
               .filter(search=search_query)
               .order_by('-created_at')[:10])
    data = [{'id': q.id, 'title': q.title} for q in results]
    return JsonResponse({'suggestions': data})


@login_required
def ajax_like_question(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'Метод не разрешен'}, status=405)
    question = get_object_or_404(Question, pk=pk, is_active=True)
    like_type = request.POST.get('type', 'up')
    value = QuestionLike.LIKE if like_type == 'up' else QuestionLike.DISLIKE
    user_likes = QuestionLike.objects.filter(user=request.user, question=question)
    if user_likes.exists():
        first_like = user_likes.first()
        if first_like.value == value:
            question.rating -= first_like.value
            user_likes.delete()
        else:
            question.rating += (value - first_like.value)
            user_likes.update(value=value)
    else:
        question.rating += value
        QuestionLike.objects.create(user=request.user, question=question, value=value)
    question.save(update_fields=['rating'])
    return JsonResponse({'rating': question.rating})


@login_required
def ajax_like_answer(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'Метод не разрешен'}, status=405)
    answer = get_object_or_404(Answer, pk=pk, is_active=True)
    like_type = request.POST.get('type', 'up')
    value = AnswerLike.LIKE if like_type == 'up' else AnswerLike.DISLIKE
    user_likes = AnswerLike.objects.filter(user=request.user, answer=answer)
    if user_likes.exists():
        first_like = user_likes.first()
        if first_like.value == value:
            answer.rating -= first_like.value
            user_likes.delete()
        else:
            answer.rating += (value - first_like.value)
            user_likes.update(value=value)
    else:
        answer.rating += value
        AnswerLike.objects.create(user=request.user, answer=answer, value=value)
    answer.save(update_fields=['rating'])
    return JsonResponse({'rating': answer.rating})


@login_required
def ajax_mark_correct(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Метод не разрешен'}, status=405)
    question_id = request.POST.get('question_id')
    answer_id = request.POST.get('answer_id')
    question = get_object_or_404(Question, pk=question_id, is_active=True)
    if question.author != request.user:
        return JsonResponse({'error': 'Только автор вопроса может отметить правильный ответ'}, status=403)
    answer = get_object_or_404(Answer, pk=answer_id, question=question, is_active=True)
    Answer.objects.filter(question=question).update(is_correct=False)
    answer.is_correct = True
    answer.save(update_fields=['is_correct'])
    return JsonResponse({'success': True, 'answer_id': answer.pk})