from django.shortcuts import render
from django.conf import settings
from django.views.decorators.http import require_http_methods
from .forms import PromptForm
import google.generativeai as genai
from google import genai as genai_new
from google.genai import types as genai_types
import tempfile
import os
import markdown as md
import bleach


def _get_model():
    api_key = getattr(settings, 'GEMINI_API_KEY', '')
    if not api_key:
        raise RuntimeError('GEMINI_API_KEY is not set. Add it to .env')
    genai.configure(api_key=api_key)
    # Use configured model with fallback
    primary = getattr(settings, 'GEMINI_TEXT_MODEL', 'gemini-1.5-pro')
    return genai.GenerativeModel(primary)


def _get_new_client():
    api_key = getattr(settings, 'GEMINI_API_KEY', '')
    if not api_key:
        raise RuntimeError('GEMINI_API_KEY is not set. Add it to .env')
    # The new SDK picks up GOOGLE_API_KEY or explicit api_key parameter
    return genai_new.Client(api_key=api_key)


@require_http_methods(["GET"])
def index(request):
    form = PromptForm()
    return render(request, 'chat/index.html', {'form': form, 'response': None})


@require_http_methods(["POST"])
def generate(request):
    form = PromptForm(request.POST, request.FILES)
    response_text = None
    error = None
    if form.is_valid():
        try:
            mode = form.cleaned_data.get('mode')
            prompt_text = form.cleaned_data.get('prompt') or ''
            image_file = form.cleaned_data.get('image')
            other_file = form.cleaned_data.get('file')

            media_url = None
            media_type = None

            if mode == 'chat':
                model = _get_model()
                parts = []
                if prompt_text:
                    parts.append(prompt_text)
                if image_file:
                    image_bytes = image_file.read()
                    parts.append({
                        'mime_type': image_file.content_type or 'image/png',
                        'data': image_bytes,
                    })
                if other_file:
                    suffix = os.path.splitext(other_file.name)[1]
                    with tempfile.NamedTemporaryFile(delete=True, suffix=suffix) as tmp:
                        for chunk in other_file.chunks():
                            tmp.write(chunk)
                        tmp.flush()
                        uploaded = genai.upload_file(path=tmp.name, mime_type=other_file.content_type)
                        parts.append(uploaded)

                def _try_generate(m):
                    return m.generate_content(parts)

                try:
                    result = _try_generate(model)
                except Exception as e:
                    # Fallback on rate-limit or quota errors
                    fb = getattr(settings, 'GEMINI_TEXT_FALLBACK_MODEL', None)
                    if fb:
                        result = _try_generate(genai.GenerativeModel(fb))
                    else:
                        raise e
                response_text = getattr(result, 'text', None) or str(result)
            elif mode == 'image':
                client = _get_new_client()
                op = client.images.generate(
                    model='imagen-3.0-generate-002',
                    prompt=prompt_text,
                    config=genai_types.GenerateImageConfig(
                        number_of_images=1,
                        aspect_ratio='1:1',
                    ),
                )
                img_obj = op.generated_images[0]
                # Prefer nested image.image_bytes; fallback to data
                image_bytes = None
                try:
                    image_bytes = getattr(img_obj.image, 'image_bytes', None)
                except Exception:
                    image_bytes = None
                if not image_bytes:
                    image_bytes = getattr(img_obj, 'data', None)
                # Save to MEDIA
                filename = f"generated_{next(tempfile._get_candidate_names())}.png"
                media_path = os.path.join(settings.MEDIA_ROOT, filename)
                os.makedirs(settings.MEDIA_ROOT, exist_ok=True)
                with open(media_path, 'wb') as f:
                    f.write(image_bytes)
                media_url = settings.MEDIA_URL + filename
                media_type = 'image'
                response_text = 'Image generated.'
            else:  # video
                import time as _time
                client = _get_new_client()
                operation = client.models.generate_videos(
                    model='veo-3.0-fast-generate-001',
                    prompt=prompt_text,
                    config=genai_types.GenerateVideosConfig(
                        aspect_ratio='9:16',
                        resolution='720p',
                    ),
                )
                while not operation.done:
                    _time.sleep(10)
                    operation = client.operations.get(operation)
                generated_video = operation.response.generated_videos[0]
                # Download to MEDIA using SDK helper
                os.makedirs(settings.MEDIA_ROOT, exist_ok=True)
                filename = f"video_{next(tempfile._get_candidate_names())}.mp4"
                media_path = os.path.join(settings.MEDIA_ROOT, filename)
                client.files.download(file=generated_video.video)
                generated_video.video.save(media_path)
                media_url = settings.MEDIA_URL + filename
                media_type = 'video'
                response_text = 'Video generated.'
        except Exception as exc:
            error = str(exc)
    else:
        error = 'Invalid input.'
    # Render markdown to safe HTML for nicer headers and code blocks
    response_html = None
    if response_text:
        allowed_tags = [
            'p','pre','code','h1','h2','h3','h4','h5','h6','strong','em','ul','ol','li',
            'blockquote','hr','br','a','table','thead','tbody','tr','th','td','span'
        ]
        allowed_attrs = {
            'a': ['href','title','rel','target'],
            'span': ['class'],
            'code': ['class'],
            'pre': ['class']
        }
        raw_html = md.markdown(response_text, extensions=['fenced_code','tables','sane_lists'])
        response_html = bleach.clean(raw_html, tags=allowed_tags, attributes=allowed_attrs, strip=True)

    return render(request, 'chat/index.html', {
        'form': form,
        'response': response_text,
        'error': error,
        'media_url': locals().get('media_url'),
        'media_type': locals().get('media_type'),
        'response_html': response_html,
    })

from django.shortcuts import render

# Create your views here.
