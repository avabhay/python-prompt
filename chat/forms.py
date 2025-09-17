from django import forms


class PromptForm(forms.Form):
    MODE_CHOICES = (
        ('chat', 'Chat (text / image / file)'),
        ('image', 'Generate Image from prompt'),
        ('video', 'Generate Video from prompt'),
    )

    mode = forms.ChoiceField(choices=MODE_CHOICES, initial='chat')
    prompt = forms.CharField(widget=forms.Textarea(attrs={
        'rows': 4,
        'placeholder': 'Type your prompt...'
    }), required=False)
    image = forms.ImageField(required=False)
    file = forms.FileField(required=False)

    def clean(self):
        cleaned = super().clean()
        mode = cleaned.get('mode')
        prompt = cleaned.get('prompt')
        image = cleaned.get('image')
        file = cleaned.get('file')

        if mode == 'chat':
            if not prompt and not image and not file:
                raise forms.ValidationError('Provide at least a prompt, image, or file.')
        else:
            if not prompt:
                raise forms.ValidationError('Prompt is required for image/video generation.')
        return cleaned

