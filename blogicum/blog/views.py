from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import now
from django.views.decorators.http import require_POST

from core.constants import POSTS_BY_PAGE

from .forms import CommentForm, PostForm, ProfileForm
from .models import Category, Comment, Post


def filtered_select_posts(posts):
    return posts.filter(
        is_published=True,
        pub_date__lte=now(),
        category__is_published=True,
    )


# количество комментариев в отдельной функции
def annotate_comment_count(posts):
    return (
        posts.select_related('author', 'category', 'location')
        .annotate(comment_count=Count('comments'))
        .order_by('-pub_date')
    )


def paginate_posts(request, posts):
    paginator = Paginator(posts, POSTS_BY_PAGE)
    return paginator.get_page(request.GET.get('page'))


def index(request):
    posts = annotate_comment_count(filtered_select_posts(Post.objects))
    page_obj = paginate_posts(request, posts)
    return render(request, 'blog/index.html', {'page_obj': page_obj})


def get_visible_post(request, post_id):
    try:
        post = get_object_or_404(Post, pk=post_id)
    except Http404 as error:
        raise Http404(f'Пост с post_id={post_id} не найден.') from error

    if post.author_id != request.user.pk and (
        not post.is_published
        or post.pub_date > now()
        or post.category is None
        or not post.category.is_published
    ):
        raise Http404(f'Пост с post_id={post_id} не найден.')
    return post


def render_post_detail(request, post, form):
    return render(request, 'blog/detail.html', {
        'post': post,
        'form': form,
        'comments': post.comments.select_related('author'),
        'is_post_author': post.author_id == request.user.pk,
    })


def post_detail(request, post_id):
    post = get_visible_post(request, post_id)
    return render_post_detail(request, post, CommentForm())


def category_posts(request, category_slug):
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True
    )
    posts = annotate_comment_count(filtered_select_posts(category.posts))
    page_obj = paginate_posts(request, posts)
    return render(request, 'blog/category.html', {
        'page_obj': page_obj,
        'category': category,
    })


def profile(request, username):
    profile_user = get_object_or_404(get_user_model(), username=username)
    posts = profile_user.posts.all()
    is_profile_owner = request.user == profile_user
    if not is_profile_owner:
        posts = filtered_select_posts(posts)
    posts = annotate_comment_count(posts)
    page_obj = paginate_posts(request, posts)
    return render(request, 'blog/profile.html', {
        'profile': profile_user,
        'is_profile_owner': is_profile_owner,
        'page_obj': page_obj,
    })


@login_required
def edit_profile(request):
    data = request.POST if request.method == 'POST' else None
    form = ProfileForm(data, instance=request.user)

    if request.method == 'POST' and form.is_valid():
        user = form.save()
        return redirect('blog:profile', username=user.username)

    return render(request, 'blog/user.html', {'form': form})


@login_required
def post_form(request, post_id=None):
    post = None
    page_title = 'Добавление публикации'
    if post_id is not None:
        post = get_object_or_404(Post, pk=post_id)
        if post.author_id != request.user.pk:
            return redirect('blog:post_detail', post_id=post_id)
        page_title = 'Редактирование публикации'

    data = request.POST if request.method == 'POST' else None
    form = PostForm(data, request.FILES or None, instance=post)
    if form.is_valid():
        form.instance.author = request.user
        saved_post = form.save()
        if post is None:
            return redirect('blog:profile', username=request.user.username)
        return redirect('blog:post_detail', post_id=saved_post.pk)

    return render(request, 'blog/create.html', {
        'form': form,
        'page_title': page_title,
    })


@login_required
def delete_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id, author=request.user)
    if request.method == 'POST':
        post.delete()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {
        'post': post,
        'page_title': 'Удаление публикации',
        'is_delete': True,
    })


@login_required
@require_POST
def add_comment(request, post_id):
    post = get_visible_post(request, post_id)
    form = CommentForm(request.POST)
    if form.is_valid():
        form.instance.post = post
        form.instance.author = request.user
        form.save()
        return redirect('blog:post_detail', post_id=post_id)
    return render_post_detail(request, post, form)


def get_own_comment(request, post_id, comment_id):
    return get_object_or_404(
        Comment, pk=comment_id, post_id=post_id, author=request.user,
    )


@login_required
def edit_comment(request, post_id, comment_id):
    comment = get_own_comment(request, post_id, comment_id)
    data = request.POST if request.method == 'POST' else None
    form = CommentForm(data, instance=comment)
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {
        'form': form,
        'comment': comment,
        'page_title': 'Редактирование комментария',
    })


@login_required
def delete_comment(request, post_id, comment_id):
    comment = get_own_comment(request, post_id, comment_id)
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {
        'comment': comment,
        'page_title': 'Удаление комментария',
        'is_delete': True,
    })
